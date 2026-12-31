"""Use real SQLite rows, per-browser cookies and real slide rendering, no network."""
from .panel import *
from planning import coordinator
from planning.selection218 import conditions,choose
from planning.research218 import research
from planning.recall218 import references
from planning.memory import Session
from planning.contracts import Invalid
from metrics.projection import load
from comparison218 import compare,difference
from presentation import render,outline
from materials import snapshot
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
from decimal import Decimal as D
from io import BytesIO
from zipfile import ZipFile
import unittest,os,time,json,sqlite3,hashlib
OUT=Path(__file__).resolve().parents[2]/'acceptance/v218/integration'
OUT.mkdir(parents=True,exist_ok=True)

class Check(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory(dir=OUT);self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)/'sessions.sqlite'
        p=patch.object(coordinator,'LOG',OUT/'audit.jsonl');p.start();self.addCleanup(p.stop)
        self.boot()
        self.sid=key();self.rev=0
    def boot(self):
        app,_=application(ad.configured(False),False,planner_strategy='v3',conversation_path=self.path)
        self.app=app;app.testing=True;self.c=app.test_client();self.core=app.extensions['planning']
        self.addCleanup(self.core.close)
    def ask(self,metric='assets_yi',ids=('M06',),a='2025Q1',b='2025Q3',view='auto'):
        req=query([metric] if isinstance(metric,str) else metric,ids,a,b,session_id=self.sid,expected_revision=self.rev,view=view)
        self.last=req
        r=self.c.post('/api/series',json=req)
        self.assertEqual(r.status_code,200)
        v=r.get_json()
        self.assertEqual(v['status'],'ok',v.get('answer'))
        self.rev=v['revision']
        return v
    def state(self,**kw):return dict(session_id=self.sid,expected_revision=self.rev,**kw)
    def plot(self,r,kind):
        c=r['charts'][0]
        return self.c.post('/api/plots',json=dict(session_id=self.sid,result_id=c['result'],id=c['id'],kind=kind,peer=False))
    def deck(self,name,turns=None):
        req=self.state()
        if turns:req.update(turns=turns)
        v=self.c.post('/api/decks/preview',json=req).get_json()
        self.assertTrue(v['allowed'],v)
        req.update(content_id=v['content_id'],client_request_id=key())
        z=self.c.post('/api/decks',json=req)
        self.assertEqual(z.status_code,202,z.get_json())
        job=z.get_json()['job_id']
        url='/api/decks/'+job
        for _ in range(200):
            info=self.c.get(url+'?session_id='+self.sid).get_json()
            if info['status'] in ('ready','failed'):break
            time.sleep(.08)
        self.assertEqual(info['status'],'ready',info)
        self.url=url+'/download?session_id='+self.sid
        data=self.c.get(self.url).data
        (OUT/(name+'.pptx')).write_bytes(data)
        return render.Presentation(BytesIO(data))
    def test_rank(self):
        from planning.resolve214 import top_spec
        self.assertIsNone(top_spec('两家机构规模排名怎么样',{'top':2}))
        self.assertEqual(top_spec('规模排名前五家',{}),5)
        self.assertEqual(difference('rank_gain',5,2),3)
        self.assertEqual(difference('scale_rank',3,8),5)
        for k in ['scale_rank','performance_rank','assets_yi','rank_gain']:
            rows=[dict(report_q='2026Q2',manager_id=i,name=i,record_id=n,**{k:n}) for n,i in enumerate(['M06','M07'],2)]
            p=dict(metric=k,topic='scale',start='2026Q2',end='2026Q2',ids=['M06','M07'])
            d=compare(p,rows,k,'名')
            self.assertEqual(D(d['value']),-D(compare(dict(p,ids=p['ids'][::-1]),rows[::-1],k,'名')['value']))
            rows[1][k]=2
            self.assertEqual(compare(p,rows,k,'名')['direction'],'并列' if k.endswith('rank') else '持平')
            rows[1][k]=None;self.assertIsNone(compare(p,rows,k,'名'))
    def test_conditions(self):
        m=load(self.core.meta['version'])['2025Q3']
        for text,n in [('超过3000亿元',5),('至少3325.991134亿元',5),('大于3325.991134亿元',4),('超过3500亿',4),
                       ('规模等于3325.991134亿',1),('规模在3325.991134亿到3704亿',2),('小于3325.991134亿',17),('不高于3325.991134亿',18)]:
            rule=dict(candidates=[],conditions=conditions(text),stages=[])
            self.assertEqual(len(choose(m,rule)),n,text)
        stage=dict(metric='assets_wan',asc=False,limit=1,ties=True)
        tiny=dict(rows={i:dict(assets_wan='1') for i in ['A','B']},total=2)
        self.assertEqual(choose(tiny,dict(candidates=[],conditions=[],stages=[stage])),['A','B'])
    def test_panel_threshold(self):
        req=query(['assets_yi'],[],'2025Q3','2025Q3',session_id=self.sid,expected_revision=0)
        req['thresholds']=[dict(metric='assets_yi',op='>=',raw='3325.991134'),dict(metric='portfolio_count',op='<',raw='400')]
        v=self.c.post('/api/series',json=req).get_json()
        self.assertEqual(v['status'],'ok',v.get('answer'))
        m=load(self.core.meta['version'])['2025Q3']
        ids={i for i,r in m['rows'].items() if D(r['assets_wan'])>=D('33259911.34') and int(r['portfolio_count'])<400}
        self.assertEqual({r['manager_id'] for r in v['groups'][0]['rows']},ids)
        self.assertEqual(len(v['selection']['conditions']),2)
        req['thresholds'][0]['raw']='1 or true'
        self.assertEqual(self.c.post('/api/series',json=req).status_code,400)
    def test_dates_and_added_ranks(self):
        from planning.evidence214 import span
        from metrics.intent import advanced
        for q in ['去年这个季度呢','上年那一季','上一年的这期']:
            self.assertEqual(span(q,dict(start='2026Q1',end='2026Q2'),'2026Q3'),('2025Q2','2025Q2'))
        self.assertIsNone(advanced('那泰康资产和它对比一下呢',{'metrics':['share_pct','scale_rank']},['share_pct']))
    def test_research(self):
        v=research(self.core.meta,'2025Q3','dilution',[])
        self.assertEqual(len(v['rows']),10)
        self.assertEqual(v['coverage']['states'],dict(VALID=92,NO_SAMPLE=15,DASH=25))
        self.assertTrue(all(D(x['gap'])<0 and D(x['growth'])>0 for x in v['rows']))
        (OUT/'research.json').write_text(json.dumps(v,ensure_ascii=False,indent=1),encoding='utf8')
        x=self.ask('group_share_pct',['M06','M04'],'2025Q3','2025Q3')
        self.assertEqual(sum(D(r['group_share_pct']) for r in x['rows']),100)
    def test_calendar(self):
        for suffix,n in [('',132),('?id=M04&id=M06',12)]:
            r=self.c.get('/api/calendar'+suffix).get_json()
            self.assertEqual(r['YTD']['latest'],'2026Q3')
            self.assertEqual(r['YTD']['complete'],'2026Q3')
            self.assertEqual(r['YTD']['periods'][-1]['actual'],n)
            self.assertEqual(r['national']['periods'][-1]['actual'],1)
        self.assertEqual(self.c.get('/api/calendar?id=X').status_code,400)
    def test_isolation(self):
        r=self.ask()
        self.assertFalse(self.path.exists())
        self.assertEqual(self.c.post('/api/series',json=self.last).get_json()['request_id'],r['request_id'])
        other=self.app.test_client()
        for api in ('ask','series','plots','insight','decks','sessions','detail','star'):
            self.assertEqual(other.post('/api/'+api,json=self.state()).status_code,403)
        self.ask(ids=['M07'])
        self.assertEqual(self.c.post('/api/series',json=dict(self.last,client_request_id=key())).status_code,409)
        self.assertEqual(self.core.store.sessions[self.sid].revision,2)
    def test_save_restore_delete(self):
        self.ask();self.ask('share_pct');saved=self.c.post('/api/sessions',json=self.state()).get_json()
        base='/api/sessions/'+saved['id']
        other=self.app.test_client();self.assertEqual(other.get('/api/sessions').get_json()['items'],[])
        self.assertEqual(other.post(base+'/restore',json={}).status_code,403)
        cookie=self.c.get_cookie('annuity_session',path='/api').value
        self.boot();self.c.set_cookie('annuity_session',cookie,path='/api')
        x=self.c.post(base+'/restore',json={}).get_json();self.assertNotEqual(x['session_id'],self.sid)
        self.sid=x['session_id']
        self.assertEqual(self.plot(x['history'][0],'slope').status_code,200)
        self.deck('restored',['t1'])
        self.assertEqual(self.c.delete(base).status_code,200)
        self.assertEqual(self.c.get(self.url).status_code,404)
        with sqlite3.connect(self.path) as c:
            for t in ('sessions','result_sets','summaries','turns','facts','materials'):self.assertEqual(c.execute('select count(*) from '+t).fetchone()[0],0)
    def test_version(self):
        self.ask()
        base='/api/sessions/'+self.c.post('/api/sessions',json=self.state()).get_json()['id']
        with patch.dict(self.core.meta,version='another'):
            x=self.c.post(base+'/restore',json={}).get_json()
            self.assertTrue(x['read_only']);self.assertNotIn('session_id',x)
            d=self.c.post(base+'/recalculate',json={}).get_json()
            self.assertEqual(d['current'],'another')
            self.assertEqual(d['spec']['manager_ids'],['M06'])
            self.assertEqual(len(d['before'][0]),3)
        clone=self.c.post('/api/series',json=dict(d['spec'],session_id=key(),client_request_id=key(),expected_revision=0)).get_json()
        self.assertEqual([v[2] for v in d['before'][0]],[r['assets_yi'] for r in clone['groups'][0]['rows']])
        self.assertEqual(self.app.test_client().post(base+'/recalculate',json={}).status_code,403)
    def test_flags(self):
        self.ask()
        with patch.dict(os.environ,ANNUITY_SESSIONS='off',ANNUITY_DECK_SELECTION='0'):
            self.assertEqual(self.c.post('/api/sessions',json=self.state()).status_code,503)
            self.assertEqual(self.c.post('/api/decks/preview',json=self.state()).status_code,404)
            self.assertEqual(self.c.post('/api/decks',json=self.state(turns=['t1'])).status_code,400)
            self.assertFalse(self.c.get('/api/series/catalog').get_json()['selection'])
    def test_io_failure(self):
        self.ask();self.path.mkdir()
        self.assertEqual(self.c.post('/api/sessions',json=self.state()).status_code,503)
        self.ask('portfolio_count')
    def test_export(self):
        r=self.ask()
        for fmt in ('csv','xlsx'):
            data=self.c.post('/api/detail',json=self.state(turn='t1',format=fmt))
            self.assertEqual(data.status_code,200)
            (OUT/('detail.'+fmt)).write_bytes(data.data)
            if fmt=='xlsx':self.assertIn(b'867.312072',ZipFile(BytesIO(data.data)).read('xl/sharedStrings.xml'))
            else:self.assertIn('867.312072',data.data.decode('utf-8-sig'))
        v=self.c.post('/api/decks/preview',json=self.state()).get_json()
        original=self.deck('before')
        self.assertEqual(self.plot(r,'slope').status_code,200)
        self.assertEqual(self.c.post('/api/decks',json=self.state(content_id=v['content_id'],client_request_id=key())).status_code,409)
        after=self.deck('after')
        def image(p):return next(s.image.blob for s in p.slides[1].shapes if hasattr(s,'image'))
        self.assertNotEqual(image(original),image(after))
        self.ask('assets_wan')
        restored=self.deck('first-unit',['t1'])
        self.assertEqual(image(restored),image(after))
        self.assertIn('单位 亿元',restored.slides[1].notes_slide.notes_text_frame.text)
    def test_long(self):
        r=self.ask('assets_yi',[],'2021Q4','2026Q3','bar')
        v=self.c.post('/api/decks/preview',json=self.state()).get_json()
        self.assertEqual(v['pages'],49);self.assertFalse(v['allowed'])
        self.ask();self.deck('small-only',['t2'])
        for n in range(7):self.ask(ids=['M%02d'%(n+7)])
        self.assertEqual(self.plot(r,'heat').status_code,200)
    def test_facet(self):
        self.ask('assets_yi',[],view='facets')
        p=self.deck('facets')
        note=p.slides[-2].notes_slide.notes_text_frame.text
        self.assertEqual(note.count('record_id'),6)
    def test_scatter(self):
        self.ask(['assets_wan','portfolio_count'],['M04','M17','M19'],'2026Q2','2026Q2','scatter')
        self.deck('large-axis')
if __name__=='__main__':unittest.main()
