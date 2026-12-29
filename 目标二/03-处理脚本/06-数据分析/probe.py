"""不带 --live 不联网。仅向既有内部服务发送已发布的数值、机构名与业务问题。"""
from cases import HERE,OUT,DB,sha,compact,build,prompt,read,dump
import re,requests,time,json,sys,argparse
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
from local_config import load_config
from check import build_request

MODELS=['EFundGPT-air','deepseek-v4-flash','qwen3.6-plus','Doubao-Seed-2.0-lite',
'glm-5.1','qwen3.5-plus','deepseek-v4-pro','Doubao-Seed-2.0-pro',
'Doubao-Seed-2.0-Code','Doubao-Seed-2.0-mini','kimi-k2.5','kimi-k2.6',
'mimo-v2-pro','mimo-v2.5-pro','mimo-v2.5','mimo-v2-omni','qwen3-vl-plus']
def now():return datetime.now().astimezone().isoformat(timespec='seconds')
def decode(text):
    def unique(pairs):
        result=dict(pairs)
        if len(pairs)!=len(result):raise ValueError('keys')
        return result
    def reject(x):raise ValueError('constant')
    tx=text.strip()
    wrapped=re.fullmatch(r'```(?:json)?\s*(.*?)\s*```',tx,re.S|re.I)
    obj=json.loads(wrapped[1] if wrapped else tx,object_pairs_hook=unique,parse_constant=reject)
    if not isinstance(obj,dict):raise ValueError('type')
    vals=obj.get('values',[]);note=obj.get('note','')
    if not isinstance(vals,list) or not isinstance(note,str) or len(note)>400 or len(vals)>15:raise ValueError('shape')
    if any(v is not None and (type(v) not in (float,int,str) or len(str(v))>60) for v in vals):raise ValueError('nested')
    if re.search(r'(?i)https?:|bearer|authorization|api[_ -]?key|@|[a-z]:\\|[A-Za-z0-9_\-]{30}',compact([vals,note])):raise ValueError('safety')
    return dict(values=vals,note=note,strict=not wrapped and set(obj)=={'values','note'})
def call(model,key,query,timeout=60):
    row=dict(model=model,case=key,at=now(),prompt_sha=sha(query),timeout=timeout)
    t=time.perf_counter()
    try:
        cfg=dict(load_config(),ANNUITY_MODEL=model)
        with requests.Session() as client:
            client.trust_env=False
            r=client.send(build_request(cfg,query),timeout=(8,timeout),allow_redirects=False,verify=True)
        row['http']=r.status_code
        if r.status_code!=200:
            row['error']='HTTP'+str(r.status_code)
            return row
        data=r.json()
        row['usage']={k:v for k,v in (data.get('usage') or {}).items() if k in ('prompt_tokens','completion_tokens','total_tokens') and type(v)==int}
        actual=data.get('model','')
        if actual in MODELS:row['reported_model']=actual
        val=data['choices'][0]['message']['content']
        if not isinstance(val,str) or len(val)>8000:raise ValueError()
        row['answer_sha']=sha(val)
        row.update(decode(val))
    except requests.Timeout:row['error']='timeout'
    except requests.RequestException:row['error']='network'
    except (ValueError,KeyError,TypeError,IndexError,AttributeError):row['error']='invalid_response'
    except Exception as e:row['error']=type(e).__name__
    finally:row['seconds']=round(time.perf_counter()-t,3)
    return row
def run(tag,phase,live,workers):
    if not re.fullmatch(r'[a-zA-Z0-9_-]{1,30}',tag):raise ValueError('tag')
    tasks=build()
    dest=OUT/tag;dest.mkdir(exist_ok=True)
    queries={k:prompt(c) for k,c in tasks.items()}
    spec=dict(models=MODELS,db=sha(DB.read_bytes()),prompts={k:sha(x) for k,x in queries.items()},
        score='每个场景等权，客观值60%、洞察30%、严格JSON与简洁性10%。超时、接口失败计0。优先跨期稳定、口径可靠可复核的模型，接近时看延迟。')
    if (dest/'spec.json').exists():assert spec==read(dest/'spec.json'),'请换批次名'
    else:
        dump(dest/'spec.json',spec);dump(dest/'tasks.json',tasks)
    if not live:
        print('offline:',len(MODELS),'models',list(queries),spec['db']);return
    assert 1<=workers<=3
    def test(model):
        folder=dest/model
        for key in [k for k in queries if k[0] in phase]:
            path=folder/(key+'.json')
            if path.exists():continue
            if key!='A':
                prev=[read(p) for p in sorted(folder.glob('*.json')) if len(p.stem)<=2]
                if not prev:raise ValueError('先执行 A')
                if any(x.get('http') in (401,403,404) for x in prev):break
                if len(prev)>=2 and all(r.get('error') in ('timeout','network','HTTP400','HTTP429','HTTP500','HTTP502','HTTP503','HTTP504') for r in prev):break
            item=call(model,key,queries[key])
            dump(path,item)
            print(model,key,item.get('error','JSON'),item['seconds'],flush=True)
            if item.get('http') in (401,403,404):break
            if item.get('http')==429:time.sleep(5)
    with ThreadPoolExecutor(workers) as pool:list(pool.map(test,MODELS))
    assert spec['db']==sha(DB.read_bytes())
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--tag',default='run1')
    ap.add_argument('--phase',choices=['A','B','C','AB','ABC'],default='ABC')
    ap.add_argument('--live',action='store_true')
    ap.add_argument('--workers',type=int,default=3)
    args=ap.parse_args()
    run(args.tag,args.phase,args.live,args.workers)
