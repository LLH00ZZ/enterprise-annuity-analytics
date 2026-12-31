"""Re-run the frozen full live set, retaining the earlier release evidence separately."""
import json,hashlib
from .evaluate_agent import OUT,evaluate
def main():
    cases=[]
    for name,sha in [('dev','21809e45e50ba1b274cff0971c63c7b383beddaedd8b1d66b6cca8bf757fb2ad'),('reserved','b62b1f247d5b8e73010a5c6c2ccb7b216717dda1d071359c6b378df03145a205')]:
        raw=(OUT/(name+'.json')).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==sha
        cases+=json.loads(raw)
    assert len(cases)==120
    return evaluate(cases,'live-final',True,2)
if __name__=='__main__':raise SystemExit(not main())
