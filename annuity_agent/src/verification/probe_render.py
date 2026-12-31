"""Blind side-by-side rendering of safe chart / outline choices. App renderer is independent."""
from .probe_grade import *
from PIL import Image,ImageDraw,ImageFont
import random
def render(dest,stage):
    items=cases()
    graded=json.loads((dest/(stage+'_items.json')).read_text('utf8'))
    codes=list({x['model'] for x in graded})
    codes.sort()
    random.Random(85).shuffle(codes)
    def label(model):return chr(65+codes.index(model))
    mapping={label(m):m for m in codes}
    save(dest/(stage+'_keys.json'),mapping)
    for role in ('chart','deck'):
        folder=dest/(stage+'_renders')/role
        folder.mkdir(exist_ok=True,parents=True)
        rows=sorted([r for r in graded if r['role']==role and r['rep']==0],key=lambda r:(label(r['model']),r['idx']))
        all_images=[]
        for r in rows:
            i=r['idx'];q,target=items[role][i]
            img=Image.new('RGB',(640,352),'white')
            d=ImageDraw.Draw(img)
            def text(t,x,y,size=19,color='#233949'):
                d.text((x,y),str(t),font=ImageFont.truetype('msyh.ttc',size),fill=color)
            tag=label(r['model'])+str(i+1).zfill(2)
            v=r.get('result')
            text(tag+'   '+(q['问题'] if role=='chart' else q['用户要求']),20,15)
            if not r['valid']:
                text('规格未通过核验，改用模板',20,114,26,'#a24432')
            elif role=='deck':
                facts={row['id']:row for row in q['历史']}
                layouts=dict(summary='数据摘要',table='明细表',trend='趋势图',compare='机构对比')
                for j,p in enumerate(v['pages']):
                    text(str(j+1).zfill(2)+'   '+facts[p['id']]['topic'],25,58+34*j)
                    text(layouts[p['layout']],460,58+34*j,17,'#38605a')
                if not v['pages']:text('无有效内容，停止导出',30,95)
            else:
                text(q['列'],20,54,15)
                data=q['数据'];style=v['type']
                text(' / '.join([style,','.join(v['fields']),v['breaks']]),20,312,17)
                def at(f):return 1+ord(f)-97+int(q['列'].startswith('机构 季度'))
                if style in ('table','heat'):
                    for j,row in enumerate(data[:7]):text('   '.join(str(x or '—') for x in row),25,91+28*j,15)
                else:
                    for n,field in enumerate(v['fields']):
                        col=at(field)
                        vs=[float(row[col]) if row[col]!=None else None for row in data]
                        nums=[x for x in vs if x is not None]
                        if not nums:continue
                        lo,hi=min(nums),max(nums)
                        ink=['#156b65','#3c6295','#9b6c37'][n%3]
                        if style=='card':text(data[0][col],50+170*n,132,39,ink)
                        elif style=='bar':
                            for j,x in enumerate(vs):
                                if x is None:continue
                                step=202/len(vs); y=95+j*step
                                x0=100-min(0,lo)*480/(hi-min(0,lo) or 1)
                                x1=x0+x*480/(hi-min(0,lo) or 1)
                                d.rectangle((min(x0,x1),y,max(x0,x1),y+.67*step),fill=ink)
                        else:
                            prev=None
                            count=len(v['fields'])
                            for j,x in enumerate(vs):
                                if x is None:prev=None;continue
                                px=45+550*j/max(1,len(vs)-1)
                                py=90+210/count*(n+.91-.80*(x-lo)/(hi-lo or 1))
                                period=str(data[j][0])
                                broken=(v['breaks']=='year' and period.endswith('Q1') or v['breaks']=='basis' and period=='2022Q4')
                                if v['breaks']=='missing' and j:
                                    pos=lambda s:4*int(s[:4])+int(s[-1])
                                    broken=pos(period)!=pos(data[j-1][0])+1
                                if prev and not broken and style!='scatter':d.line([prev,(px,py)],ink,3)
                                d.ellipse((px-4,py-4,px+4,py+4),fill=ink)
                                prev=(px,py)
            img.save(folder/(tag+'.png'))
            all_images.append(img)
        for part in range(0,len(all_images),12):
            page=Image.new('RGB',(1200,220*4),'#eee')
            for j,im in enumerate(all_images[part:part+12]):page.paste(im.resize((398,218)),(j%3*400,j//3*220))
            page.save(folder/('sheet'+str(part//12)+'.png'))
if __name__=='__main__':render(OUT/'probes'/sys.argv[1],sys.argv[2])
