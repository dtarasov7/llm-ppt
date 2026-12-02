#!/usr/bin/env python3
"""Check shared index selection for online and profile-free manual investigation."""
import io
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
CORE = runpy.run_path(str(ROOT / 'telemetry-agent.py'))
START, END = 1796090340, 1796090460


class Response(io.BytesIO):
    status = 200


class ProfileIndices(unittest.TestCase):
    def setUp(self):
        self.config = {'model': {'name':'fixture','url':'http://model'},
            'sources': {'logs': {'type':'opensearch','url':'http://logs',
                'search': {'index_patterns':['logs-*'], 'fixed_filters':{'environment':'prod'}}}},
            'services': {'checkout': {'opensearch_source':'logs','logs': {
                'time_field':'@timestamp','message_field':'message','service_field':'service','group_field':'signature'},
                'context':'PROFILE_ONLY_CONTEXT'}}}
        self.agent = self.make(self.config)
        self.calls = []
        self.indices = ['logs-b','foreign','logs-a']
        owner = self
        class Opener:
            def open(self, request, timeout):
                owner.calls.append(request)
                if '/_resolve/index/' in request.full_url:
                    result={'indices':[{'name':name,'attributes':['open']} for name in owner.indices]}
                else:
                    result={'hits':{'total':{'value':1},'hits':[
                        {'_id':'one','_index':'logs-a','_source':{'message':'failure','@timestamp':'fixture'}}]},
                        'aggregations':{'groups':{'sum_other_doc_count':0,'buckets':[{'key':'error','doc_count':1}]}}}
                return Response(json.dumps(result).encode())
        self.agent.openers[id(self.agent.config['sources']['logs'])] = Opener()

    def make(self, config):
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=str(ROOT)) as f:
            json.dump(config,f);f.flush()
            return CORE['Agent'](CORE['configure'](Path(f.name)))

    def test_online_reads_only_indices_selected_by_the_source(self):
        result=self.agent.collect('checkout','opensearch',START,END,'')
        self.assertIn('/_resolve/index/logs-*',self.calls[0].full_url)
        self.assertEqual(urlsplit(self.calls[1].full_url).path,'/logs-a,logs-b/_search')
        filters=json.loads(self.calls[1].data)['query']['bool']['filter']
        self.assertIn({'term':{'environment':'prod'}},filters)
        self.assertIn({'term':{'service':'checkout'}},filters)
        self.assertEqual(result['data']['examples'][0]['index'],'logs-a')

    def test_profile_cannot_override_index_selection(self):
        self.config['services']['checkout']['logs']['index']='foreign'
        with self.assertRaises(CORE['Problem']):
            self.make(self.config)

    def test_too_many_indices_fail_before_search(self):
        self.agent.limits['series']=1
        with self.assertRaises(CORE['Problem']):
            self.agent.collect('checkout','opensearch',START,END,'')
        self.assertEqual(len(self.calls),1)

    def test_manual_ignores_profiles_and_their_context(self):
        contexts=[]
        def model(context):
            contexts.append(context)
            event={k:'' for k in ('signal','summary','impact','cause','missing','mitigation','prevention')}
            event.update(severity='info',confidence='low',hypotheses=[],references=['E1'])
            return {'events':[event]}
        self.agent.request_model=model
        result=self.agent.investigate(None,START,END,'manual','Check errors')
        self.assertEqual(result['status'],'complete',result['issues'])
        self.assertNotIn('PROFILE_ONLY_CONTEXT',json.dumps(contexts))
        self.assertEqual(contexts[0]['available_reads'],{})
        self.assertEqual(len(self.calls),1)
        with self.assertRaises(CORE['Problem']):
            self.agent.investigate('checkout',START,END,'manual','Check errors')

    def test_cli_accepts_service_only_for_online(self):
        for mode,expected in [('manual',False),('online',True)]:
            p=subprocess.run(['python3.8',str(ROOT/'telemetry-agent.py'),'--config','unused.yml',mode,'--help'],
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,universal_newlines=True)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertEqual('--service' in p.stdout,expected)
        rejected=subprocess.run(['python3.8',str(ROOT/'telemetry-agent.py'),'--config','unused.yml',
                                 'manual','--service','checkout'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                 universal_newlines=True)
        self.assertEqual(rejected.returncode,2)
        self.assertIn('unrecognized arguments',rejected.stderr)



if __name__=='__main__':
    unittest.main()
