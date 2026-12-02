#!/usr/bin/env python3
"""Проверки диалога, изоляции процесса и настоящего интерфейса curses в PTY."""
import argparse
import curses
import fcntl
import json
import os
from pathlib import Path
import pty
import runpy
import select
import signal
import sqlite3
import struct
import subprocess
import sys
import tempfile
import termios
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
CORE = runpy.run_path(str(ROOT / 'telemetry-agent.py'))


def event(refs):
    value = {key: key for key in ('signal', 'summary', 'impact', 'cause', 'missing', 'mitigation', 'prevention')}
    value.update(confidence='low', severity='warning', hypotheses=[], references=refs)
    return value


def fake_http(self, endpoint, path='', query=None, body=None, **kwargs):
    if path == '/v1/chat/completions':
        context = json.loads(body['messages'][1]['content'])
        turns = context.get('conversation', [])
        if 'Долго' in context['question']:
            time.sleep(30)
        answer = ({'ask': 'Какой узел? Прикрепите конфигурацию.'} if not turns
                  else {'events': [event(list(context['evidence']))]})
        return {'choices': [{'message': {'content': json.dumps(answer)}, 'finish_reason': 'stop'}]}
    return {'status': 'success', 'data': [{'__name__': 'redis_up', 'instance': 'redis-1'}]}


class ChatTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=str(ROOT))
        self.root = Path(self.temp.name)
        self.config_path = self.root / 'config.yml'
        self.config_path.write_text(json.dumps({
            'model': {'url': 'http://fixture', 'name': 'fixture'},
            'sources': {'prom': {'type': 'prometheus', 'url': 'http://fixture'}},
            'limits': {'deadline': 10}}), encoding='utf-8')
        self.config = CORE['configure'](self.config_path)
        self.agent = CORE['Agent'](self.config)
        self.args = argparse.Namespace(at='2026-12-01T10:00:00+03:00', skill=None,
                                       question=None, file=None, text=None)
        self.chat = CORE['ManualTUI'](self.agent, self.root / 'state.sqlite3', self.args)
        self.addCleanup(self.chat.cancel)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(signal.setitimer, signal.ITIMER_REAL, 0)

    def send(self, text):
        self.chat.editor = text
        self.chat.cursor = len(text)
        self.chat.submit()

    def wait(self):
        end = time.monotonic() + 5
        while self.chat.process and time.monotonic() < end:
            self.chat.poll()
            time.sleep(.01)
        self.assertIsNone(self.chat.process, self.chat.status)

    def test_multi_turn_clarification_files_and_sqlite(self):
        with mock.patch.object(CORE['Agent'], 'http', fake_http):
            self.send('Почему тормозит API?')
            self.wait()
            self.assertEqual(self.chat.conversation['turns'][0]['status'], 'needs_input')
            original = json.loads(json.dumps(self.chat.conversation['evidence']))
            path = self.root / 'redis config.txt'
            path.write_text('host=redis-1\nmaxmemory=1GB', encoding='utf-8')
            self.chat.command('/attach ' + json.dumps(str(path)))
            self.send('Узел redis-1, смотри файл')
            self.wait()
            self.assertEqual(len(self.chat.conversation['turns']), 2)
            self.assertEqual(self.chat.conversation['turns'][-1]['status'], 'complete')
            for key, value in original.items():
                self.assertEqual(self.chat.conversation['evidence'][key], value)
            self.assertIn('maxmemory', self.chat.conversation['evidence']['input']['text'])
            self.assertEqual(self.chat.attachments, [])
            self.chat.attachments = [('next.txt', 'new data')]
            self.send('Ещё одно вложение')
            self.wait()
            self.assertIn('maxmemory', self.chat.conversation['evidence']['input']['text'])
            self.assertIn('new data', self.chat.conversation['evidence']['input_3']['text'])
        with sqlite3.connect(str(self.root / 'state.sqlite3')) as db:
            runs = [json.loads(row[0]) for row in db.execute('SELECT data FROM runs')]
        self.assertEqual(len(runs), 3)
        self.assertTrue(all(run['initiator']['interface'] == 'tui' for run in runs))
        self.assertEqual(len(runs[-1]['conversation']), 2)

    def test_cancel_keeps_context_files_and_draft(self):
        self.chat.attachments = [('test.txt', 'saved')]
        with mock.patch.object(CORE['Agent'], 'http', fake_http):
            start = time.monotonic()
            self.send('Долго')
            self.assertLess(time.monotonic() - start, 1)
            self.chat.editor = 'Черновик'
            self.chat.cancel()
        self.assertIsNone(self.chat.process)
        self.assertEqual(self.chat.editor, 'Черновик')
        self.assertEqual(self.chat.attachments, [('test.txt', 'saved')])
        self.assertEqual(self.chat.conversation['turns'], [])

    def test_deadline_is_enforced_in_worker_main_thread(self):
        self.agent.limits['deadline'] = 1
        with mock.patch.object(CORE['Agent'], 'http', fake_http):
            self.send('Долго')
            self.wait()
        turn = self.chat.conversation['turns'][-1]
        self.assertEqual(turn['status'], 'partial')
        self.assertIn('operation deadline exceeded', turn['issues'])

    def test_failed_storage_retains_attachments_for_retry(self):
        self.chat.database = self.root  # a directory cannot be opened as SQLite
        self.chat.attachments = [('file.txt', 'data')]
        with mock.patch.object(CORE['Agent'], 'http', fake_http):
            self.send('Проверь')
            self.wait()
        self.assertEqual(self.chat.conversation['turns'], [])
        self.assertEqual(self.chat.attachments, [('file.txt', 'data')])
        self.assertIn('OperationalError', '\n'.join(self.chat.transcript))

    def test_unavailable_source_still_allows_clarification(self):
        original = self.agent.http
        def unavailable(endpoint, path='', **kwargs):
            if path != '/v1/chat/completions':
                raise CORE['Problem']('fixture source unavailable')
            return fake_http(self.agent, endpoint, path, **kwargs)
        self.agent.http = unavailable
        run = self.agent.investigate(None, 1796100000, 1796100600, 'manual', 'Check',
                                     conversation={'turns': [], 'evidence': {}})
        self.assertIn('clarification', run)
        self.assertEqual(run['status'], 'partial')
        self.assertEqual(run['source_coverage'][0]['status'], 'failed')
        self.agent.http = original

    def test_new_and_at_reset_context(self):
        self.chat.conversation['turns'].append({'question': 'old'})
        self.chat.attachments = [('old', 'old')]
        identity = self.chat.session
        self.chat.command('/at 2026-12-01T11:00:00+03:00')
        self.assertNotEqual(self.chat.session, identity)
        self.assertEqual(self.chat.conversation['turns'], [])
        self.assertEqual(self.chat.attachments, [])
        self.assertEqual(CORE['iso'](self.chat.at), '2026-12-01T08:00:00+00:00')

    def test_bounds_and_unknown_commands_keep_input(self):
        path = self.root / 'big'
        path.write_text('x' * self.agent.limits['input_bytes'])
        with self.assertRaises(CORE['Problem']):
            self.chat.command('/attach ' + str(path))
        self.assertEqual(self.chat.attachments, [])
        self.chat.editor = '/shell ls'
        with self.assertRaises(CORE['Problem']):
            self.chat.submit()
        self.assertEqual(self.chat.editor, '/shell ls')
        self.chat.conversation['evidence'] = {'input': {'text': 'x' * self.agent.limits['context_bytes']}}
        with self.assertRaises(CORE['Problem']):
            self.send('продолжай')
        self.assertIsNone(self.chat.process)

    def test_paste_is_text_and_history_restores_draft(self):
        self.chat.handle_key('paste_begin', curses)
        for char in 'текст\n\x07\x11':
            self.chat.handle_key(char, curses)
        self.chat.handle_key('paste_end', curses)
        self.assertEqual(self.chat.editor, 'текст\n')
        self.assertFalse(self.chat.closed)
        self.assertIsNone(self.chat.process)
        self.chat.history, self.chat.history_index = ['one', 'two'], 2
        self.chat.editor = 'черновик'
        self.chat.handle_key('\x10', curses)
        self.assertEqual(self.chat.editor, 'two')
        self.chat.handle_key('\x0e', curses)
        self.assertEqual(self.chat.editor, 'черновик')

    def test_raw_control_sequences_are_not_rendered(self):
        lines = CORE['tui_wrap']('слово 界\n\x1b[31mred\tend', 10)
        self.assertNotIn('\x1b', ''.join(lines))
        self.assertIn('界', ''.join(lines))

    def test_secrets_are_redacted_in_transcript_history_and_storage(self):
        self.config['model']['token_env'] = 'TUI_FIXTURE_TOKEN'
        with mock.patch.dict(os.environ, {'TUI_FIXTURE_TOKEN': 'fixture-secret-token'}):
            self.agent = CORE['Agent'](self.config)
            self.chat = CORE['ManualTUI'](self.agent, self.root / 'state.sqlite3', self.args)
            with mock.patch.object(CORE['Agent'], 'http', fake_http):
                self.chat.attachments = [('file.txt', 'fixture-secret-token')]
                self.send('Проверь fixture-secret-token')
                self.wait()
        self.assertNotIn('fixture-secret-token', json.dumps(self.chat.conversation))
        self.assertNotIn('fixture-secret-token', '\n'.join(self.chat.transcript))
        with sqlite3.connect(str(self.root / 'state.sqlite3')) as db:
            self.assertNotIn('fixture-secret-token', db.execute('SELECT data FROM runs').fetchone()[0])

    def test_clarification_must_be_single_valid_action(self):
        self.agent.http = lambda *a, **k: {'status': 'success', 'data': []}
        for result in ({'ask': ''}, {'ask': 'question', 'events': []}, {'ask': []}):
            self.agent.request_model = lambda context: result
            run = self.agent.investigate(None, 1796100000, 1796100600, 'manual', 'Check',
                                         conversation={'turns': [], 'evidence': {}})
            self.assertEqual(run['status'], 'partial')
            self.assertNotIn('clarification', run)

    def test_cli_retains_schema_and_rejects_tui_without_tty(self):
        for options in (['--tui', '--config', str(self.config_path), 'manual'],
                        ['--config', str(self.config_path), '--tui', 'manual']):
            result = subprocess.run([sys.executable, str(ROOT / 'telemetry-agent.py')] + options,
                                    capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertIn('интерактивный терминал', result.stderr.decode())
            self.assertNotIn('unrecognized arguments', result.stderr.decode())
        result = subprocess.run([sys.executable, str(ROOT / 'telemetry-agent.py'), '--tui',
                                 '--config', str(self.config_path), 'online'], capture_output=True)
        self.assertIn('--tui is only supported with manual', result.stderr.decode())
        result = subprocess.run([sys.executable, str(ROOT / 'telemetry-agent.py'), '--config',
                                 str(self.config_path), 'manual', '--tui'], capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn('интерактивный терминал', result.stderr.decode())
        self.assertFalse((self.root / 'telemetry.sqlite3').exists())
        with mock.patch.object(CORE['Agent'], 'http', fake_http):
            run = self.agent.investigate(None, 1796100000, 1796100600, 'manual', 'Check')
        self.assertEqual(run['status'], 'partial')  # ask is accepted only in TUI
        self.assertNotIn('clarification', run)

    def test_real_curses_dialogue_in_pty(self):
        fixture = self.root / 'driver.py'
        # The same API fixture is inherited by fork; no external model or sources are required.
        fixture.write_text('import runpy, json, time\n'
                           + 'core=runpy.run_path(' + repr(str(ROOT / 'telemetry-agent.py')) + ')\n'
                           + 'def event(refs):\n'
                           + '    v={k:k for k in ("signal","summary","impact","cause","missing","mitigation","prevention")}\n'
                           + '    v.update(confidence="low",severity="warning",hypotheses=[],references=refs)\n'
                           + '    return v\n'
                           + 'def http(self, endpoint, path="", query=None, body=None, **kw):\n'
                           + '    if body:\n'
                           + '        c=json.loads(body["messages"][1]["content"])\n'
                           + '        a={"ask":"Какой узел?"} if not c["conversation"] else {"events":[event(list(c["evidence"]))]}\n'
                           + '        return {"choices":[{"message":{"content":json.dumps(a)}}]}\n'
                           + '    return {"status":"success","data":[{"__name__":"up"}]}\n'
                           + 'core["Agent"].http=http\nraise SystemExit(core["main"]())\n', encoding='utf-8')
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack('HHHH', 28, 110, 0, 0))
        process = subprocess.Popen([sys.executable, str(fixture), '--config', str(self.config_path),
                                    'manual', '--tui', '--at', self.args.at], stdin=slave, stdout=slave,
                                   stderr=slave, env=dict(os.environ, TERM='xterm-256color', LC_ALL='C.UTF-8'),
                                   start_new_session=True)
        os.close(slave)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        output = bytearray()
        def until(predicate):
            end = time.monotonic() + 8
            while time.monotonic() < end:
                if select.select([master], [], [], .05)[0]:
                    try:
                        output.extend(os.read(master, 65536))
                    except OSError:
                        break
                if predicate():
                    return
                if process.poll() is not None:
                    break
            self.fail('PTY did not reach expected state: ' + output.decode(errors='replace')[-2000:])
        until(lambda: 'Введите вопрос'.encode() in output)
        os.write(master, 'Почему тормозит?'.encode() + b'\x07')
        until(lambda: 'Какой узел?'.encode() in output)
        os.write(master, 'redis-1'.encode() + b'\x07')
        until(lambda: b'complete' in output)
        os.write(master, b'\x1b[5~\x1b[6~')
        fcntl.ioctl(master, termios.TIOCSWINSZ, struct.pack('HHHH', 20, 80, 0, 0))
        process.send_signal(signal.SIGWINCH)
        os.write(master, b'\x11')
        process.wait(timeout=5)
        self.assertEqual(process.returncode, 0, output.decode(errors='replace')[-2000:])
        with sqlite3.connect(str(self.root / 'telemetry.sqlite3')) as db:
            runs = [json.loads(row[0]) for row in db.execute('SELECT data FROM runs')]
        self.assertEqual(len(runs), 2)
        final = next(run for run in runs if run['status'] == 'complete')
        self.assertEqual(final['conversation'][0]['question'], 'Почему тормозит?')


if __name__ == '__main__':
    signal.signal(signal.SIGALRM, CORE['deadline'])
    unittest.main()
