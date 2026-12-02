#!/usr/bin/env python3
"""Exercise routing, discovery and isolation of named telemetry connections."""
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
CORE = runpy.run_path(str(ROOT / 'telemetry-agent.py'))
START, END = 1796090340, 1796090460


class Response(io.BytesIO):
    status = 200


class Endpoints:
    def __init__(self):
        self.calls = []

    def open(self, request, timeout):
        self.calls.append(request)
        host = urlsplit(request.full_url).hostname
        side = host[-1]
        if host.startswith('os'):
            data = {'indices': [{'name': 'logs-' + side, 'attributes': ['open']}]}
        elif host.startswith('prom'):
            data = {'status': 'success', 'data': [{'__name__': 'load', 'site': side}]}
        else:
            data = {'status': 'success', 'data': (['site','app'] if urlsplit(request.full_url).path.endswith('/labels') else [{'site': side, 'app': 'api'}])}
        return Response(json.dumps(data).encode())


class MultipleSources(unittest.TestCase):
    def setUp(self):
        self.sources, self.scope = {}, {}
        for kind, prefix in [('opensearch', 'os'), ('prometheus', 'prom'), ('loki', 'loki')]:
            entries = []
            for side in ('a', 'b'):
                name = prefix + '-' + side
                self.sources[name] = {'type': kind, 'url': 'http://' + prefix + side}
                search = ({'index_patterns': ['logs-' + side]} if kind=='opensearch'
                          else {'labels': {'site': side}, 'filter_labels': ['app']})
                self.sources[name]['search'] = search
                entries.append(dict(search, source=name))
            self.scope[kind] = entries
        self.agent = self.make()
        self.endpoints = Endpoints()
        for endpoint in self.agent.config['sources'].values():
            self.agent.openers[id(endpoint)] = self.endpoints

    def make(self, sources=None):
        config = {'model': {'url': 'http://model', 'name': 'fixture'},
                  'sources': self.sources if sources is None else sources}
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=str(ROOT)) as f:
            json.dump(config, f)
            f.flush()
            return CORE['Agent'](CORE['configure'](Path(f.name)))

    def explore(self, kind, instance='', **extra):
        operation = {'opensearch': 'index_list', 'prometheus': 'metric_names', 'loki': 'log_streams'}[kind]
        return self.agent.explore(self.scope, dict(source=kind, instance=instance, operation=operation, **extra), START, END)

    def test_routes_both_instances_of_each_type(self):
        for kind, entries in self.scope.items():
            for entry in entries:
                name = entry['source']
                value = self.explore(kind, name)
                self.assertEqual(value['instance'], name)
                self.assertEqual(urlsplit(value['reference']['url']).hostname,
                                 urlsplit(self.sources[name]['url']).hostname)
                if kind=='opensearch':
                    self.assertEqual(value['data']['indices'], ['logs-' + name[-1]])
                else:
                    query = parse_qs(urlsplit(self.endpoints.calls[-1].full_url).query)
                    self.assertIn('site="' + name[-1] + '"', query['match[]'][0])
        self.assertEqual(len(self.endpoints.calls), 6)

    def test_ambiguous_or_foreign_instance_is_rejected(self):
        for name in ('', 'unknown', 'prom-other'):
            with self.subTest(instance=name), self.assertRaises(CORE['ReadRejected']):
                self.explore('prometheus', name)
        self.assertEqual(self.endpoints.calls, [])

    def test_instance_must_belong_to_selected_type(self):
        with self.assertRaises(CORE['ReadRejected']):
            self.explore('loki', 'prom-a')
        self.assertEqual(self.endpoints.calls, [])

    def test_filters_cannot_override_selected_instance_limits(self):
        for side in ('a', 'b'):
            with self.assertRaises(CORE['ReadRejected']):
                self.explore('prometheus', 'prom-' + side, filters={'site': 'other'})
        self.assertEqual(self.endpoints.calls, [])

    def test_index_permissions_are_not_shared_between_instances(self):
        with self.assertRaises(CORE['ReadRejected']):
            self.agent.explore(self.scope, {'source': 'opensearch', 'instance': 'os-a',
                                          'operation': 'count_logs', 'index': 'logs-b'}, START, END)
        self.assertEqual(self.endpoints.calls, [])

    def test_single_connection_needs_no_instance_argument(self):
        single = {kind: [entries[0]] for kind, entries in self.scope.items()}
        for kind in single:
            request = {'source': kind, 'operation': {'opensearch': 'index_list', 'loki': 'log_streams',
                                                    'prometheus': 'metric_names'}[kind]}
            value = self.agent.explore(single, request, START, END)
            self.assertEqual(value['instance'], single[kind][0]['source'])

    def test_invalid_source_search_options_are_rejected(self):
        for search in (None, [], {'unknown':True}, {'labels':{'site':123}}, {'filter_labels':['__name__']}):
            sources = json.loads(json.dumps(self.sources))
            sources['prom-a']['search'] = search
            with self.subTest(search=search), self.assertRaises(CORE['Problem']):
                self.make(sources)

    def test_all_configured_connections_are_covered_without_model_reads(self):
        contexts = []
        def model(context):
            contexts.append(context)
            event = {k: 'fixture' for k in ('signal', 'summary', 'impact', 'cause', 'missing', 'mitigation', 'prevention')}
            event.update(confidence='low', severity='info', hypotheses=[], references=['E1'])
            return {'events': [event]}
        self.agent.request_model = model
        run = self.agent.investigate(None, START, END, 'manual', 'Check telemetry')
        self.assertEqual(set(item['instance'] for item in run['source_coverage']), set(self.sources))
        self.assertEqual(len(contexts), 1)
        self.assertEqual(len(self.endpoints.calls), 6)
        self.assertTrue(all(item['status']=='ok' for item in run['source_coverage']), run['issues'])

    def test_sources_only_configuration_needs_no_profile(self):
        agent = self.make(None)
        for endpoint in agent.config['sources'].values():
            agent.openers[id(endpoint)] = self.endpoints
        contexts = []
        def model(context):
            contexts.append(context)
            event = {k:'fixture' for k in ('signal','summary','impact','cause','missing','mitigation','prevention')}
            event.update(confidence='low', severity='info', hypotheses=[], references=['E1'])
            return {'events':[event]}
        agent.request_model = model
        run = agent.investigate(None, START, END, 'manual', 'Check telemetry')
        self.assertEqual(run['status'], 'complete', run['issues'])
        self.assertEqual(len(run['source_coverage']), 6)
        self.assertEqual(len(self.endpoints.calls), 6)

    def test_jaeger_instances_are_discovered_and_can_be_queried(self):
        for name, api in [('traces-a','legacy'), ('traces-b','v3')]:
            self.agent.config['sources'][name] = {'type':'jaeger', 'url':'http://'+name, 'api':api}
        requests = []
        def http(endpoint, path='', query=None, **kwargs):
            requests.append((endpoint['url'], path))
            return {'services' if endpoint.get('api')=='v3' else 'data':['checkout']}
        self.agent.http = http
        contexts = []
        def model(context):
            contexts.append(context)
            return {'events': []}
        self.agent.request_model = model
        run = self.agent.investigate(None, START, END, 'manual', 'Check traces')
        for name in ('traces-a', 'traces-b'):
            entry = next(v for v in run['source_coverage'] if v['instance']==name)
            self.assertEqual(entry['status'], 'ok')
            self.assertFalse(entry['empty'])
        self.assertIn(('http://traces-a', '/api/services'), requests)
        self.assertIn(('http://traces-b', '/api/v3/services'), requests)
        scope = CORE['discovery_sources'](self.agent.config)
        calls = []
        self.agent.jaeger = lambda endpoint, service, start, end, trace_id: (calls.append((endpoint['url'],service)) or [], {})
        result = self.agent.explore(scope, {'source':'jaeger','instance':'traces-b',
                                          'operation':'trace_search','argument':'checkout'}, START, END)
        self.assertEqual(calls, [('http://traces-b','checkout')])
        self.assertEqual(result['instance'], 'traces-b')

    def test_diagnostic_only_connection_is_not_automatically_read(self):
        self.agent.config['sources']['prom-b']['telemetry'] = False
        self.agent.request_model = lambda context: {'events': []}
        run = self.agent.investigate(None, START, END, 'manual', 'Check telemetry')
        self.assertNotIn('prom-b', [v['instance'] for v in run['source_coverage']])

    def test_failed_connection_does_not_skip_other_instances(self):
        original = self.endpoints.open
        def fail_one(request, timeout):
            if urlsplit(request.full_url).hostname == 'osa':
                raise OSError('fixture unavailable')
            return original(request, timeout)
        self.endpoints.open = fail_one
        self.agent.request_model = lambda context: {'events': []}
        run = self.agent.investigate(None, START, END, 'manual', 'Check telemetry')
        statuses = {item['instance']:item['status'] for item in run['source_coverage']}
        self.assertEqual(statuses['os-a'], 'failed')
        self.assertTrue(all(status=='ok' for name,status in statuses.items() if name!='os-a'))
        self.assertEqual(run['status'], 'partial')

    def test_model_can_read_two_connections_and_audit_remains_distinct(self):
        contexts = []
        def model(context):
            contexts.append(context)
            if len(contexts)<=2:
                # Also exercise adapting the read envelope to scoped exploration.
                return {'read': {'source': 'prometheus', 'instance': 'prom-' + ('a' if len(contexts)==1 else 'b'),
                                 'operation': 'metric_names'}}
            event = {k: 'fixture' for k in ('signal', 'summary', 'impact', 'cause', 'missing', 'mitigation', 'prevention')}
            event.update(confidence='low', severity='info', hypotheses=[], references=['E3', 'E4'])
            return {'events': [event]}
        self.agent.request_model = model
        run = self.agent.investigate(None, START, END, 'manual', 'Compare both sites')
        self.assertEqual(run['status'], 'complete', run['issues'])
        self.assertEqual(set(contexts[0]['discovery']['prometheus']['instances']), {'prom-a', 'prom-b'})
        self.assertEqual(set(v['instance'] for v in run['evidence'].values()), set(self.sources))
        self.assertEqual(len(self.endpoints.calls), 6)
        self.assertEqual([q['instance'] for q in run['queries'] if q.get('status')=='reused'], ['prom-a', 'prom-b'])


if __name__ == '__main__':
    unittest.main()
