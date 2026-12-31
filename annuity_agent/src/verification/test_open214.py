import unittest,json,sys
from .baseline import OUT
from planning import adapter
import narrative214 as n
class Open(unittest.TestCase):
    def test_premise(self):
        self.assertEqual(n.trend([3,1,2]),'期间有波动')
        self.assertEqual(n.trend([3,2,1]),'逐季下降')
        self.assertIn('缺少',n.trend([3,None,1]))
    def test_invalid_evidence(self):
        with self.assertRaises(Exception):n.render(dict(choices=[]),['unknown'],'model_verified')
    def test_duplicate(self):
        with self.assertRaises(Exception):n.render(dict(choices=[dict(id='k')]),['k','k'],'model_verified')
    def test_bound(self):
        with self.assertRaises(Exception):n.evidence([],'v','x')
def check(folder):
    rows=json.loads((folder/'results.json').read_text('utf8'))
    for r in rows:
        c,t,p=r['case'],r['turn'],r['plan']
        expected={(1,1):'上轮只有全国',(3,0):'计划',(4,0):'省市',(4,1):'标准'}.get((c,t))
        if expected:
            assert expected in r['answer'] and not p['state_committed'] and not r['insight']
            if c==3:assert r['preview']
            continue
        assert r['status']=='ok' and r['insight']=='ready' and r['proof_count'] and r['claims']
        if c==0:
            assert all(g['start']=='2025Q1' and g['end']=='2026Q3' and g['ids']==['M06'] for g in r['groups'])
            text=r['answer']+str(r['claims'])
            if t<2:assert all(k in text for k in ('4.11%','21.92%','0.3308','不能'))
            elif t==2:assert '1.72%' in text and '1.91%' in text
            if t==1:assert not p['state_committed'] and not p['main_queries']
        if c==2:assert r['groups'][0]['ids']==['M06','M04']
        if c==3:assert len(p['reused'])==2 and len(r['groups'])==3 and p['state_committed']
        if c==5 and t:assert '22 家' in r['answer'] and p['period']=='2025Q4'
    assert len(rows)==39
    (folder/'README.md').write_text('# 开放式业务场景验收\n\n6 组 13 轮 × 3 遍，39/39。'+str(sum(x['insight']=='ready' for x in rows))+' 轮模型解读均核对证据编号、原文与非空来源。其余核对缺口与状态未提交。\n\n招商基金七季包含份额与行业增速拆解，复述主查询 0 次。缺计划预览补齐后复用 2 组。详见 results.json 与 traces.jsonl。\n\n复跑用 python -m verification.business 新目录 3 和 python -m verification.test_open214 新目录。','utf8')
if __name__=='__main__':check(OUT/sys.argv[1])
