"""Constrained business judgments. Never send proof paths or the expected relations."""
import json
import requests
from check import build_request
from local_config import load_config

VERSION = 'insight.v1'
LIMITS = {'overview':'仅说明行业统计变化，不据此判断投资盈亏或个人待遇。',
          'scale':'规模变化不能单独解释为客户净流入或净赎回。',
          'performance':'单个报告期不能证明长期投资或择时能力。'}

def prompt(book):
    facts = {eid:{k:v for k,v in c.items() if k!='correct'} for eid,c in book.checks.items()}
    task = dict(scope=book.scope, topic=book.p['topic'], goal=book.p['metric'], facts=facts,
                limits=LIMITS)
    return ('你是企业年金数据分析师。判断最能说明业务变化的事实，对比各指标，优先展示主要问题和有信息量的分化、趋势、同业位置，避免重复。'
            '每条根据data推断正确结论，relation逐字复制本条options中唯一正确的短语，名次数字越小越好。'
            '从facts选不同的1到3项，有两项以上至少选两项。含同组收益差时必须选该项。limit填本主题对应的limits键名。'
            '只输出严格JSON，格式为 {"claims":[{"id":"E1","relation":"对应的正确短语"}],"limit":"主题键"}。不要解释。'
            +json.dumps(task,ensure_ascii=False,separators=(',',':')))

def decode(text):
    def unique(pairs):
        if len(dict(pairs))!=len(pairs):
            raise ValueError('duplicates')
        return dict(pairs)
    if not isinstance(text,str) or len(text)>3000:
        raise ValueError('size')
    return json.loads(text,object_pairs_hook=unique)

def validate(book,obj):
    if not isinstance(obj,dict) or set(obj)!={'claims','limit'} or obj['limit']!=book.p['topic']:
        raise ValueError('shape')
    claims = obj['claims']
    if not isinstance(claims,list) or not min(2,len(book.checks))<=len(claims)<=3:
        raise ValueError('length')
    ids = []
    for row in claims:
        if not isinstance(row,dict) or set(row)!={'id','relation'}:
            raise ValueError('keys')
        eid = row['id']
        if not isinstance(eid,str) or eid in ids or eid not in book.checks or row['relation']!=book.checks[eid]['correct']:
            raise ValueError('relation')
        ids.append(eid)
    if any(x['title']=='同组收益差' and eid not in ids for eid,x in book.checks.items()):
        raise ValueError('focus')
    return ids

def infer(book,config,stats):
    cfg = dict(load_config(),ANNUITY_MODEL=config['model'])
    request = build_request(cfg,prompt(book))
    stats['calls']=1
    with requests.Session() as client:
        client.trust_env=False
        res=client.send(request,timeout=(3,config['deadline']),allow_redirects=False,verify=True)
        stats['http']=res.status_code
        if res.status_code!=200:
            raise ConnectionError()
        body=res.json()
        stats['tokens']=int((body.get('usage') or {}).get('total_tokens',0))
        return decode(body['choices'][0]['message']['content'])
