"""本机 Edge 离线冒烟测试，无需启动问数服务器。"""
from cases import *
sys.path.insert(0,str(HERE.parent/'04-自然语言查询'/'.tmp'/'browser'))
from playwright.sync_api import sync_playwright
def check():
    errors=[]
    with sync_playwright() as pw:
        b=pw.chromium.launch(channel='msedge',headless=True,args=['--disable-background-networking','--no-first-run','--disable-sync'])
        for width in (1360,390):
            page=b.new_page(viewport={'width':width,'height':935},offline=True)
            page.on('pageerror',lambda e:errors.append(type(e).__name__))
            page.goto((HERE/'三类分析与模型实测.html').as_uri())
            btn=page.locator('nav button')
            for i,n in enumerate([20,22,22,17]):
                btn.nth(i).click()
                rows=page.locator('tbody tr')
                assert rows.count()==n and not errors,(i,errors)
                assert page.evaluate('document.documentElement.scrollWidth<=innerWidth'),(width,i)
                if i<3:assert '未通过' not in page.inner_text('#note')
                if i==0:
                    assert '45,176.13' in page.inner_text('#cards')
                    page.screenshot(path=str(TEMP/('web'+str(width)+'.png')))
                    page.select_option('select',index=1)
                    assert '196,263' in rows.first.inner_text()
                    page.select_option('select',index=2)
                    assert '3,425.44' in rows.first.inner_text()
                elif i<3:
                    page.fill('input','招商')
                    assert rows.count()==1 and ('招商基金' in rows.first.inner_text())
                    assert ('865.30' if i==1 else '2.07') in rows.first.inner_text()
                else:
                    assert 'deepseek-v4-flash' in page.inner_text('#grid')
                    page.screenshot(path=str(TEMP/('compare'+str(width)+'.png')))
                page.click('summary');assert page.locator('pre').is_visible()
            page.close()
        b.close()
    assert not errors
    print('桌面和移动端均通过，四个页签、指标、机构筛选和证据展开正常')
if __name__=='__main__':check()
