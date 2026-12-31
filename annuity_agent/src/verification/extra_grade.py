from .baseline import OUT
import sys,json
from decimal import Decimal as D
def audit(dest):
    rows=json.loads((dest/'results.json').read_text('utf8'))
    for rep in sorted(set(x['rep'] for x in rows)):
        groups={k:[r for r in rows if r['case']==k and r['rep']==rep] for k in {r['case'] for r in rows}}
        a,b,c=groups['01']
        assert len(b['groups'][0]['rows'])==22 and '口径' in b['answer'] and c['status']=='unsupported'
        a,b,c=groups['02']
        assert D(b['groups'][0]['delta']['value'])==-D(c['groups'][0]['delta']['value'])==D('6.088025')
        assert '个百分点' in c['answer']
        a,b,c=groups['03']
        assert a['status']=='need_clarification' and not a['commit']['state_committed']
        assert len(b['groups'])==3 and all(len(g['rows'])==7 for g in b['groups'])
        assert [g['plan']['metric'] for g in c['groups']]==['portfolio_count','return_pct'] and not c['commit']['main_queries'] and c['materials']['items']==1
        a,b,c,d=groups['04']
        assert c['status']=='unsupported' and '重叠' in c['answer'] and all(w in d['answer'] for w in ('7.93%','2023-10-01','2026-09-30'))
        a,b=groups['05']
        assert '0.00%' in a['answer'] and '无有效样本' in a['answer'] and '未披露' in b['answer']
        assert not b['materials']['count']
        a,b,c=groups['06']
        ids=[x['manager_id'] for x in a['groups'][0]['rows']]
        assert len(ids)==3 and len(b['groups'])==2 and all(g['plan']['ids']==[ids[1]] for g in b['groups'])
        assert {g['plan']['end'] for g in b['groups']}=={'2026Q3','2025Q3'}
        assert len(c['groups'][0]['rows'])==12 and c['groups'][0]['plan']['ids']==ids
        a,b,c=groups['08']
        assert c['materials']['items']==1 and c['chart'][0]['kind']=='bar' and c['groups'][0]['plan']['ids']==['M19']
        a,b,c=groups['10']
        assert b['status']=='unsupported' and '省' in b['answer'] and c['groups'][0]['plan']['end']=='2026Q2'
        a,b=groups['11']
        assert a['chart'][0]['kind']=='scatter' and a['chart'][0]['valid']==22 and any(e.get('model')=='kimi-k2.5' and e.get('http')==200 for e in a['events'])
        a,b=groups['12']
        assert len(a['groups'][0]['rows'])==8 and '波动' in b['answer']
    (dest/'README.md').write_text('# 关键路径专项验证\n\n'+str(len(rows))+' 轮，全部断言通过。覆盖 U01–06、U08、U10，以及跨组散点和连续下跌的错误前提。U07 单独验收生成期间的新提问，U09 见断网浏览器实测。\n\n[逐轮结果](results.json) · [执行轨迹](traces.jsonl) · [U07 与 U09 专项记录见总报告](../README.md)','utf8')
    print('EXTRA OK',len(rows))
if __name__=='__main__':audit(OUT/sys.argv[1])
