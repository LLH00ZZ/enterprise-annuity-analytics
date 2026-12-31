from .panel import *
from materials import snapshot,Journal
from planning.contracts import Invalid
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import unittest
class Materials(unittest.TestCase):
    def setUp(self):
        self.app,_=application(ad.configured(False),False,planner_strategy='v3')
        self.core=self.app.extensions['planning'];self.sid=key();self.client=self.app.test_client()
        self.addCleanup(self.core.close)
    def post(self,n,i=1):
        return self.client.post('/api/series',json=query(['assets_yi'],['M%02d'%i],session_id=self.sid,expected_revision=n))
    def snap(self,n):return snapshot(self.core,self.sid,n)
    def test_eight(self):
        for i in range(8):self.assertEqual(self.post(i,i+1).status_code,200)
        m=self.core.store.sessions[self.sid]
        self.assertEqual(len(m.snapshots),3)
        for v in m.snapshots.values():v['until']-=650
        self.assertFalse(m.read(m.focus));self.assertEqual(len(self.snap(8)['items']),8)
        m.until=0
        with self.assertRaises(Invalid):self.snap(8)
    def test_race(self):
        # Simulate two tabs of the same authenticated browser, not two new owners.
        self.client.set_cookie('annuity_session',key()+key(),path='/api')
        with ThreadPoolExecutor(2) as pool:codes=list(pool.map(lambda i:self.post(0,i).status_code,[1,2]))
        self.assertEqual(sorted(codes),[200,409])
        self.assertEqual(len(self.snap(1)['items']),1)
    def test_repeat(self):
        self.post(0);self.post(1)
        self.assertEqual(len(self.snap(2)['items']),1)
        with self.assertRaises(Invalid):self.snap(1)
    def test_immutability(self):
        self.post(0);a=self.snap(1)
        a['items'][0]['actors'].clear()
        self.assertTrue(self.snap(1)['items'][0]['actors'])
        self.post(1,2);self.assertEqual(len(a['items']),1)
    def test_limits(self):
        with patch.object(Journal,'limit',2):
            for i in range(3):self.post(i,i+1)
            self.assertEqual(self.snap(3)['summary']['skipped']['t1'],'超过保留上限')
    def test_reset_version(self):
        self.post(0)
        with patch.object(self.core,'signature',return_value='next'):
            with self.assertRaises(Invalid):self.snap(1)
        self.core.ask('清空会话',self.sid)
        with self.assertRaises(Invalid):self.snap(2)
    def test_failed(self):
        with patch.object(Journal,'capture',side_effect=OSError):
            r=self.post(0).get_json()
            self.assertEqual(r['status'],'ok');self.assertIn('无法加入导出',str(r['warnings']))
        with self.assertRaises(Invalid):self.snap(1)
    def test_cross(self):
        self.post(0)
        with self.assertRaises(Invalid):snapshot(self.core,key(),1)
        m=self.core.store.sessions[self.sid].materials
        self.assertFalse(m.attach('no',dict(analysis_status='ready',data_version=m.version)))
