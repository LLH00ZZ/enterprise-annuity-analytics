"""Re-run all conversations that exercised a manual retry. Do not replace previous measurements."""
from .evaluate_agent import evaluate,OUT
import json
def main():
    cases=[]
    for name in ['live-all','live-demo']:
        data=json.loads((OUT/(name+'.json')).read_text('utf8'))
        for c in data['scenarios']:
            if any(t.get('stats',{}).get('attempt')==2 or t['errors'] for t in c['turns']):
                cases.append(dict(id=c['id'],category=c['category'],turns=[t['expected'] for t in c['turns']]))
    return evaluate(cases,'live-recheck',True,2)
if __name__=='__main__':raise SystemExit(not main())
