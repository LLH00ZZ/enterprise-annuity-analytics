"""Run the three-turn story through the website, inspect the source pane and the downloaded report."""
import sys
from urllib.parse import urljoin
from zipfile import ZipFile
from .browser214 import run, OUT
from presentation.render import Presentation

QUESTIONS = [
    '招商基金 2025Q2 和 2025Q3 管理规模分别是多少亿元？',
    '同期的组合数呢？',
    '同期的市场份额呢？',
]


def check(page, dest):
    for i, (q, expected) in enumerate(zip(QUESTIONS, [('20.81', '2.46%'), ('增加 2 个', '2.22%'), ('0.087850', '个百分点')])):
        page.fill('#q', q)
        page.click('#ask')
        page.locator('#title').get_by_text(q,exact=True).wait_for(timeout=35000)
        page.locator('#analysis strong').wait_for(timeout=28000)
        summary=page.inner_text('#analysis')
        assert all(t in summary for t in expected),summary
        assert f'{i+1} 轮' in page.locator('#export').inner_text()
        page.locator('#answer .card').first.screenshot(path=dest/['insight.png','count.png','share.png'][i])
        if i==0:
            page.locator('#analysis').get_by_text('计算依据',exact=True).first.click()
            page.locator('.proof-formula').wait_for()
            text=page.locator('#content').inner_text()
            assert all(v in text for v in ['846.498214','867.312072','增幅 =','N-2025Q2','N-2025Q3']),text[:350]
            links=page.locator('#content a')
            assert links.count()==2
            for a in links.all():
                href=a.get_attribute('href')
                assert href.startswith('/api/source/') and page.request.get(urljoin(page.url,href)).status==200
            page.locator('#body').screenshot(path=dest/'formula.png')
            page.set_viewport_size(dict(width=390,height=844))
            assert page.evaluate('document.documentElement.scrollWidth<=innerWidth')
            page.set_viewport_size(dict(width=1320,height=940))
    with page.expect_download(timeout=90000) as d:
        page.click('#export')
    path=dest/'三轮分析.pptx'
    d.value.save_as(path)
    with ZipFile(path) as z:
        assert z.testzip() is None
    deck=Presentation(path)
    text='\n'.join(s.text for sl in deck.slides for s in sl.shapes if s.has_text_frame)
    notes='\n'.join(sl.notes_slide.notes_text_frame.text for sl in deck.slides)
    assert all(x in text for x in ('20.81','2.46%','2.22%','0.087850')),text[:800]
    assert all(x in notes for x in ('2025Q2','2025Q3','增幅','基期')),notes[:300]
    print('Report',len(deck.slides),'pages. Source links, numbers and notes verified.')


if __name__=='__main__':
    dest=OUT.parent/'v216'/sys.argv[1]
    dest.mkdir(parents=True,exist_ok=False)
    run(dest,True,sys.argv[2] if len(sys.argv)>2 else None,check)
