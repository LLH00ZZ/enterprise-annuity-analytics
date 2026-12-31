"""Repeat the model-driven retrieval case in fresh sessions without editing frozen expectations."""
import json
from .evaluate_agent import OUT,evaluate

if __name__=='__main__':
    cases=json.loads((OUT/'demo.json').read_text('utf8'))
    q=next(c for c in cases if c['id']=='Q06')
    items=[dict(q,id='Q06-run-'+str(i+1)) for i in range(5)]
    raise SystemExit(not evaluate(items,'live-repeat',True,1))
