"""Write a reproducible Markdown checkpoint. Never mutate baseline or earlier attempts."""
from .baseline import OUT
from collections import Counter
import json,sys,subprocess
from pathlib import Path
def document(run,label,suite):
    dest=OUT/run
    rows=json.loads((dest/'grades.json').read_text('utf8'))
    files=json.loads((dest/'manifest.json').read_text('utf8'))
    assert len(rows)==sum(map(len,files['cases'].values()))*files['repeats']
    cmd=[sys.executable,'-B','-m','unittest','-v',*suite.split(',')]
    result=subprocess.run(cmd,capture_output=True,encoding='utf8')
    (dest/'unit.log').write_text(result.stderr+result.stdout,'utf8')
    result.check_returncode()
    doc=['# '+label,'','[模块测试](unit.log) · [逐轮结果](grades.json) · [输入与版本](manifest.json) · [调用轨迹](traces.jsonl)','',
        '实际使用内部模型与 SQLite，通过 Flask 的 /api/ask 回放。此阶段仅验收问数，独立于后续浏览器和自动报告测试。','',
        '| 场景 | 轮次 | 通过 | 卡住 | 错答 | 故障 |','|---|---:|---:|---:|---:|---:|']
    for k in [*files['cases'],'合计']:
        group=Counter(x['grade'] for x in rows if x['case']==k or k=='合计')
        doc.append(f"| {k} | {sum(group.values())} | {group['通过']} | {group['卡住']} | {group['错答']} | {group['故障']} |")
    print(doc[-1])
    doc.extend(['','未通过的轮次','']+[f"- {x['id']} 第 {x['rep']} 遍，{x['reason']}，{x['actual']}" for x in rows if x['grade']!='通过'])
    if all(r['grade']=='通过' for r in rows):doc[-2:]=['全部通过。']
    (dest/'README.md').write_text('\n'.join(doc),'utf8')
if __name__=='__main__':document(*sys.argv[1:])
