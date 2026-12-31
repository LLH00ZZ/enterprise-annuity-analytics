"""Check actual Windows launcher and compare rollback paths on the same local questions."""
from pathlib import Path
import sys,os,time,subprocess,requests,socket,json,re,threading,tempfile,queue
from planning import adapter as ad
from planning.webapp import Shadow,application
from planning.test_planning import MULTI
from planning.coordinator import LOG
from planning.contracts import pack
ROOT=Path(__file__).resolve().parent
def smoke():
    # Start an owned child directly so unrelated servers are never terminated.
    cmd=[sys.executable,'-B','-X','utf8',str(ROOT/'retrieval/desktop.py'),'--offline','--no-browser']
    proc=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',cwd=ROOT)
    q=queue.Queue()
    def consume():
        for line in proc.stdout:q.put(line)
    threading.Thread(target=consume,daemon=True).start()
    data={}
    try:
        lines=[]
        for _ in range(20):
            t=q.get(timeout=10);lines.append(t)
            if t.startswith('http://127.0.0.1:'):break
        base=t.split(' ')[0]
        assert base.startswith('http://127.0.0.1:823')
        with requests.Session() as session:
            session.trust_env=False
            health=session.get(base+'api/desktop/ready',timeout=5).text
            assert 'annuity-agent/enabled/' in health
            assert '投管人' in session.get(base,timeout=5).text
            r=session.post(base+'api/ask',json=dict(question=MULTI),timeout=5).json()
            assert r['coverage']['valid']==4 and 'analysis' not in r
            data.update(ready=health,port=base,answer=r['answer'])
            if proc.poll() is None:
                p=subprocess.run([os.environ['COMSPEC'],'/d','/c','start.cmd --offline --no-browser'],cwd=ROOT,timeout=18,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8')
                assert p.returncode==0 and base in p.stdout,p.stdout
                data['launcher']=True
    finally:
        if proc.poll() is None:proc.terminate()
        proc.wait(timeout=5)
    first=ad.configured(False);second=Shadow(ad.configured(False));app,_=application(ad.configured(False))
    answers=[]
    for t in ['2025Q3招商管理规模','换成华夏','2025Q3全国基本情况','2025Q3招商与华夏单一固收当年收益率']:
        a,b=first.ask(t),second.ask(t)
        assert all(a[k]==b[k] for k in a if k!='request_id')
        answers.append(t)
    data['shadow_equals_off']=answers
    client=app.test_client()
    for split in ['90','dev','sealed']:
        from evaluate import dataset
        for c in dataset(split):
            x=client.post('/api/ask',json={'session_id':'perf'+split+c['session'],'question':c['question']})
            assert x.status_code==200
    (LOG.parent/'modes.json').write_text(pack(data),'utf8')
    print(data['ready'],len(answers),'shadow pairs, 210 HTTP responses')
if __name__=='__main__':smoke()
