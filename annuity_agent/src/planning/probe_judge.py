"""Small paired decision experiment using identical candidates, no exposure of labels to the LLM."""
from . import understanding as u
from .probe_cases import DIR
from .coordinator import ad
from .contracts import pack
from concurrent.futures import ThreadPoolExecutor
from statistics import median
import json,time
from unittest.mock import patch
from .metric_choice import RULE
def main():
    cases=json.loads((DIR/'questions.json').read_text('utf8'))['cases']
    docs=ad.configured(True).settings['ix']['corpus']['docs']
    def test(i):
        cid,label=i
        t=cases[cid-1]['turns'][0]
        opts={k:{f:docs[k][f] for f in ('name','text','formula','unit')} for k in ('assets_wan','share_pct')}
        events=[]
        try:
            o=u.call('judge',RULE+pack(dict(question=t['question'],candidates=opts)),events,5)
            ok=o=={'selected':label}
        except Exception as e:
            o=dict(error=type(e).__name__);ok=False
        return dict(case=cid,text=t['question'],expected=label,actual=o,ok=ok,event=events[0])
    sample=[(22,'share_pct')]*4+[(23,'assets_wan'),(24,'share_pct'),(47,'share_pct'),(32,'share_pct'),(33,'assets_wan'),(28,None),(31,None),(38,None)]
    rows={}
    for model in ('deepseek-v4-flash','deepseek-v4-pro'):
        with patch.object(u,'CFG',dict(u.CFG,model=model)),ThreadPoolExecutor(2) as pool:
            results=list(pool.map(test,sample))
        rows[model]=results
        print(model,sum(x['ok'] for x in results),median(x['event']['ms'] for x in results),[(x['case'],x['actual']) for x in results if not x['ok']],flush=True)
    (DIR/'judge.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),'utf8')
if __name__=='__main__':main()
