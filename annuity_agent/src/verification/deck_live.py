from .panel import *
from .business import SHOW
from .baseline import OUT,save
from .deckdraft import tiles
from planning import coordinator
from presentation.render import verify,write,Presentation
from presentation.outline import make
from materials import snapshot
import sys,json,time,zipfile
def run(dest,n):
    dest.mkdir()
    coordinator.LOG=dest/'traces.jsonl'
    app,_=application(ad.configured(True),True,planner_strategy='v3');core=app.extensions['planning']
    records=[]
    with app.test_client() as c:
        for rep in range(n):
            sid=key()
            for i,text in enumerate(SHOW+['重新查询2025Q2海富通基金资产管理规模']):
                if i==3:
                    book=snapshot(core,sid,i);start=time.monotonic()
                    req=dict(session_id=sid,expected_revision=i,client_request_id=key())
                    res=c.post('/api/decks',json=req)
                    assert res.status_code==202,res.status_code
                    jid=res.get_json()['job_id'];path='/api/decks/'+jid;scope='?session_id='+sid
                    assert c.post('/api/decks',json=req).get_json()['job_id']==jid
                r=c.post('/api/ask',json=dict(session_id=sid,expected_revision=i,question=text,client_request_id=key())).get_json()
                assert r['status']=='ok',r['answer']
                if i==3:assert r['groups'][0]['filters']['ids']==['M01']
                elif r.get('analysis',{}).get('eligible'):
                    x=c.post('/api/insight',json=dict(session_id=sid,request_id=r['request_id'],data_version=r['data_version'],trigger='auto')).get_json()
                    assert x['analysis_status']=='ready',x['analysis_status']
            for _ in range(240):
                d=c.get(path+scope).get_json()
                if d['status'] in ('ready','failed'):break
                time.sleep(.5)
            assert d['status']=='ready',d
            assert d['summary']['count']==3 and d['revision']==3
            blob=c.get(path+'/download'+scope)
            assert blob.status_code==200
            f=dest/f'report{rep}.pptx';f.write_bytes(blob.data)
            ppt=Presentation(f)
            body=''.join(shape.text for sl in ppt.slides for shape in sl.shapes if shape.has_text_frame)
            notes=''.join(sl.notes_slide.notes_text_frame.text for sl in ppt.slides)
            assert all(w in body for w in ('招商基金','34.15','4.11%','21.92%','0.3308','组合','1.72%','1.91%','当年累计','同业中位数','0.19','19/22'))
            assert '海富通' not in body+notes and 'M01-2025Q2' in notes
            assert all('record_id' in sl.notes_slide.notes_text_frame.text for sl in list(ppt.slides)[1:-1])
            j=core.decks.jobs[jid]
            d.update(events=j['events'],download=len(blob.data))
            records.append(d);print(d,flush=True)
            save(dest/'jobs.json',records)
            if rep==0:
                modelplan=make(book,False,[])
                labels=[next(sh.text for sh in sl.shapes if sh.has_text_frame and sh.top.pt==66).split()[0] for sl in list(ppt.slides)[1:-1]]
                modelplan['pages'].sort(key=lambda p:labels.index(p['label']))
                checks=write(modelplan,dest/'review.pptx')
                verify(f,checks,dest);tiles(dest);(dest/'review.pptx').unlink()
            c.post('/api/ask',json=dict(session_id=sid,question='清空会话',expected_revision=4,client_request_id=key()))
            assert c.get(path+'/download'+scope).status_code==404
    assert any(d['events'] and d['events'][0].get('http')==200 and not d['template'] for d in records)
    core.close()
if __name__=='__main__':run(OUT/sys.argv[1],int(sys.argv[2]))
