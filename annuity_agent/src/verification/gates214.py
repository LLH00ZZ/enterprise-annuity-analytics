"""Pre-publish gates, independent of model outputs. Input directories are explicit."""
from .scores214 import report,stat,table,lines,pct
from .baseline import OUT,save,DB,digest
from .replay import code
from collections import Counter
import sys,json
from pathlib import Path

def validate(old,direct,blind,units,ui):
    datasets=[report(OUT/x) for x in (old,direct,blind)]
    def ok(x):return x['grade']=='通过'
    scores={}
    for name,rs in zip([old,direct,blind],datasets):
        first=[x for x in rs if x['turn']==1];follow=[x for x in rs if x['turn']>1]
        passcount=sum(map(ok,rs));head=sum(map(ok,first));later=sum(map(ok,follow))
        cases={(x['case'],x['rep']) for x in rs};items={(x['case'],x['turn']) for x in rs}
        whole=len(cases)-len({(x['case'],x['rep']) for x in rs if not ok(x)})
        stable=len(items)-len({(x['case'],x['turn']) for x in rs if not ok(x)})
        expected=OUT/name/('fixed.json' if name==blind else 'manifest.json')
        frozen=json.loads(expected.read_text('utf8'))
        assert frozen['db']==digest(DB)
        scores[name]=dict(total=len(rs),passed=passcount,first=head,follow=later,whole=whole,stable=stable,source=frozen.get('source',frozen.get('code')))
        if name==old:assert len(rs)==243 and passcount>=219 and head>=65 and later>=146 and whole>=54
        if name==direct:assert passcount==len(rs)==36
        if name==blind:
            assert len(rs)>=360 and len(cases)>=90 and all(4<=len(c['turns'])<=8 for c in frozen['cases'])
            assert passcount>=.85*len(rs) and later>=.8*len(follow) and whole>=.7*len(cases) and stable>=.75*len(items)
            assert all(x.get('why') not in ('机构或顺序','季度','收益口径','数值或分母','差值符号','图表数值','未断线','来源','错误提交','无依据结论','行数','解读缺证据','解读未核验','缺失当零') for x in rs)
            assert sum(x.get('export')=='ready' for x in rs)==3*sum(bool(x.get('deck')) for c in frozen['cases'] for x in c['turns'])
        ms=sorted(x.get('query_ms',x['ms']) for x in rs);assert ms[int(.95*len(ms))]<20000
    assert len({v['source'] for v in scores.values()})==1
    check=OUT/units
    for f in ('planning.log','verification.log'):assert '\nOK' in (check/f).read_text('utf8')
    assert (OUT/ui/'browser.pptx').stat().st_size>40000 and not json.loads((OUT/ui/'http.json').read_text('utf8'))['errors']
    print(scores)
    save(check/'gates.json',scores)
if __name__=='__main__':validate(*sys.argv[1:])
