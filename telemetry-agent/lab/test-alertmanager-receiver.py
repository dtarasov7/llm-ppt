#!/usr/bin/env python3
"""Exercise durable Alertmanager intake, HTTP authentication and the complete CLI flow."""
import copy
import io
import json
import os
from pathlib import Path
import runpy
import signal
import socket
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
CORE=runpy.run_path(str(ROOT/'telemetry-agent.py'))
TOKEN='test-receiver-secret'
HTTP=urllib.request.build_opener(urllib.request.ProxyHandler({}))


def event():
    value={k:'fixture' for k in ('signal','summary','impact','cause','missing','mitigation','prevention')}
    value.update(severity='critical',confidence='medium',hypotheses=[],references=['input'])
    return value


def payload():
    return {'version':'4','receiver':'agent','status':'firing','groupKey':'fixture-group', 'truncatedAlerts':0,
            'alerts':[{'status':'firing','labels':{'alertname':'ApiSlow','instance':'api-a'},
                       'annotations':{'summary':'API медленно отвечает'},
                       'startsAt':CORE['iso'](int(time.time())-10),'fingerprint':'fixture-fingerprint'}]}


def post(url, data, token=TOKEN, content_type='application/json'):
    body=json.dumps(data).encode() if not isinstance(data,bytes) else data
    headers={'Content-Type':content_type,'Authorization':'Bearer '+token}
    req=urllib.request.Request(url,body,headers)
    try:
        with HTTP.open(req,timeout=10) as response:return response.status,json.load(response)
    except urllib.error.HTTPError as exc:return exc.code,json.load(exc)


class ReceiverTests(unittest.TestCase):
    def setUp(self):
        env=patch.dict(os.environ,{'RECEIVER_TEST_TOKEN':TOKEN});env.start();self.addCleanup(env.stop)
        folder=tempfile.TemporaryDirectory(dir=str(ROOT));self.addCleanup(folder.cleanup)
        self.folder=Path(folder.name)
        self.database=self.folder/'events.sqlite'
        self.store=CORE['Store'](self.database);self.addCleanup(self.store.db.close)
        self.config={'model':{'name':'fixture','url':'http://model'}, 'services':{'ignored':{}},
                     'alertmanager':{'token_env':'RECEIVER_TEST_TOKEN'}}
        self.path=self.folder/'agent.yml'
        self.agent=self.make()
        self.agent.request_model=lambda context:{'events':[event()]}

    def make(self):
        self.path.write_text(json.dumps(self.config),encoding='utf-8')
        return CORE['Agent'](CORE['configure'](self.path))

    def items(self, value=None):return CORE['alertmanager_items'](payload() if value is None else value,self.agent)

    def server(self):
        server=HTTPServer(('127.0.0.1',0),CORE['alertmanager_handler'](self.agent,self.database,threading.Event()))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(lambda:(server.shutdown(),server.server_close(),thread.join(timeout=3)))
        return 'http://127.0.0.1:'+str(server.server_address[1])+'/alertmanager'

    def test_duplicates_and_resolved_do_not_requeue(self):
        body=payload();items=self.items(body)
        identity=self.store.enqueue_alertmanager(items,1)[0]['id']
        self.assertEqual(self.store.enqueue_alertmanager(items,1)[0]['status'],'duplicate')
        body['alerts'][0]['status']='resolved';body['alerts'][0]['endsAt']=CORE['iso'](int(time.time()))
        self.store.enqueue_alertmanager(self.items(body),1)
        row=self.store.db.execute('SELECT state,data FROM alertmanager_jobs WHERE id=?',(identity,)).fetchone()
        self.assertEqual(row[0],'queued');self.assertTrue(json.loads(row[1])['resolved'])
        with redirect_stdout(io.StringIO()):CORE['process_alertmanager'](self.agent,self.store)
        self.assertEqual(self.store.enqueue_alertmanager(items,1)[0]['status'],'duplicate')
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM runs').fetchone()[0],1)

    def test_resolved_only_is_saved_without_analysis(self):
        body=payload();body['alerts'][0]['status']='resolved'
        self.assertEqual(self.store.enqueue_alertmanager(self.items(body),1)[0]['status'],'resolved')
        self.assertFalse(CORE['process_alertmanager'](self.agent,self.store))

    def test_queue_capacity_rejects_whole_group_atomically(self):
        body=payload();second=copy.deepcopy(body['alerts'][0]);second['labels']['instance']='api-b'
        body['alerts'].append(second)
        with self.assertRaises(CORE['Problem']):self.store.enqueue_alertmanager(self.items(body),1)
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM alertmanager_jobs').fetchone()[0],0)

    def test_restart_recovers_running_jobs(self):
        identity=self.store.enqueue_alertmanager(self.items(),1)[0]['id']
        with self.store.db:self.store.db.execute("UPDATE alertmanager_jobs SET state='running' WHERE id=?",(identity,))
        fresh=CORE['Store'](self.database)
        try:
            fresh.recover_alertmanager()
            self.assertEqual(fresh.db.execute('SELECT state FROM alertmanager_jobs').fetchone()[0],'queued')
        finally:fresh.db.close()

    def test_invalid_payloads_do_not_enter_queue(self):
        for mutate in [lambda b:b.update(version='3'),lambda b:b.update(truncatedAlerts=2),
                       lambda b:b.update(alerts=[]),lambda b:b['alerts'][0].update(status='unknown'),
                       lambda b:b['alerts'][0].update(startsAt='bad'),
                       lambda b:b['alerts'][0].update(labels={'alertname':42})]:
            value=payload();mutate(value)
            with self.subTest(value=value),self.assertRaises(CORE['Problem']):self.items(value)

    def test_dedup_uses_full_start_time_and_labels_not_group_or_receiver(self):
        first=payload();other=copy.deepcopy(first);other['receiver']='other';other['groupKey']='changed'
        self.assertEqual(self.items(first)[0]['id'],self.items(other)[0]['id'])
        first['alerts'][0]['startsAt']='2026-01-01T10:00:00.100000001Z'
        other['alerts'][0]['startsAt']='2026-01-01T10:00:00.100000002Z'
        self.assertNotEqual(self.items(first)[0]['id'],self.items(other)[0]['id'])

    def test_http_returns_before_model_and_checks_auth_and_input(self):
        url=self.server();calls=[]
        self.agent.request_model=lambda context:calls.append(context)
        body=payload()
        self.assertEqual(post(url,body,token='wrong')[0],401)
        self.assertEqual(post(url,body,content_type='text/plain')[0],415)
        self.assertEqual(post(url,b'{')[0],400)
        self.assertEqual(post(url+'/wrong',body)[0],404)
        status,result=post(url,body)
        self.assertEqual(status,202);self.assertEqual(result['jobs'][0]['status'],'queued')
        self.assertEqual(calls,[])
        self.assertEqual(post(url,body)[1]['jobs'][0]['status'],'duplicate')

    def test_http_queue_full_and_oversized_body(self):
        self.agent.config['alertmanager'].update(max_pending=1,max_body_bytes=2000)
        url=self.server();body=payload()
        self.assertEqual(post(url,body)[0],202)
        body['alerts'][0]['labels']['instance']='different'
        self.assertEqual(post(url,body)[0],503)
        self.assertEqual(post(url,b'x'*2001)[0],413)

    def test_processing_keeps_origin_and_queues_delivery(self):
        identity=self.store.enqueue_alertmanager(self.items(),1)[0]['id']
        with redirect_stdout(io.StringIO()):self.assertTrue(CORE['process_alertmanager'](self.agent,self.store))
        job=json.loads(self.store.db.execute('SELECT data FROM alertmanager_jobs').fetchone()[0])
        self.assertEqual(job['state'],'complete');self.assertTrue(job['card_ids'])
        run=json.loads(self.store.db.execute('SELECT data FROM runs').fetchone()[0])
        self.assertEqual(run['mode'],'alertmanager')
        self.assertEqual(run['initiator']['alertmanager_job'],identity)
        self.assertEqual(self.store.db.execute('SELECT status FROM deliveries').fetchone()[0],'pending')
        with patch.object(self.agent,'send_email') as smtp,redirect_stdout(io.StringIO()):self.store.flush(self.agent,True)
        smtp.assert_not_called()
        self.assertEqual(self.store.db.execute('SELECT status FROM deliveries').fetchone()[0],'shadow')

    def test_partial_run_is_saved(self):
        self.agent.request_model=lambda context:{'events':[]}
        self.store.enqueue_alertmanager(self.items(),1)
        with redirect_stdout(io.StringIO()):CORE['process_alertmanager'](self.agent,self.store)
        self.assertEqual(self.store.db.execute('SELECT state FROM alertmanager_jobs').fetchone()[0],'partial')
        self.assertEqual(self.store.db.execute('SELECT count(*) FROM runs').fetchone()[0],1)

    def test_actual_cli_http_to_model_to_saved_result(self):
        class Model(BaseHTTPRequestHandler):
            def log_message(self,*args):return
            def do_POST(self):
                json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                answer=json.dumps({'choices':[{'finish_reason':'stop','message':{'content':json.dumps({'events':[event()]})}}]}).encode()
                self.send_response(200);self.send_header('Content-Length',str(len(answer)));self.end_headers();self.wfile.write(answer)
        with HTTPServer(('127.0.0.1',0),Model) as model:
            thread=threading.Thread(target=model.serve_forever,daemon=True);thread.start()
            with socket.socket() as available:
                available.bind(('127.0.0.1',0));port=available.getsockname()[1]
            self.config['alertmanager']['port']=port
            self.config['model']['url']='http://127.0.0.1:'+str(model.server_address[1])
            self.config['database']='cli.sqlite'
            self.path.write_text(json.dumps(self.config),encoding='utf-8')
            process=subprocess.Popen(['python3.8',str(ROOT/'telemetry-agent.py'),'--config',str(self.path),
                                      'alertmanager','--shadow'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,universal_newlines=True)
            try:
                url='http://127.0.0.1:'+str(port)
                deadline=time.monotonic()+15
                while True:
                    try:
                        with HTTP.open(url+'/-/healthy',timeout=1) as response:self.assertEqual(response.status,200)
                        break
                    except (OSError,urllib.error.URLError):
                        if process.poll() is not None or time.monotonic()>deadline:self.fail('receiver did not start')
                        time.sleep(.05)
                status,result=post(url+'/alertmanager',payload());self.assertEqual(status,202)
                identity=result['jobs'][0]['id']
                while True:
                    db=CORE['Store'](self.folder/'cli.sqlite.shadow')
                    try:row=db.db.execute('SELECT state,data FROM alertmanager_jobs WHERE id=?',(identity,)).fetchone()
                    finally:db.db.close()
                    if row and row[0]=='complete':break
                    if time.monotonic()>deadline:self.fail('investigation did not finish')
                    time.sleep(.05)
                self.assertTrue(json.loads(row[1])['run_id'])
            finally:
                process.send_signal(signal.SIGINT)
                stdout,stderr=process.communicate(timeout=15)
                model.shutdown();thread.join(timeout=3)
            self.assertNotIn(TOKEN,stdout+stderr)
            self.assertIn('"status": "complete"',stdout)
            self.assertIn('"delivery_status": "shadow"',stdout)


if __name__=='__main__':unittest.main()
