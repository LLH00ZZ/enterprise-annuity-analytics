from .panel import *
from .baseline import OUT
from presentation import outline,render,jobs
from unittest.mock import patch
from materials import snapshot
from planning.contracts import Invalid
from pathlib import Path
from io import BytesIO
import unittest,json,time,threading,tempfile
class Decks(unittest.TestCase):
    def setUp(self):
        self.app,_=application(ad.configured(False),False,planner_strategy='v3')
        self.core=self.app.extensions['planning'];self.c=self.app.test_client();self.sid=key()
        self.addCleanup(self.core.close)
        self.r=self.c.post('/api/series',json=query(session_id=self.sid)).get_json()
        self.params=dict(session_id=self.sid,client_request_id=key(),expected_revision=1)
    def submit(self):
        res=self.c.post('/api/decks',json=self.params)
        self.assertEqual(res.status_code,202)
        self.url='/api/decks/'+res.get_json()['job_id']
        self.ext='?session_id='+self.sid
        return self.url
    def wait(self):
        for _ in range(150):
            d=self.c.get(self.url+self.ext).get_json()
            if d['status'] in jobs.STATES:return d
            time.sleep(.12)
        self.fail('timeout')
    def test_access(self):
        other=self.app.test_client()
        self.submit()
        self.assertEqual(self.c.get(self.url).status_code,404)
        self.assertEqual(other.get(self.url+self.ext).status_code,404)
        self.assertEqual(other.delete(self.url+self.ext).status_code,404)
        self.assertEqual(other.get(self.url+'/download'+self.ext).status_code,404)
        self.assertEqual(other.post('/api/decks',json=self.params).status_code,403)
        self.assertEqual(other.post('/api/series',json=query(session_id=self.sid,expected_revision=1)).status_code,403)
    def test_template(self):
        self.assertEqual(self.submit(),self.submit())
        d=self.wait();self.assertEqual(d['status'],'ready',d);self.assertTrue(d['template'])
        file=self.c.get(self.url+'/download'+self.ext)
        ppt=render.Presentation(BytesIO(file.data))
        self.assertEqual(len(ppt.slides),5)
        self.c.post('/api/ask',json=dict(question='清空会话',session_id=self.sid))
        self.assertEqual(self.c.get(self.url+'/download'+self.ext).status_code,404)
    def test_bad(self):
        for attrs,code in [(dict(expected_revision=0),409),(dict(path='broken'),400),(dict(facts=[]),400)]:
            self.assertEqual(self.c.post('/api/decks',json=dict(self.params,**attrs)).status_code,code)
    def test_cancel(self):
        self.submit()
        self.assertEqual(self.c.delete(self.url+self.ext).get_json()['status'],'cancelled')
        self.assertEqual(self.c.get(self.url+'/download'+self.ext).status_code,409)
    def test_expire(self):
        self.submit()
        next(iter(self.core.decks.jobs.values()))['created']-=940
        self.assertEqual(self.c.get(self.url+self.ext).status_code,404)
    def test_tamper(self):
        b=snapshot(self.core,self.sid,1);b['items'][0]['charts'][0]['points'][0]['value']=123
        with self.assertRaises(Invalid):outline.make(b,False,[])
        from planning.memory import digest
        b['checksum']=digest(b['items'])
        with self.assertRaises(Invalid):outline.make(b,False,[])
    def test_fail(self):
        with patch.object(render,'verify',side_effect=ValueError) as mocked:
            self.submit()
            self.assertEqual(self.wait()['status'],'failed');self.assertEqual(mocked.call_count,2)
            self.assertEqual(self.c.get(self.url+'/download'+self.ext).status_code,409)
    def test_bad_model(self):
        b=snapshot(self.core,self.sid,1)
        with patch('planning.role_choices.ask',return_value={'choice':'fabricated'}):
            p=outline.make(b,True,[])
        self.assertEqual(len(p['pages']),3);self.assertEqual(p['pages'][0]['label'],'管理规模')
    def test_limit(self):
        self.core.decks.available=False
        self.assertEqual(self.c.post('/api/decks',json=self.params).status_code,503)
        self.assertTrue(self.r['charts'])
