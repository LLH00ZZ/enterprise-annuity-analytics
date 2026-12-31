"""The existing planner always runs as a control, even when a screen winner is different."""
from .role_probe import OUT,process,pack
from .probe_cases import PROMPTS,cases
import sys
def run(dest):
    group='plan'
    model='deepseek-v4-flash'
    jobs=[dict(id=f'{group}/{model}/{idx}/{rep}',model=model,idx=idx,rep=rep,role=group,timeout=9,prompt=PROMPTS[group]+'\n用户材料 '+pack(q))
        for rep in range(3) for idx,(q,_) in enumerate(cases()[group][:16])]
    process(dest/'control.jsonl',jobs,2)
if __name__=='__main__':run(OUT/'probes'/sys.argv[1])
