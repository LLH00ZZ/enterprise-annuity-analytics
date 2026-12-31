"""A new fixed task: only choose a compatible presentation. No new lookup or value binding."""
from .role_probe import *
from planning.role_choices import prompt,TYPES
from .probe_cases import cases
def items():
    with sqlite3.connect(DB.as_uri()+'?mode=ro',uri=True) as db:
        rows=[list(r) for r in db.execute("""SELECT short_name,report_q,assets_wan,portfolio_count FROM manager_scale JOIN manager USING(manager_id)
          WHERE report_q between '2025Q3' and '2026Q2' ORDER BY manager_id,report_q""")]
        ret=[list(r) for r in db.execute("""SELECT short_name,report_q,return_pct,return_pct_status FROM performance JOIN manager USING(manager_id)
          WHERE plan_type='SINGLE' AND portfolio_type='EQ' AND return_kind='YTD' AND report_q between '2025Q3' and '2026Q2' ORDER BY manager_id,report_q""")]
    chart=[]
    def c(question,cols,values,options,correct,default):
        chart.append((question,{i:TYPES[i] for i in options.split()},dict(列=cols,行=values),correct,default))
    for j,group in enumerate((
        ['放在时间轴上看规模演变','拆成两种量纲展示走势','给我能复制的精确数字','看两个变量有没有关联','谁的组合数量排前头','各机构各季的强弱用颜色表示','只给每季收益数字不要图形','只用大号数字显示规模'],
        ['这几个季度份额先不看，看资产趋势','一张图看规模另一张看个数','两个季度原数列个表就行','规模和组合多寡有没有联系','看当季各家规模高低','不同管理人的跨季度色块矩阵','直接列出这家历次回报的原始值','单个规模数做成指标卡'],
        ['跨年走势连起来看，按年分段','两项各画一张趋势小图','想把每个数抄到年报里，只列明细','组合多的一定管得多吗？横纵轴放这俩','横着排一下谁家规模更大','时间在横轴，机构在纵轴，颜色深浅看规模','回报率不要折线，给张表','屏幕上突出显示期末有多少资产'])):
        sub=rows[4*j:4*j+4]
        c(group[0],'公司 季度 收益率及状态' if j==2 else '公司 季度 规模',ret[8:12] if j==2 else [r[:3] for r in sub],'table bar line','line','line')
        c(group[1],'公司 季度 规模万元 组合个数',sub,'table small','small','small')
        c(group[2],'公司 季度 规模万元 组合个数',sub[-2:],'small table','table','small')
        c(group[3],'公司 季度 规模万元 组合个数',rows[j::4],'table scatter small','scatter','small')
        c(group[4],'机构 季度 '+('规模万元' if j else '组合数'),[r[:2]+[r[2 if j else 3]] for r in rows[j::4]],'bar table','bar','bar')
        c(group[5],'公司 季度 规模万元',[r[:3] for r in rows[:32+j*4]],'heat table','heat','heat')
        c(group[6],'公司 季度 含权年内收益率 状态',ret[4*j:4*j+4],'line table','table','line')
        c(group[7],'公司 季度 规模万元',[sub[-1][:3]],'table card','card','card')
    deck=[]
    for idx,(q,t) in enumerate(cases()['deck']):
        data=[x for x in q['历史'] if x['status'] in ('有效','无AI解读但数据已核验')]
        new={str(10+idx*10+i):r['topic'] for i,r in enumerate(data)} or {'none':'无可用材料'}
        a=list(new);goals=[
            ('让评委一开头看到单一固收回报表现',2),('优先看到22家全景表',2),('先看三家对比',0),
            ('按查询发生顺序',0),('把当前最新回报点放在长表之前',2),('导出本段对话',0),
            ('先聊管理规模',1),('开篇请讲全国运作资产',7),('以组合数量收尾之前，首先分析三家规模',2),
            ('我主要想看各家机构规模及组合的表格，放在第一页',1),('先看跨季收益',1),('把组合数怎么变的放开头',1)]
        goal,pos=goals[idx]
        deck.append((goal,new,dict(来源='季度披露',有效材料=[r['data'] for r in data]),a[pos],a[0]))
    return dict(chart=chart,deck=deck)
def run(dst,stage):
    sample=items()
    roles=json.loads((dst/'lock.json').read_text('utf8'))['finalists']
    q=[]
    for role,ls in sample.items():
        for i,(g,c,s,t,b) in enumerate(ls):
            dev=i<len(ls)*2//3
            if (stage=='dev')!=dev:continue
            for m in roles[role]:
                for n in range(3):
                    q.append(dict(id=f'{role}/{i}/{m}/{n}',role=role,model=m,idx=i,rep=n,timeout=9,prompt=prompt(role,g,c,s)))
    random.Random(816).shuffle(q)
    path=dst/'choice_inputs.json'
    doc=dict(items=sample,candidates=roles)
    if stage=='dev' and not path.exists():save(path,doc)
    assert json.loads(path.read_text('utf8'))==json.loads(pack(doc))
    path=dst/'choice_order.json'
    if stage!='dev':assert path.exists()
    results=process(dst/('choice_'+stage+'.jsonl'),q,6)
    assert len(q)==len(results)
    stats={}
    for role,ls in sample.items():
        group=[]
        for model in roles[role]+['template']:
            rr=[r for r in results if r['role']==role and r['model']==(roles[role][0] if model=='template' else model)]
            valid=ok=0
            tt=[];stable=Counter()
            for row in rr:
                i=row['idx']
                g,c,s,t,default=ls[i]
                obj=row.get('result',{}) if model!='template' else dict(choice=default)
                good=set(obj)=={'choice'} and type(obj['choice'])==str and obj['choice'] in c
                hit=good and obj['choice']==t
                valid+=good;ok+=hit;stable[i]+=hit
                tt.append(row['ms'] if model!='template' else 0)
            p95=sorted(tt)[math.ceil(.95*len(tt))-1]
            n=len(rr);stable=sum(v==3 for v in stable.values())
            group.append(dict(name=model,valid=valid,exact=ok,trials=n,stable=stable,p50=int(statistics.median(tt)),p95=p95,
                tokens=sum((r.get('tokens') or 0) for r in rr) if model!='template' else 0,
                score=round((85*ok+10*stable*3)/n+5*max(0,1-p95/9000),2)))
        stats[role]=sorted(group,key=lambda r:(-r['score'],r['p95']))
    print(pack(stats))
    save(dst/('choice_'+stage+'_scores.json'),stats)
    if stage=='dev':save(path,{k:[x['name'] for x in v if x['name']!='template'] for k,v in stats.items()})
if __name__=='__main__':run(OUT/'probes'/sys.argv[1],sys.argv[2])
