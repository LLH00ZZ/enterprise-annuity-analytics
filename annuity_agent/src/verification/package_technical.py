"""Bundle only the verified release files, rewriting links for offline viewing."""
import csv
import io
import os
import re
import posixpath
from zipfile import ZipFile,ZIP_DEFLATED
from hashlib import sha256
from .package215 import PRIVATE,read,DEFENSE,DECK,SCRIPT,BASE
from .replay import code

def pack():
    final=DEFENSE/'技术讲解版'
    qa=BASE/'acceptance/v216'
    summary=read(qa/'benchmark/summary.json')
    online=read(qa/'online/summary.json')
    census=read(qa/'census/metrics.json')
    assert census['source']==summary['source']==online['source']==code()
    assert census['db']==summary['db']==online['db']
    assert (summary['run'],summary['strict'],summary['total'],online['passed'])==('proactive216',112,112,10)
    assert not read(qa/'web/http.json')['errors']
    files={name:(final/name).read_bytes() for name in (DECK,'Pipeline.png')}
    files['技术实测/爬虫与SQL核验.json']=(DEFENSE/'制作脚本/build/technical-facts.json').read_bytes()
    files['技术实测/指标检索.json']=(DEFENSE/'制作脚本/技术实测/technical-retrieval.json').read_bytes()
    files['技术实测/散点图.png']=(DEFENSE/'制作脚本/技术实测/technical-scatter.png').read_bytes()
    fingerprint=sha256(files[DECK]).hexdigest()
    receipts=(DEFENSE/'制作脚本/build').glob('tech-final*/validation.json')
    assert any(read(p)['finalSha256']==fingerprint for p in receipts), 'No matching validation receipt'
    for name in ['三轮分析.pptx','insight.png','formula.png','share.png','count.png']:
        files['现场演示/'+name]=(qa/'web'/name).read_bytes()
    for name in ['answers.csv','index.html','summary.json','answers.json','frozen.json','frozen.sha256']:
        files['问答题库/'+name]=(qa/'benchmark'/name).read_bytes()
    assert len(list(csv.DictReader(io.StringIO(files['问答题库/answers.csv'].decode('utf-8-sig')))))==summary['total']
    for name in ['results.json','summary.json']:
        files['主动计算/'+name]=(qa/'online'/name).read_bytes()
    files['主动计算/metrics.json']=(qa/'census/metrics.json').read_bytes()
    bench=(qa/'benchmark/README.md').read_text('utf8')
    files['问答题库/README.md']=(bench[:bench.index('在项目的 src 目录')]+'复测脚本放在开发机，展示包可直接离线查阅。\n\n'+bench[bench.index('## 逐题回答'):]).encode()
    notes=(final/SCRIPT).read_text('utf8')
    notes=notes.replace('双击 [start.cmd](../../src/start.cmd) 打开系统。','在开发机双击 start.cmd 启动本机服务。离线展示可打开“现场演示”文件夹。')
    for old,new in [('benchmark','问答题库'),('online','主动计算'),('web','现场演示')]:
        notes=notes.replace('../../acceptance/v216/'+old+'/',new+'/')
    files[SCRIPT]=notes.encode()
    files['先读我.txt']=(
        '企业年金行业数据分析系统 2.16\r\n\r\n'
        '先解压，再打开主目录的 18 页技术讲解版答辩稿。讲稿包含现场提问顺序，幻灯片备注包含讲解要点与核验出处。\r\n'
        '“技术实测”含爬虫归档核验、SQL 查询示例、检索候选排序和散点图。\r\n'
        '“现场演示”有 3 轮问答截图、基期计算依据与网页实际生成的 5 页分析报告。\r\n'
        '“问答题库/index.html”可断网查看 14 组问题的两遍真实回答。“主动计算/results.json”提供另 10 轮专项试问记录。\r\n'
        '测试衡量本次固定题目的表现。备注中的工作区路径供开发机核对使用，包内不含数据库、脚本环境或凭据。\r\n'
    ).encode('utf-8-sig')
    for name,data in files.items():
        if name.endswith('.pptx'):
            with ZipFile(io.BytesIO(data)) as ppt:
                assert ppt.testzip() is None
                parts=ppt.namelist()
                assert len([s for s in parts if re.fullmatch(r'ppt/slides/slide\d+\.xml',s)])==(18 if name==DECK else 5)
                assert not any(PRIVATE.search(ppt.read(s)) for s in parts if s.endswith(('.xml','.rels')))
        elif not name.endswith('.png'):
            assert not PRIVATE.search(data),name
        if name.endswith(('.html','.md')):
            for md,href in re.findall(r'\]\(([^)]+)\)|href="([^"]+)"',data.decode()):
                link=(md or href).split('#')[0]
                if link:
                    assert posixpath.normpath(posixpath.join(posixpath.dirname(name),link)) in files,(name,link)
    dest=DEFENSE/'企业年金系统-2.16技术讲解版答辩材料.zip'
    tmp=dest.with_suffix('.zip.tmp')
    with ZipFile(tmp,'w',compression=ZIP_DEFLATED) as bundle:
        for name,data in files.items():bundle.writestr(name,data)
    with ZipFile(tmp) as bundle:
        assert bundle.testzip() is None and all(bundle.read(k)==v for k,v in files.items())
    os.replace(tmp,dest)
    print(dest.name,len(files),'files',dest.stat().st_size,'bytes')

if __name__=='__main__':
    pack()
