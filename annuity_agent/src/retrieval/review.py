"""Blinded second pass by configured model. This is not a human signature."""
from evaluate import *
from retrieval_cases import fixtures
sample=[c for s in ('dev','sealed') for c in dataset(s) if c['group']=='口径' and c['required']]
inputs={c['id']:c['question'] for c in sample}
gw=model.Gateway()
result={}
for i in range(0,len(sample),5):
    batch={c['id']:c['question'] for c in sample[i:i+5]}
    body='你是企业年金分析复核员。对每个问题，仅选择一个最符合问题的主要指标。环比、同比由季度间隔判断。优先满足指定单位与样本范围。仅输出 JSON 对象，键为题号，值为英文指标 ID 字符串。候选和问题为 '+model.compact([fixtures()[0],batch])
    result.update(gw.send('review',body))
rows=[dict(id=c['id'],vote=result.get(c['id']),agreement=result.get(c['id']) in c['required']) for c in sample]
save(REPORT/'review.json',dict(method='blind_model_review',events=gw.events,rows=rows))
print('blind review',sum(x['agreement'] for x in rows),len(rows))
