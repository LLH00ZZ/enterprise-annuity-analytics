"""Final untouched audit, never used for tuning."""
from .field_cases import DIR,C,expected,json,hashlib,re
raw_cases=[
('跨年与对照',"""
帮我做个横向比较，2026Q1建信养老金和新华养老的市场份额各是多少？|2026Q1|20 22|S
时间先退一个季度，机构都留着|2025Q4|20 22|S
把新华养老替成太平养老，顺序不变|2025Q4|20 14|S
只要第一家的管理规模就可以了|2025Q4|20|A"""),
('多项任务',"""
2025年第二季度末，平安养老和泰康资产管理规模与市场份额都给一下|2025Q2|13 17|AS
这两家现在只看规模，份额不用再列|2025Q2|13 17|A
把前面的平安养老换成国寿养老|2025Q2|19 17|A
上年同期，这两家各管了多少？|2024Q2|19 17|A"""),
('收益延续',"""
给我找一下嘉实基金2025Q3单一计划含权类当年累计收益率|2025Q3|05|H
换成固收类，单一计划，还是当年累计收益率|2025Q3|05|R
南方基金和它比谁更高？|2025Q3|03 05|R
改成2026Q1看这两家，口径照旧|2026Q1|03 05|R"""),
('跨主题',"""
2024Q4全国参加企业年金的职工人数能查到吗|2024Q4||W
那会儿全国有多少家企业建立了企业年金？|2024Q4||E
先插一个，华夏基金2026Q1的市场份额是多少？|2026Q1|02|S
把第一轮的职工人数更新到2025Q4看看|2025Q4||W"""),
('日常表达',"""
我在写半年报，想看2026年6月末博时基金管理规模|2026Q2|08|A
这个时点它一共有几个投资组合？|2026Q2|08|P
同一期中金公司和博时基金的组合数差多少|2026Q2|10 08|P
只保留中金公司，换到最新披露季度看组合数|2026Q3|10|P"""),
('纠错与恢复',"""
2025年三季度工银瑞信和易方达的管理规模给我一下|2025Q3|16 04|A
它比银华高吗？|-||
是工银瑞信比银华，2025Q3的管理规模|2025Q3|16 09|A
银华不要了，给我工银瑞信自己的市场份额|2025Q3|16|S"""),
('调整名单',"""
2024Q4人保养老、长江养老、国寿养老三家市场份额分别多少|2024Q4|21 18 19|S
去掉长江养老，两边的保留|2024Q4|21 19|S
把国寿养老放在前面，人保养老放在后面|2024Q4|19 21|S
再往后推一季，份额照样比|2025Q1|19 21|S"""),
('边界与替换',"""
问下2026Q3中信证券跟华泰资产的管理规模，谁大？|2026Q3|11 12|A
下一个季度的有了吗？|-||
就2026Q3，把华泰资产换成国泰基金，重新对照管理规模|2026Q3|11 15|A
改查两家的单一计划固定收益类当年累计收益率|2026Q3|11 15|R""")]
def freeze():
    norm=lambda x:re.sub(r'[\W_]','',x.upper())
    seen=set()
    def walk(x):
        if type(x)==dict:
            if type(x.get('question'))==str:seen.add(norm(x['question']))
            for v in x.values():walk(v)
        elif type(x)==list:
            for v in x:walk(v)
    for p in [DIR/'questions.json',DIR.parent/'intent/questions.json',DIR.parent/'suite.json',DIR.parent/'live-all.json']:walk(json.loads(p.read_text('utf8')))
    cases=[]
    with C.closing(C.ro()) as db:
        for j,(cat,raw) in enumerate(raw_cases):
            turns=[]
            for s in raw.strip().splitlines():
                text,q,ids,keys=s.split('|')
                assert norm(text) not in seen
                seen.add(norm(text))
                turns.append(dict(question=text,expect=[expected(db,q,ids,k) for k in keys]))
            cases.append(dict(id=f'U{j+1:02}',cat=cat,split='unseen',turns=turns))
    raw=json.dumps(dict(cases=cases,db=C.digest(C.DB),count=32,repeats=3),ensure_ascii=False,indent=2).encode()
    with (DIR/'unseen_questions.json').open('xb') as f:f.write(raw)
    print(hashlib.sha256(raw).hexdigest())
if __name__=='__main__':freeze()
