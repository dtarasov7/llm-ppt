#!/usr/bin/env python3
"""Verify SMTP messages, TLS/auth, queue retries and shadow isolation."""
import io
import json
import os
from pathlib import Path
import runpy
import socketserver
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from email import policy
from email.parser import BytesParser
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
CORE=runpy.run_path(str(ROOT/'telemetry-agent.py'))


class MailServer(socketserver.StreamRequestHandler):
    def handle(self):
        self.wfile.write(b'220 localhost fixture\r\n')
        while True:
            line=self.rfile.readline()
            if not line: return
            if line.upper().startswith(b'DATA'):
                self.wfile.write(b'354 Send data\r\n')
                lines=[]
                while True:
                    line=self.rfile.readline()
                    if line==b'.\r\n' or not line: break
                    lines.append(line[1:] if line.startswith(b'..') else line)
                self.server.messages.append(b''.join(lines))
                self.wfile.write(b'250 Accepted\r\n')
            elif line.upper().startswith(b'QUIT'):
                self.wfile.write(b'221 Bye\r\n');return
            else:
                self.wfile.write(b'250 OK\r\n')


class EmailTests(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ,{'SMTP_TEST_PASSWORD':'fixture-secret'});self.env.start();self.addCleanup(self.env.stop)
        self.settings={'type':'smtp','host':'mail.test','from':'agent@example.test',
                       'to':['one@example.test','two@example.test'],'username':'agent','password_env':'SMTP_TEST_PASSWORD'}
        self.payload={'kind':'alert','card_id':'card-one','service':'checkout','run_id':'run-one',
                      'severity':'critical','summary':'Отказ Redis — проверка','reason':'first urgent finding'}

    def agent(self, settings=None):
        config={'model':{'name':'fixture','url':'http://model'},'services':{'checkout':{}},
                'delivery':self.settings if settings is None else settings}
        with tempfile.NamedTemporaryFile(mode='w',encoding='utf-8',dir=str(ROOT)) as f:
            json.dump(config,f);f.flush();return CORE['Agent'](CORE['configure'](Path(f.name)))

    def store(self):
        directory=tempfile.TemporaryDirectory(dir=str(ROOT));self.addCleanup(directory.cleanup)
        store=CORE['Store'](Path(directory.name)/'test.sqlite');self.addCleanup(store.db.close)
        with store.db: identity=store.queue('alert',1796090340,self.payload)
        return store,identity

    def test_starttls_auth_and_unicode_message(self):
        agent=self.agent();store,identity=self.store()
        with patch.object(CORE['smtplib'],'SMTP') as factory:
            smtp=factory.return_value.__enter__.return_value;smtp.send_message.return_value={}
            store.flush(agent,False)
            factory.assert_called_once_with(host='mail.test',port=587,timeout=45)
            smtp.starttls.assert_called_once()
            smtp.login.assert_called_once_with('agent','fixture-secret')
            message=smtp.send_message.call_args[0][0]
            self.assertIn('Отказ Redis',message.get_content())
            self.assertIn('critical',str(message['Subject']))
            self.assertEqual(str(message['Message-ID']),'<'+identity+'@telemetry-agent.local>')
        self.assertEqual(store.db.execute('SELECT status FROM deliveries').fetchone()[0],'sent')

    def test_ssl_transport(self):
        settings=dict(self.settings,security='ssl');agent=self.agent(settings)
        with patch.object(CORE['smtplib'],'SMTP_SSL') as factory:
            smtp=factory.return_value.__enter__.return_value;smtp.send_message.return_value={}
            self.assertEqual(agent.send_email(dict(self.payload,delivery_id='fixture')),[])
            self.assertEqual(factory.call_args[1]['port'],465)
            self.assertIsNotNone(factory.call_args[1]['context'])
            smtp.starttls.assert_not_called()

    def test_partial_refusal_retries_only_failed_recipient(self):
        agent=self.agent();store,identity=self.store()
        with patch.object(CORE['smtplib'],'SMTP') as factory:
            smtp=factory.return_value.__enter__.return_value
            smtp.send_message.side_effect=[{'two@example.test':(450,b'try later')},{}]
            with self.assertLogs(CORE['LOG'],level='WARNING'): store.flush(agent,False)
            self.assertEqual(store.db.execute('SELECT status FROM deliveries').fetchone()[0],'pending')
            store.flush(agent,False)
            calls=smtp.send_message.call_args_list
            self.assertEqual(calls[0][1]['to_addrs'],['one@example.test','two@example.test'])
            self.assertEqual(calls[1][1]['to_addrs'],['two@example.test'])
            self.assertEqual(str(calls[0][0][0]['Message-ID']),str(calls[1][0][0]['Message-ID']))
        self.assertEqual(store.db.execute('SELECT status FROM deliveries').fetchone()[0],'sent')
        self.assertNotIn('_email_pending',json.loads(store.db.execute('SELECT data FROM deliveries').fetchone()[0]))

    def test_webhook_delivery_still_works(self):
        agent=self.agent({'url':'https://hook.example.test/telemetry'})
        store,identity=self.store()
        with patch.object(agent,'http',return_value={}) as http:
            store.flush(agent,False)
            self.assertEqual(http.call_args[1]['delivery_id'],identity)
        self.assertEqual(store.db.execute('SELECT status FROM deliveries').fetchone()[0],'sent')

    def test_all_recipient_refusals_remain_pending(self):
        agent=self.agent();store,identity=self.store()
        refused={address:(550,b'rejected') for address in self.settings['to']}
        with patch.object(CORE['smtplib'],'SMTP') as factory:
            smtp=factory.return_value.__enter__.return_value
            smtp.send_message.side_effect=CORE['smtplib'].SMTPRecipientsRefused(refused)
            with self.assertLogs(CORE['LOG'],level='WARNING'):store.flush(agent,False)
        status,data=store.db.execute('SELECT status,data FROM deliveries').fetchone()
        self.assertEqual(status,'pending')
        self.assertEqual(set(json.loads(data)['_email_pending']),set(refused))

    def test_smtp_failure_is_queued_and_secret_is_not_logged(self):
        agent=self.agent();store,identity=self.store()
        with patch.object(CORE['smtplib'],'SMTP',side_effect=CORE['smtplib'].SMTPAuthenticationError(535,b'fixture-secret')):
            with self.assertLogs(CORE['LOG'],level='WARNING') as logs: store.flush(agent,False)
        self.assertNotIn('fixture-secret',' '.join(logs.output))
        self.assertEqual(store.db.execute('SELECT status FROM deliveries').fetchone()[0],'pending')
        self.assertEqual(agent.clean('fixture-secret'),'[redacted]')

    def test_failed_starttls_does_not_send_credentials_or_message(self):
        agent=self.agent()
        with patch.object(CORE['smtplib'],'SMTP') as factory:
            smtp=factory.return_value.__enter__.return_value
            smtp.starttls.side_effect=CORE['smtplib'].SMTPNotSupportedError('No TLS')
            with self.assertRaises(CORE['Problem']):agent.send_email(dict(self.payload,delivery_id='fixture'))
            smtp.login.assert_not_called();smtp.send_message.assert_not_called()

    def test_shadow_never_opens_smtp(self):
        agent=self.agent();store,identity=self.store()
        with patch.object(CORE['smtplib'],'SMTP') as factory,redirect_stdout(io.StringIO()):store.flush(agent,True)
        factory.assert_not_called()
        self.assertEqual(store.db.execute('SELECT status FROM deliveries').fetchone()[0],'shadow')

    def test_digest_has_each_card_and_links(self):
        agent=self.agent(dict(self.settings,card_url='https://cards.test/{id}'));store,identity=self.store()
        with store.db:
            store.db.execute('DELETE FROM deliveries')
            store.queue('digest',1796090340,{'kind':'digest','cards':[
                {'card_id':'one','service':'api','summary':'Ошибка API'},
                {'card_id':'two','service':'redis','summary':'Задержка Redis'}]})
        with patch.object(CORE['smtplib'],'SMTP') as factory:
            smtp=factory.return_value.__enter__.return_value;smtp.send_message.return_value={}
            store.flush(agent,False)
            message=smtp.send_message.call_args[0][0]
            self.assertIn('Сводка',str(message['Subject']))
            self.assertIn('https://cards.test/one',message.get_content())
            self.assertIn('https://cards.test/two',message.get_content())

    def test_invalid_configuration(self):
        for extra in ({'host':'smtp://bad'},{'to':[]},{'to':'one@example.test'},
                      {'from':'bad\r\nBcc: other@example.test'},{'subject_prefix':'bad\nheader'},
                      {'security':'insecure'},{'port':0},{'timeout_seconds':46},
                      {'password_env':None},{'unknown':True}):
            with self.subTest(extra=extra),self.assertRaises(CORE['Problem']):self.agent(dict(self.settings,**extra))

    def test_plain_relay_delivers_real_smtp_message_on_loopback(self):
        with socketserver.TCPServer(('127.0.0.1',0),MailServer) as server:
            server.messages=[]
            worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            try:
                agent=self.agent({'type':'smtp','host':'127.0.0.1','port':server.server_address[1],
                                  'security':'none','from':'agent@example.test','to':['one@example.test']})
                store,identity=self.store();store.flush(agent,False)
                self.assertEqual(len(server.messages),1)
                message=BytesParser(policy=policy.default).parsebytes(server.messages[0])
                self.assertIn('Отказ Redis',message.get_content())
                self.assertEqual(store.db.execute('SELECT status FROM deliveries').fetchone()[0],'sent')
            finally:server.shutdown();worker.join(timeout=3)


if __name__=='__main__':unittest.main()
