"""Freeze comparison questions and independently derived values before changing any runtime logic."""
from .evaluate_agent import C, OUT, D, rounded
import json,hashlib
DIR=OUT/'intent'
Q='2025Q3'
def gold(db,k,ids,q):
    if k=='R':
        pool=db.execute("select * from performance where report_q=? and plan_type='SINGLE' and portfolio_type='FI' and return_kind='YTD'",(q,)).fetchall()
        field='return_pct'
    elif ids:
        pool=db.execute('select * from manager_scale where report_q=?',(q,)).fetchall()
        field=dict(A='assets_wan',S='share_pct',P='portfolio_count')[k]
    else:
        pool=db.execute('select * from national_snapshot where report_q=?',(q,)).fetchall()
        field=dict(E='enterprise_count',W='employee_wan',N='accumulated_yi')[k]
    rows={r['manager_id']:r for r in pool}
    chosen=[rows[i] for i in ids or [None]]
    if k=='S':
        total=sum(D(r['assets_wan']) for r in pool)
        vals=[rounded(D(r['assets_wan'])*100/total,6) for r in chosen]
    else:vals=[D(r[field]) for r in chosen]
    assert all(r['report_q']==q for r in chosen)
    return dict(metric=field,ids=ids,quarter=q,values=list(map(str,vals)),records=[r['record_id'] for r in chosen],
                delta=str(vals[0]-vals[1]) if len(vals)==2 else None,unit='个百分点' if k in 'SR' else '万元' if k=='A' else '个')
def build(db):
    cases=[]
    split='dev'
    def t(text,keys='',ids='',q=Q):
        mids=['M'+i for i in ids.split()]
        return dict(question=text,expect=[gold(db,k,mids,q) for k in keys])
    def case(cat,*turns):
        cases.append(dict(id=f'C{len(cases)+1:02d}',cat=cat,split=split,turns=turns))
    a=t('招商基金2025Q3占全市场份额多少？','S','06')
    b=t('招商和华夏2025Q3管理规模比较','A','06 02')
    c=t('2025Q3南方基金单一固收当年累计收益率','R','03')
    d=t('2025Q3国寿养老和泰康资产的市场份额','S','19 17')
    case('指代',a,t('易方达和它相比呢？','S','04 06'),t('反过来呢？','S','06 04'))
    case('指代',a,t('拿刚才问的那一家跟工银瑞信对照一下','S','06 16'))
    case('指代',c,t('博时比上面这家高几个百分点？','R','08 03'))
    case('指代',a,t('中信证券跟刚查过的这位谁占得多？','S','11 06'))
    case('指代',d,t('易方达跟后者的差距呢？','S','04 17'))
    case('指代',b,t('只留后面那个','A','02'))
    case('角色变更',b,t('招商不动，另外一家改成易方达','A','06 04'))
    case('角色变更',b,t('前面那个先不管了，把剩下的和易方达放一起看看','A','02 04'))
    case('角色变更',d,t('泰康保留，国寿的位置给建信养老金','S','20 17'))
    case('角色变更',b,t('把华夏拿掉，补上嘉实','A','06 05'))
    case('角色变更',d,t('前两家都留着，再把太平养老也放进来','S','19 17 14'))
    case('角色变更',b,t('就看排在我问句最前面的那家','A','06'))
    case('顺序',b,t('让华夏排在前面再算一遍差额','A','02 06'))
    case('顺序',d,t('两边的位置互换一下','S','17 19'))
    case('顺序',b,t('以华夏减招商的顺序给我','A','02 06'))
    case('同时修改',b,t('第二家换成博时，季度退一季','A','06 08','2025Q2'))
    case('同时修改',d,t('把第一家换成平安养老，时间改到2025Q1','S','13 17','2025Q1'))
    case('同时修改',b,t('后者改成南方，这次比市场份额','S','06 03'))
    case('同时修改',b,t('还是这两家，往前推两个季度','A','06 02','2025Q1'))
    case('同时修改',c,t('同样的口径，改看去年的同一个季度','R','03','2024Q3'))
    case('同时修改',d,t('两家不变，改看2025Q2管理规模','A','19 17','2025Q2'))
    case('指标语言',t('2025Q3招商在整个行业里分到了多大一块蛋糕？','S','06'))
    case('指标语言',t('2025Q2博时基金手上负责打理的年金一共多少钱？','A','08','2025Q2'))
    case('指标语言',t('2025Q3全行业每一百元年金资产中有几元是易方达管的？','S','04'))
    case('指标语言',t('2025Q3有多少家单位参加了企业年金？','E'))
    case('指标语言',t('2025Q3全国一共多少职工加入了企业年金？','W'))
    case('指标语言',t('截至2025Q3，企业年金全国总共攒下了多少亿元？','N'))
    case('指标语言',t('2025Q3华夏基金名下有几个投资组合？','P','02'))
    case('多任务',t('国寿养老和泰康资产2025Q3管理规模和单一固收当年累计收益率谁高？','AR','19 17'))
    case('多任务',b,t('第二家改成嘉实，规模之外再列单一固收当年累计收益率','AR','06 05'))
    case('多任务',t('2025Q3招商与华夏的管理规模和市场份额都给我','AS','06 02'))
    case('否定',t('2025Q3招商和华夏，不要管理规模，只要市场份额','S','06 02'))
    case('否定',t('别列市场份额，我只关心2025Q3平安养老的管理规模','A','13'))
    case('拒绝与澄清',b,t('易方达和它比呢？'))
    case('拒绝与澄清',a,t('招商银行跟它比呢？'))
    case('拒绝与澄清',b,t('改成百分比'))
    case('拒绝与澄清',t('2025Q3华夏基金与远帆资管管理规模比较'))
    case('拒绝与澄清',t('它跟博时相比呢？'))
    case('拒绝与澄清',a,t('把刚才那个跟中金证券比一下'))
    case('拒绝与澄清',t('华夏基金2025Q3收益率是多少'))
    split='hold'
    f=t('2026Q1博时基金与银华基金的管理规模','A','08 09','2026Q1')
    g=t('2025Q4长江养老市场份额','S','18','2025Q4')
    case('指代',g,t('新华养老相较于刚才查询的那一家公司呢？','S','22 18','2025Q4'))
    case('角色变更',f,t('把银华的位置留给富国，博时照旧','A','08 07','2026Q1'))
    case('顺序',f,t('读数顺序倒过来，差额也重新算','A','09 08','2026Q1'))
    case('同时修改',f,t('首家换为嘉实，然后两家都看前一个季度的市场份额','S','05 09','2025Q4'))
    case('同时修改',g,t('保持这个指标，时点往前挪两季','S','18','2025Q2'))
    case('多任务',f,t('保留博时，用中金公司顶替银华，顺便把市场份额也列出来','AS','08 10','2026Q1'))
    case('指标语言',t('2025Q4整个行业的年金资产里，每一百块有多少块归平安养老管理？','S','13','2025Q4'))
    case('否定',t('2025Q4不用管管理规模，只查华泰资产的市场份额','S','12','2025Q4'))
    case('拒绝与澄清',f,t('跟它比，华泰资产怎么样？'))
    case('拒绝与澄清',g,t('改跟华夏银行对照一下'))
    case('拒绝与澄清',f,t('保持第二家，第一家改成远帆资管'))
    case('角色变更',f,t('把第一个从名单去掉，只看另一位','A','09','2026Q1'))
    return cases
if __name__=='__main__':
    DIR.mkdir(exist_ok=True)
    with C.closing(C.ro()) as db:cases=build(db)
    count=sum(len(c['turns']) for c in cases)
    assert count<=200
    data=dict(db=C.digest(C.DB),count=count,cases=cases)
    raw=json.dumps(data,ensure_ascii=False,indent=2).encode()
    with (DIR/'questions.json').open('xb') as fp:fp.write(raw)
    sha=hashlib.sha256(raw).hexdigest()
    print(count,len(cases),sha)
