"""Build an offline defense bundle from the verified local release. No network or credentials."""
import csv
import io
import json
import os
import posixpath
import re
from hashlib import sha256
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

BASE = Path(__file__).resolve().parents[2]
DEFENSE = BASE / '答辩'
FINAL = DEFENSE / '成品'
QA = BASE / 'acceptance/v215'
BENCH = QA / 'benchmark'
WALK = QA / 'walkthrough'
DECK = '企业年金行业数据分析系统-实习答辩.pptx'
EXAMPLE = '三轮收益率分析.pptx'
SCRIPT = '大纲与逐页讲稿.md'
PRIVATE = re.compile(rb'C:[/\\]|127\.0\.0\.1|TargetMode="External"|\.env\b|Bearer |api[_-]?key|sk-[a-zA-Z0-9_-]{20,}', re.I)


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def check_deck(data, count):
    with ZipFile(io.BytesIO(data)) as z:
        assert z.testzip() is None
        names = z.namelist()
        for name in names:
            if name.endswith(('.xml', '.rels')):
                assert not PRIVATE.search(z.read(name)), name
                ET.fromstring(z.read(name))
        slides = [name for name in names if re.fullmatch(r'ppt/slides/slide\d+\.xml', name)]
        notes = [name for name in names if re.fullmatch(r'ppt/notesSlides/notesSlide\d+\.xml', name)]
        assert len(slides) == len(notes) == count
        xml = [ET.fromstring(z.read(f'ppt/slides/slide{i}.xml')) for i in range(1, count+1)]
        titles = [' '.join(t.text or '' for t in root.findall('.//{*}t')) for root in xml]
        tables = sum(len(s.findall('.//{*}tbl')) for s in xml)
        charts = sum(len(s.findall('.//{*}chart')) for s in xml)
        if count == 18:
            assert (tables, charts) == (6, 2)
            assert len(xml[2].findall('.//{*}cxnSp')) == 8
            colors = {c.get('val') for c in xml[2].findall('.//{*}sp/{*}spPr/{*}solidFill/{*}srgbClr')}
            assert len(colors - {'FFFFFF'}) >= 9
            assert all(x in titles[15] for x in ('112 / 112', '109 / 112', '97.3%'))
            assert all(x in titles[16] for x in ('3,564', '169', '84 / 84', '3 次'))
        else:
            assert tables >= 3
            assert all(x in ' '.join(titles) for x in ('招商基金', '易方达', '10.70%', '8.55%', '0.19%', '0.22%'))
        print(f'{count} 页，{tables} 张原生表格，{charts} 张原生图表')


def build():
    stats = read(BENCH/'summary.json')
    cells = read(QA/'census/cells.json')
    assert stats['run'] == 'release' and stats['source'] == cells['source'] and stats['db'] == cells['db']
    assert (stats['passed'], stats['total'], stats['strict'], stats['fallback'], cells['total']) == (112, 112, 109, 3, 3564)
    assert len(list(csv.DictReader((BENCH/'answers.csv').read_text(encoding='utf-8-sig').splitlines()))) == 112
    http = read(WALK/'http.json')
    assert not http['errors'] and all(200 <= code < 300 for _, code in http['calls'])
    files = {name: (FINAL/name).read_bytes() for name in (DECK, 'Pipeline.png')}
    assert sha256(files[DECK]).hexdigest() == read(DEFENSE/'制作脚本/build/final1/validation.json')['finalSha256']
    check_deck(files[DECK], 18)
    for name in (EXAMPLE, 'overview-table.png', 'compare-table.png', 'filtered.png'):
        files['现场演示/'+name] = (WALK/name).read_bytes()
    check_deck(files['现场演示/'+EXAMPLE], 6)
    for name in ('answers.csv', 'answers.json', 'index.html', 'summary.json', 'frozen.json', 'frozen.sha256', 'README.md'):
        files['问答题库/'+name] = (BENCH/name).read_bytes()
    # Adapt references for a laptop without the source repository.
    qa = files['问答题库/README.md'].decode('utf-8')
    qa = qa[:qa.index('在项目的 src 目录')] + '本包提供两遍完整结果和冻结参照值。复跑脚本与运行环境保留在开发机。\n\n' + qa[qa.index('## 逐题回答'):]
    files['问答题库/README.md'] = qa.encode()
    notes = (FINAL/SCRIPT).read_text(encoding='utf-8')
    notes = notes.replace('双击 [start.cmd](../../src/start.cmd)，进入自然语言问数。','在开发机双击 start.cmd 进入自然语言问数。离线可直接打开题库。')
    notes = notes.replace('../../acceptance/v215/benchmark/', '问答题库/')
    notes = notes.replace('../../acceptance/v215/demo/', '现场演示/')
    files[SCRIPT] = notes.encode()
    files['现场演示/全库核验.json'] = (QA/'census/cells.json').read_bytes()
    files['先读我.txt'] = (
        '企业年金行业数据分析系统　2.15 实习答辩\r\n\r\n'
        '请先解压。主目录有 18 页答辩稿、逐页讲稿与九色 Pipeline 图。\r\n'
        '打开「问答题库/index.html」可离线查看 14 组实测。按左右键切换轮次，右侧切换遍次。逐轮结果见 answers.csv。\r\n'
        '先演示 Q01 收益口径，再选 Q07 份额差或 Q10 经营分析。Q12 用于说明零收益和无样本的区别。\r\n\r\n'
        '答辩第 13 页另有一个比较分支。以下三句在开发机同一新会话内逐条发送，每轮截图在「现场演示」中。\r\n'
        '1. 2025Q1，招商基金的收益率怎么样？　overview-table.png\r\n'
        '2. 只看固定收益类。　filtered.png\r\n'
        '3. 易方达和它比呢？　compare-table.png\r\n'
        '看集合计划固定收益类。易方达当年累计高 0.03 个百分点，招商近三年累计高 2.15 个百分点。\r\n'
        '点击生成分析 PPT。网页实际导出的 6 页样例见「现场演示/三轮收益率分析.pptx」。\r\n\r\n'
        '固定题库业务通过 112/112，严格通过 109/112。3 次解读使用核验事实回退。不能将该成绩外推为任意问题的准确率。\r\n'
        '讲稿与备注中的项目内核验路径供开发机复查。此包不含开发环境、原始文档、数据库或运行凭据。\r\n'
    ).encode('utf-8-sig')
    for name, data in files.items():
        if name.endswith(('.md', '.html', '.txt', '.csv', '.json')):
            assert not PRIVATE.search(data), name
        if name.endswith(('.md', '.html')):
            links = re.findall(r'\]\(([^)]+)\)|href="([^"]+)"', data.decode())
            for md, href in links:
                link = (md or href).split('#')[0]
                if link:
                    assert posixpath.normpath(posixpath.join(posixpath.dirname(name), link)) in files, (name, link)
    target = DEFENSE / '企业年金系统-答辩材料.zip'
    tmp = target.with_suffix('.zip.tmp')
    with ZipFile(tmp, 'w', compression=ZIP_DEFLATED) as bundle:
        for key, data in files.items():
            bundle.writestr(key, data)
    with ZipFile(tmp) as bundle:
        assert bundle.testzip() is None and all(bundle.read(k) == v for k, v in files.items())
    os.replace(tmp, target)
    print(target.name, len(files), target.stat().st_size)


if __name__ == '__main__':
    build()
