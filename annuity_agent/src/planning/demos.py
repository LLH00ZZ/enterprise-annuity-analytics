"""Public business cases and complete conversation walkthroughs used in the presentation."""
from .scenarios import *
from .coordinator import LOG
def make():
    season='2025Q3';pair=['M06','M02'];updated=['M06','M04']
    def scale(question,ids=pair,**kw):return item(question,ids,season,[A],**kw)
    def perf(question,ids=pair,**kw):return item(question,ids,season,[R],plan='SINGLE',cat='FI',kind='YTD',**kw)
    def combo(question,ids=pair):return item(question,ids,season,[A,R],plan='SINGLE',cat='FI',kind='YTD',calls=2,parallel=True)
    def clarify(q):return item(q,status='need_clarification',calls=0)
    cases=[]
    def add(category,*turns):cases.append(dict(id=f'Q{len(cases)+1:02d}',category=category,turns=turns))
    add('并行比较与追溯',combo('招商和华夏 2025 年的 Q3，管理规模和单一固收当年累计收益率分别差多少，综合看哪家领先？'),perf('第二项差值的依据呢？',calls=0))
    add('领先方向不同',combo('国寿养老和泰康资产 2025Q3 的规模和单一固收当年累计收益率谁更高？',['M19','M17']))
    add('六轮记忆',scale('招商和华夏 2025 年的 Q3 管理规模比较',calls=1),scale('后者换成易方达',updated,calls=1),scale('反过来比',updated[::-1],calls=0),clarify('换成百分比'),item('比较市场份额',updated[::-1],season,[S],calls=0,choice=True),item('这个差额的出处呢',updated[::-1],season,[S],calls=0))
    add('全国概况',item('最新一期全国基本情况',[],'2026Q3',['overview']))
    add('五年趋势',item('最近五年全国积累基金走势',[],'2026Q3',['accumulated_yi'],start='2021Q4',count=20))
    add('模型调用检索工具',item('招商基金2025Q3在全市场分了多大一块蛋糕',['M06'],season,[S],tool=True))
    add('口语比较',scale('2025年第三季度，招商和华夏企业年金盘子谁大？',tool=True),scale('把后一位替换成南方',['M06','M03']))
    add('跨期并列',item('招商2025Q3和华夏2025Q2管理规模比较',None,None,[A,A],pairs=[['M06','2025Q3'],['M02','2025Q2']],calls=2))
    add('先选机构再查业绩',item('先选2025Q3规模前两名，再查它们的单一固收当年收益率',['M17','M19'],season,[A,R],dependency=True,calls=2,plan='SINGLE',cat='FI',kind='YTD'))
    add('分步补充收益口径',*(clarify(q) for q in ['招商和华夏 Q3 比一下','2025','收益率','单一','固收']),perf('当年累计',calls=1))
    add('同比金额转增速',item('2025年末南方基金管理规模同比增长额',['M03'],'2025Q4',['yoy_wan']),item('把刚才的金额换成百分比',['M03'],'2025Q4',['yoy_pct']))
    add('零收益',item('富国基金2026Q1单一计划含权益类当年收益率',['M07'],'2026Q1',[R],plan='SINGLE',cat='EQ',kind='YTD'))
    add('无有效样本',item('2025Q1招商其他计划固收当年收益率',['M06'],'2025Q1',[R],plan='OTHER',cat='FI',kind='YTD',status='no_data'))
    add('不遗漏未知对象',clarify('招商与远帆2025Q3管理规模相差多少？'))
    add('名册与全称',item('有哪些投管人？',calls=0),scale('招商基金管理有限公司与华夏基金管理有限公司2025Q3管理规模比较'))
    add('简明表格',item('招商和华夏 2025Q3 的规模和单一固收当年收益率，仅列数据',pair,season,[A,R],plan='SINGLE',cat='FI',kind='YTD',calls=2,parallel=True,table_only=True))
    return cases
if __name__=='__main__':
    cases=make()
    (LOG.parent/'demo.json').write_text(pack(cases),'utf8')
    print(len(cases),sum(len(c['turns']) for c in cases))
