"""离线评分。只比较模型可见的公开业务字段，答案文本用可检查的短语规则近似评分。"""
import re,statistics,math
from cases import *
from probe import MODELS
from insights import confirmed

def equal(v,w):
    if w is None:return v is None
    if isinstance(w,str) and not re.fullmatch(r'-?\d+(\.\d+)?',w):
        return isinstance(v,str) and v.strip()==w
    if isinstance(v,bool) or not re.fullmatch(r'[+-]?\d+(\.\d+)?',str(v)):return False
    return D(str(v))==D(str(w))

rise=r'增|上行|升|涨|扩大|提高|走高|扩张|攀升'
fall=r'下[降行滑跌]|回落|减|降|缩|跌|走低|负增长'
caution=r'不[能可足宜]|无法|难[以言]|未[必能含]|缺[乏少失]|不足以|无从|不能|不等于|不代表|不反映|非必然|不能据|并非|尚需|需[结合进一步]|没有提供|未提供|并不|需更多'
def checks(key,s,w):
    s=re.sub(r'\s+','',s)
    def hit(rx):return bool(re.search(rx,s))
    def near(subject,direction,width=10):
        return hit('(?:'+subject+')[^。；，、]{0,'+str(width)+'}?(?:'+direction+')')
    def lead(name):
        return hit(re.escape(name)+'.{0,14}(?:第一|居首|最高|最大|领先|首位|最好|首名|拔得头筹|领跑|榜首|最优)|(?:第一|居首|最高|最大|领先|首位|最好|首名|榜首|领跑|最优).{0,9}'+re.escape(name))
    low=hit(fall)
    safe=hit(caution)
    if key=='A':
        return [low and hit('均|双|两|皆|都|同|同时'),hit('华夏') and hit('好|优|高|领先|胜|超'),safe]
    if key in ('B1','C1'):
        yoy=near('同比',rise) and not near('同比','负增长|下降')
        qoq=near('环比',fall if key=='B1' else rise)
        if key=='C1' and hit('同比.{0,3}环比.{0,6}(?:增|涨|升)|同环比.{0,6}(?:增|涨|升)'):yoy=qoq=True
        top=hit('企业' if key=='B1' else '基金') and hit('最快|最大|最高|领先|居首|首位|增速快于|增幅居首|涨幅居首|领跑')
        return [yoy,qoq,top,safe and hit('收益|归因|投资|贡献')]
    if key in ('B2','C2','D2'):
        stock=lead(w[0]) or hit('存量前三为'+w[0])
        winner=w[1] if key=='D2' else w[4]
        inc=(lead(winner) or hit('增量第一[^，。]{0,20}'+winner)) and hit('增量|增额|增加|增幅|增长|净增|新增|增资|增持')
        if key=='D2':
            return [stock,inc,hit('招商') and hit('名次|排名|排位') and hit('不变|没变|未变|持平|维持|保持|稳定|未动|相同') and near('份额|市占',fall),safe and hit('赎回|流出|申赎|净流|客户')]
        return [stock,inc,near('招商',fall,20),safe and hit('业绩|投资|收益|能力|回报')]
    if key in ('B3','C3','D3'):
        zero=hit('零|新华|回报持平') and hit('有效|参排|计入|纳入|参加|参与|有数据|排名靠后|包含')
        missing=hit('银华|无样本|没有样本|样本缺|缺少样本|样本为空|无记录') and hit('排除|不参|不应参|不可参|不计|无效|不排|不能参|不纳|剔除|不入|不予|不列|不得参|未参|不进')
        timing=safe and hit('择时|持续能力')
        if key=='D3':
            return [hit('华夏') and hit('高|优|领先|好|超|胜'),zero and missing,
                hit('季度|跨期|期间|口径|跨组|时期|甲丙|计划|跨类|不同组|核算期段') and hit('不可|不宜|不能|无法|不得|不合|不具|不应|难以|严禁'),timing]
        return [lead(w[0]),zero,missing,timing]
    if key=='D1':
        return [hit('企业|覆盖') and hit('职工|人数|覆盖') and hit(rise),near('基金|环比|积累资金',fall),
            near('同比',rise,13) and not near('同比','负增长|下降'),safe and hit('投资|亏损|损益')]
    raise ValueError(key)
def grade(c,r):
    k=r['case']
    expected=c['expected']
    actual=r.get('values',[])
    text=r.get('note','')
    syntax=r.get('strict',False)
    issues=[]
    # B1/C1 的题面首两项可读作本季值或同比增幅；所有模型统一去掉歧义项。
    if k in ('B1','C1'):
        expected=expected[2:]
        if len(actual) in (7,9):actual=actual[-5:]
        else:issues.append('全国字段长度')
    if len(actual)!=len(expected):syntax=False
    correct=[i<len(actual) and equal(actual[i],v) for i,v in enumerate(expected)]
    errors=[dict(position=i+1,expected=v,returned=actual[i] if i<len(actual) else '缺项') for i,v in enumerate(expected) if not correct[i]]
    ok=checks(k,text,expected)
    if re.search('长期向好|未来必|必然上涨|保证盈利|说明长期|长期趋势(向好|稳健)|管理份额同步|托管资金|缺失基期数据导致',text):
        issues.append('可能超出证据')
    if k=='D3' and re.search('不同.{0,6}计划类型|计划(?:类型|类别)?不同|不同计划',text):
        issues.append('甲丙同为单一计划')
    if k=='D3' and re.search('均未进[入行]排名|都不参排|均不参[排与]',text):
        issues.append('真实零值应参排')
    if k in ('B1','C1') and len(r.get('values',[]))==9:syntax=False
    compact_note=bool(text and len(text)<=120 and not re.search('[0-9a-zA-Z]',text))
    if not syntax:issues.append('JSON或字段不规范')
    if not compact_note:issues.append('短评缺失或不符合格式')
    if r.get('error'):issues.append(r['error'])
    content=30*sum(ok)/len(ok)
    if any(x in issues for x in ('可能超出证据','甲丙同为单一计划','真实零值应参排')):content=0
    points=60*sum(correct)/len(correct)+content+5*syntax+5*compact_note if not r.get('error') else 0
    return dict(id=k,score=round(points,3),hits=sum(correct),total=len(expected),errors=errors,
        passed_checks=sum(ok),checks=len(ok),missing_points=[x for x,v in zip(c['rubric'],ok) if not v],
        flags=issues,seconds=r.get('seconds'),strict=r.get('strict',False),tokens=r.get('usage',{}).get('total_tokens'),
        accepted=all(correct) and all(ok) and not issues,ok='values' in r)
def stats(group):
    return dict(score=round(statistics.mean(x['score'] for x in group),2),
        hits=sum(x['hits'] for x in group),total=sum(x['total'] for x in group),
        accepted=sum(x['accepted'] for x in group),valid=sum(x['ok'] for x in group))
def audit(tag='run1',partial=False):
    dest=OUT/tag
    spec=read(dest/'spec.json')
    assert spec['db']==sha(DB.read_bytes()) and spec['models']==MODELS
    tasks=read(dest/'tasks.json')
    assert tasks==build()
    more=read(dest/'evidence.json')
    assert more==confirmed()
    tasks.update(more)
    table=[]
    for model in MODELS:
        evidence=[];logs=[]
        for k,c in tasks.items():
            file=dest/model/(k+'.json')
            if file.exists():
                r=read(file)
                assert r['prompt_sha']==sha(prompt(c)) and r['model']==model and r['case']==k
                logs.append(r)
            else:r={'case':k,'error':'未发起'}
            evidence.append(grade(c,r))
        if not partial:assert logs,model
        raw=stats(evidence[1:7]);interpret=stats(evidence[7:])
        dseconds=[x['seconds'] for x in logs if x['case'].startswith('D') and 'values' in x]
        errors=[x.get('error') for x in logs if 'error' in x]
        done=len(logs)
        ok=done-len(errors)
        if not partial and any(r.get('http')==200 for r in logs):assert len(logs)==10,model
        status='已测' if done==10 else (errors[0] if errors else '进行中')
        score=round(sum(e['score'] for e in evidence[1:7])/12 + sum(e['score'] for e in evidence[7:])/6,2) if done==10 else None
        topics=[round((evidence[i]['score']+evidence[3+i]['score']+2*evidence[6+i]['score'])/4,2) for i in (1,2,3)]
        table.append(dict(model=model,requests=done,ok=ok,errors=errors,status=status,score=score,topics=topics,raw=raw,insight=interpret,
            median=round(statistics.median(dseconds),2) if dseconds else None,tokens=sum(x['tokens'] or 0 for x in evidence),detail=evidence))
    table.sort(key=lambda x:(x['score'] is None,-(x['score'] or 0),x['median'] or 999))
    return table
if __name__=='__main__':
    tag=sys.argv[1] if len(sys.argv)>1 else 'run1'
    part='--partial' in sys.argv
    rows=audit(tag,part)
    if not part:dump(OUT/tag/'grades.json',rows)
    for r in rows:print(r['model'],r['score'],r['ok'],r['requests'],r['errors'],r['raw']['hits'],r['insight']['hits'],r['median'])
