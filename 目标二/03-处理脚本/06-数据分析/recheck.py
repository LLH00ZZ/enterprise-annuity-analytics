"""独立补测，不回填首轮得分。仅显式使用 --live 时调用内部模型。"""
from grade import *
from probe import call
import argparse,copy
def validation(model,tag,live=False):
    assert model in MODELS and re.fullmatch('[A-Za-z0-9_-]+',tag)
    base=OUT/tag
    path=base/'supplement'/model
    src=build()
    assert read(base/'tasks.json')==src
    tests={}
    for k in ('B1','C1'):
        c=copy.deepcopy(src[k])
        c['question']=c['question'].replace('本季企业数、职工数、积累基金的同比增幅（%）','以下七项：企业数同比增幅（%）、职工数同比增幅（%）、积累基金同比增幅（%）')
        tests[k]=c
    for k,c in confirmed().items():
        d=copy.deepcopy(c)
        if k in ('D1','D2'):
            labels=list(c['data'])
            rotated=labels[1:]+labels[:1]
            d['data']={new:c['data'][old] for new,old in zip(labels,rotated)}
            d['expected'][-1]=labels[rotated.index(c['expected'][-1])]
        else:
            for v in d['data'].values():
                if isinstance(v,dict):next(iter(v.values())).reverse()
        tests[k]=d
    dump(path/'inputs.json',tests)
    results={}
    for k,c in tests.items():
        p=path/(k+'.json')
        if not p.exists():
            if not live:raise RuntimeError('无联网补测记录')
            dump(p,call(model,k,prompt(c)))
        r=read(p)
        assert sha(prompt(c))==r['prompt_sha']
        # 七项均要正确。此次题面已经逐项指明三种同比增幅。
        hit=[equal(v,w) for v,w in zip(r.get('values',[]),c['expected'])]
        results[k]=dict(hits=sum(hit),n=len(c['expected']),exact=sum(hit)==len(c['expected'])==len(r.get('values',[])),
                        note=r.get('note'),seconds=r['seconds'],issues=grade(c,r)['flags'],missed=grade(c,r)['missing_points'])
        print(k,sum(hit),'/',len(c['expected']),r.get('error',''),r['seconds'],flush=True)
    dump(path/'checks.json',results)
    return results
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--model',required=True,choices=MODELS);ap.add_argument('--tag',default='run1')
    ap.add_argument('--live',action='store_true')
    validation(**vars(ap.parse_args()))
