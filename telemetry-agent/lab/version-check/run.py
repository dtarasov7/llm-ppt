#!/usr/bin/env python3
"""Collect real container failures, then exercise the installed Skills with an LLM."""
import argparse
import json
import os
from pathlib import Path
import runpy
import subprocess
import time
import urllib.request

ROOT = Path(__file__).resolve().parent
CORE = runpy.run_path(str(ROOT.parents[1] / 'telemetry-agent.py'))
HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))
COMPOSE = ['docker', 'compose', '-f', str(ROOT / 'compose.yml')]


def docker(*args):
    p = subprocess.run(COMPOSE + list(args), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True, timeout=100)
    if p.returncode:
        raise RuntimeError(p.stdout[-2000:])
    return p.stdout


def get(url):
    with HTTP.open(url, timeout=15) as response:
        return json.load(response)


def collect():
    samples = {}
    for port in (29092, 29093):
        data = get('http://127.0.0.1:%s/api/v1/status/buildinfo' % port)['data']
        targets = get('http://127.0.0.1:%s/api/v1/targets' % port)['data']['activeTargets']
        samples[str(port)] = {'buildinfo': data, 'targets': [t for t in targets if t['scrapePool']=='broken-content-type']}
    assert samples['29092']['targets'][0]['health']=='up',samples
    assert samples['29093']['targets'][0]['health']=='down',samples
    oslogs = docker('logs', '--no-log-prefix', 'os-bad')
    assert 'unknown setting [compatibility.override_main_response_version]' in oslogs,oslogs[-1200:]
    kafkalogs = docker('logs', '--no-log-prefix', 'kafka-bad')
    assert 'process.roles' in kafkalogs,kafkalogs[-1200:]
    kafka_version = docker('run', '--rm', '--no-deps', '--entrypoint', '/opt/kafka/bin/kafka-topics.sh', 'kafka-bad', '--version')
    redis_code = '''import socket,json

def call(s,cmd):
 s.sendall((cmd+'\\r\\n').encode()); data=s.recv(32768); return data.decode(errors='replace')
result={}
for host in ('redis7','redis8'):
 conns=[socket.create_connection((host,6379),timeout=3) for _ in range(8)]
 result[host]={'info':call(conns[0],'INFO server'),'responses':[call(s,'PING') for s in conns], 'stats':call(conns[0],'INFO stats')}
 for s in conns: s.close()
print(json.dumps(result))
'''
    redis = json.loads(docker('exec', '-T', 'exporter', 'python', '-c', redis_code))
    assert 'max number of clients' in str(redis['redis7']),redis
    assert 'redis_version:8.' in redis['redis8']['info'],redis
    osversion = docker('run', '--rm', '--no-deps', '--entrypoint', '/usr/share/opensearch/bin/opensearch', 'os-bad', '--version')
    samples['opensearch']={'binary_version':osversion.strip(), 'startup_log':oslogs[-9000:]}
    samples['kafka']={'binary_version':kafka_version.strip(), 'startup_log':kafkalogs[-5000:], 'configuration':(ROOT/'kafka-zk.properties').read_text()}
    samples['redis']=redis
    return samples


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--model-url',default='http://192.168.1.44:8080')
    parser.add_argument('--collect-only',action='store_true')
    parser.add_argument('--case',choices=['opensearch','kafka','redis','prometheus','redis-unknown-version'])
    args=parser.parse_args()
    out=ROOT/'results'
    out.mkdir(exist_ok=True)
    samples=collect()
    (out/'observations.json').write_text(json.dumps(samples,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print('Real fault assertions passed for all four products',flush=True)
    if args.collect_only: return
    token=os.environ['TELEMETRY_LAB_MODEL_TOKEN']
    req=urllib.request.Request(args.model_url+'/v1/models',headers={'Authorization':'Bearer '+token})
    with HTTP.open(req,timeout=20) as response:
        model=json.load(response)['data'][0]['id']
    cases=[('opensearch','opensearch-health',samples['opensearch']),
           ('kafka','kafka-health',samples['kafka']),
           ('redis','redis-latency',samples['redis']),
           ('prometheus','prometheus-scrape',{'topology':'Two independent Prometheus servers scrape the same endpoint', 'instances':{k:samples[k] for k in ('29092','29093')}})]
    # Control: same Redis fault, no product-version evidence.
    hidden=json.loads(json.dumps(samples['redis']))
    for sample in hidden.values():
        sample['info']='\r\n'.join(line for line in sample['info'].splitlines() if not line.startswith(('redis_version:', 'redis_build_id:')))
    cases.append(('redis-unknown-version','redis-latency',hidden))
    failures=[]
    for name,skill,data in cases:
        if args.case and args.case!=name: continue
        supplied=json.dumps({'observed_at':CORE['iso'](int(time.time())), 'capture':'Actual isolated Docker processes, engineer export', 'data':data},ensure_ascii=False)
        assert len(supplied.encode())<=16000,(name,len(supplied.encode()))
        (out/(name+'-input.json')).write_text(supplied+'\n',encoding='utf-8')
        config={'model':{'url':args.model_url,'name':model,'token_env':'TELEMETRY_LAB_MODEL_TOKEN','reasoning_effort':'none'},
                'services':{'test':{}},'skill_paths':[str(ROOT.parents[1]/'skills/builtin'/skill)],
                'limits':{'requests':4,'http_timeout':120,'deadline':240,'output_tokens':4500}}
        path=out/(name+'-config.yml')
        path.write_text(json.dumps(config,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        agent=CORE['Agent'](CORE['configure'](path))
        original_request=agent.request_model
        responses=[]
        def record_response(context):
            result=original_request(context)
            responses.append(agent.clean(result))
            (out/(name+'-model-responses.json')).write_text(json.dumps(responses,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            return result
        agent.request_model=record_response
        now=int(time.time())
        run=agent.investigate(None,now-300,now+300,'manual',
            'Проверь состояние и причину наблюдаемых ошибок по приложенным данным. Учитывай версии и различия экземпляров. Укажи подтверждения, альтернативы и недостающие данные.',supplied,skill_name=skill)
        (out/(name+'-result.json')).write_text(json.dumps(run,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print(name,run['status'],'events',len(run['events']),'issues',run['issues'],flush=True)
        if run['status']!='complete' or not run['events']:
            failures.append(name)
    if failures:
        raise RuntimeError('Invalid agent cards: '+', '.join(failures))

if __name__=='__main__': main()
