"""Cross-check archived data, matched requests, gates and real gateway calls."""
from .bench213 import code_id
from .audit213 import C,OUT
from collections import Counter
import json,re
def read(n):
    return json.loads((OUT/(n+'.json')).read_text('utf8'))
def main():
    base=read('baseline')
    assert C.digest(C.DB)==base['db']
    assert all(C.digest(OUT.parent/(n+'.json'))==h for n,h in base['files'].items())
    assert C.digest(OUT/'blind.json')==(OUT/'blind.sha').read_text().strip()
    assert not any(x['errors'] for x in read('regression')) and len(read('regression'))==210
    assert (OUT/'unit.log').read_text('utf8').strip().endswith('OK')
    assert [r['strategy'] for r in read('drill')['steps']]==['legacy','compare','unified','legacy']
    assert len(read('web'))==8 and not any(x['errors'] for x in read('web'))
    assert sum(r.get('analysis','').startswith('AI 解读') for r in read('web'))==3
    for n in ('priority','accept','archive','paired'):
        a=read(n)
        assert a['code']==code_id() and a['db']==base['db']
        assert any(e.get('http')==200 and e.get('model')=='deepseek-v4-flash' for r in a['rows'] for e in r['trace']['events'])
        assert all('commit' in r['trace'] for r in a['rows'] if r['strategy']=='unified')
        if n=='paired':
            assert len(a['rows'])==720
            assert all(x==2 for x in Counter((r['rep'],r['id'],r['question']) for r in a['rows']).values())
            assert {r['id'] for r in a['rows'] if r['errors'] and r['strategy']=='unified'}=={r['id'] for r in read('isolation')}
    s=read('scores')
    a,b,c,d=[s[k]['all'] for k in ('核心五遍','主集','原独立','新题新版')]
    x=s['新题新版']
    gates={'核心场景':a['passed']==115,'主集逐轮和整组':b['passed']>=303 and b['groups_ok']>=23,
        '原独立回归':c['passed']==96,'新题总体':d['passed']/d['n']>=.95,
        '新题追问':x['follow']['passed']/x['follow']['n']>=.92,
        '新题首问':x['first']['passed']/x['first']['n']>=.98,
        '新题整段':d['dialog_ok']/d['dialog_n']>=.85,
        '整段三遍全对':d['groups_ok']/d['groups']>=.8,'重复一致':d['agree']/d['per']>=.95,
        '问句三遍全对':d['all_pass']/d['per']>=.90,'无错误返回成功':not (a['bad_ok']+b['bad_ok']+c['bad_ok']+d['bad_ok']),
        '主集耗时':b['p50']<=2000 and b['p95']<=5000}
    result=dict(gates=gates,release=all(gates.values()),runtime=code_id())
    (OUT/'gates.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),'utf8')
    print(result)
if __name__=='__main__':main()
