#!/usr/bin/env python3
"""Check OSS instance configuration, selection and connection isolation."""
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CORE = runpy.run_path(str(ROOT / 'telemetry-agent.py'))
START, END = 1796090340, 1796090460


class Response(io.BytesIO):
    status = 200


class OssConfig(unittest.TestCase):
    def make(self, oss, **extra):
        config = {'model': {'name':'fixture', 'url':'http://model'}, 'oss':oss}
        config.update(extra)
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=str(ROOT)) as f:
            json.dump(config, f)
            f.flush()
            return CORE['Agent'](CORE['configure'](Path(f.name)))

    def test_operator_can_select_second_instance_by_its_url(self):
        agent = self.make({'grafana':[
            {'name':'grafana-1','url':'http://grafana-a'},
            {'name':'grafana-2','url':'http://grafana-b','datasources':['prom-main']}]})
        calls, contexts = [], []
        class Opener:
            def open(self, request, timeout):
                calls.append(request.full_url)
                return Response(json.dumps({'database':'ok','version':'12.0.2'}).encode())
        for endpoint in agent.config['sources'].values():
            agent.openers[id(endpoint)] = Opener()
        def model(context):
            contexts.append(context)
            if len(contexts)==1:
                selected = next(name for name, value in context['diagnostics'].items()
                                if value['url']=='http://grafana-b')
                return {'diagnose':{'target':selected,'operation':'health'}}
            event = {k:'fixture' for k in ('signal','summary','impact','cause','missing','mitigation','prevention')}
            event.update(confidence='low', severity='info', hypotheses=[], references=['E1'])
            return {'events':[event]}
        agent.request_model=model
        run=agent.investigate(None,START,END,'manual','Check grafana-b')
        self.assertEqual(run['status'],'complete',run['issues'])
        self.assertEqual(calls,['http://grafana-b/api/health'])
        self.assertEqual(run['source_coverage'],[])
        self.assertNotIn('discovery',contexts[0])
        self.assertEqual(contexts[0]['diagnostics']['grafana.grafana-2']['name'],'grafana-2')
        self.assertEqual(contexts[0]['diagnostics']['grafana.grafana-2']['operations']['datasource'],['prom-main'])
        self.assertNotIn('datasource',contexts[0]['diagnostics']['grafana.grafana-1']['operations'])

    def test_same_instance_name_in_different_product_groups_is_allowed(self):
        agent=self.make({'grafana':[{'name':'prod','url':'http://grafana'}],
                         'prometheus':[{'name':'prod','url':'http://prometheus'}]})
        self.assertEqual(set(agent.config['oss_targets']),{'grafana.prod','prometheus.prod'})
        self.assertTrue(all(not v['telemetry'] for v in agent.config['sources'].values()))

    def test_invalid_instances_are_rejected(self):
        cases=[{'unsupported':[{'name':'x','url':'http://x'}]}, {'grafana':{}},
               {'grafana':[{'url':'http://x'}]}, {'grafana':[{'name':'x'}]},
               {'grafana':[{'name':'x','url':'http://x','datasources':['valid'], 'unknown':True}]},
               {'grafana':[{'name':'x','url':'http://x'},{'name':'x','url':'http://y'}]},
               {'kafka':[{'name':'x','url':'http://kafka'}]},
               {'grafana':[{'name':'x','url':'http://user:password@x'}]}]
        for value in cases:
            with self.subTest(value=value), self.assertRaises(CORE['Problem']):
                self.make(value)

    def test_unknown_sections_and_misplaced_product_connections_are_rejected(self):
        oss = {'grafana':[{'name':'one','url':'http://grafana'}]}
        for extra in ({'unexpected_section':{}},
                      {'services':{'app':{'unexpected_profile_option':'x'}}},
                      {'sources':{'grafana':{'type':'grafana','url':'http://grafana'}}}):
            with self.subTest(extra=extra), self.assertRaises(CORE['Problem']):
                self.make(oss, **extra)

    def test_instance_object_allowlists_are_preserved(self):
        agent=self.make({'grafana':[{'name':'a','url':'http://a','datasources':['one']},
                                   {'name':'b','url':'http://b','datasources':['two']}]})
        with self.assertRaises(CORE['ReadRejected']):
            agent.diagnose(agent.config['oss_targets'],'grafana.a','datasource','two',START,END)


if __name__=='__main__':
    unittest.main()
