"""重建查询层，独立生成并验证 42 个 few-shot 示例。"""
from catalog29 import *
from engine29 import compile_sql,execute,verify,details
from intent29 import parse

def examples(meta):
    names=read(KNOW/'aliases.json')
    questions=[]
    for i in range(6):
        season=meta['quarters'][-i-2]
        mid=sorted(meta['rosters'][season])[i+6]
        name=meta['rosters'][season][mid]
        questions.extend([season+'全国'+LABELS[NAT[i%4]][0],season+name+'管理资产',season+'管理规模排名前'+str(2+i)+'的机构',
            season+'管理规模超过'+str(200+i*110)+'亿元的投管人',season+name+'市场份额',
            season+name+'集合计划固定收益类当年收益率',season+name+'单一计划含权益类近三年累计收益率'])
    items=[]
    for s in questions:
        p=parse(s,meta,names)
        sql,args,v,*_=compile_sql(p)
        data=execute(sql,args,p)
        rows,_=details(p,data)
        verify(p,rows)
        items.append(dict(question=s,sql=sql,params=args,view=v,filters=p,rows=len(rows),
                          sample=rows[0],source_id=rows[0]['record_id']))
    dump(KNOW/'sql_examples.json',items)
    return items
def ready(force=False):
    m=build() if force else ensure()
    stamp=m['version']+':'+digest(Path(__file__))+':'+digest(HERE/'intent29.py')+':'+digest(HERE/'engine29.py')
    version_file=KNOW/'examples.version'
    if force or not (KNOW/'sql_examples.json').exists() or not version_file.exists() or version_file.read_text()!=stamp:
        examples(m)
        version_file.write_text(stamp)
    return m
if __name__=='__main__':
    m=ready(True)
    print('已生成视图',len(VIEWS),'示例',len(read(KNOW/'sql_examples.json')),'版本',m['version'])
