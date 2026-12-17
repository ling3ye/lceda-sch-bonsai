import sys
import unittest
from copy import deepcopy
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'));sys.path.insert(0,str(ROOT/'evals/paging'))
from paging import preview,trace,compare_project
from fixtures import fixtures

class Paging(unittest.TestCase):
    def setUp(self):self.b,self.r,self.a=fixtures()
    def test_manifest(self):
        p=preview(self.b,self.r);self.assertIn('未执行',p['status']);self.assertEqual(len(p['objects']),6)
        self.assertEqual([q['direction'] for q in p['ports']],['OUT','IN']);self.assertEqual(p['unchanged'],['c1'])
    def test_bidirectional(self):
        t=trace(self.a,self.r['signal']);self.assertEqual(t['forward'],['J1.1','R7.1']);self.assertEqual(t['reverse'],['R7.1','J1.1']);self.assertEqual(t['evidence_level'],'simulation')
    def test_missing_port(self):
        self.a['pages']['P2']['ports']=[]
        with self.assertRaisesRegex(ValueError,'缺端口'):trace(self.a,self.r['signal'])
    def test_scoped_port(self):
        self.a['pages']['P2']['ports'][0]['scope']='other'
        with self.assertRaisesRegex(ValueError,'同名异域'):trace(self.a,self.r['signal'])
    def test_scoped_pin(self):
        self.a['pages']['P2']['parts']['R7']['pins']['1']['scope']='other'
        with self.assertRaisesRegex(ValueError,'分区'):trace(self.a,self.r['signal'])
    def test_missing_page(self):
        del self.a['pages']['P2']
        with self.assertRaisesRegex(ValueError,'缺页'):trace(self.a,self.r['signal'])
    def test_reverse_direction(self):
        self.a['pages']['P2']['ports'][0]['direction']='OUT'
        with self.assertRaisesRegex(ValueError,'方向'):trace(self.a,self.r['signal'])
    def test_no_physical_wire(self):
        self.a['pages']['P2']['ports'][0]['wire_verified']=False
        with self.assertRaisesRegex(ValueError,'真实线端'):trace(self.a,self.r['signal'])
    def test_missing_semantics(self):
        del self.a['semantics']
        with self.assertRaisesRegex(ValueError,'语义未验证'):trace(self.a,self.r['signal'])
    def test_module_object_missing(self):
        self.r['objects'].remove('text')
        with self.assertRaisesRegex(ValueError,'对象遗漏'):preview(self.b,self.r)
    def test_module_locked(self):
        self.b['pages']['P1']['objects']['c2']['locked']=True
        with self.assertRaisesRegex(ValueError,'锁定'):preview(self.b,self.r)
    def test_extra_signal(self):
        self.b['nets'][2]['role']='signal'
        with self.assertRaisesRegex(ValueError,'恰好一条'):preview(self.b,self.r)
    def test_global_without_evidence(self):
        self.b['nets'][2]['global_verified']=False
        with self.assertRaisesRegex(ValueError,'共享轨'):preview(self.b,self.r)
    def test_compare_expected_pages(self):
        v=compare_project(self.b,self.a,self.r);self.assertEqual(v['outside_changes'],0);self.assertEqual(len(v['expected_page_changes']),4)
    def test_identity_loss(self):
        del self.a['pages']['P2']['objects']['c2']
        with self.assertRaisesRegex(ValueError,'身份丢失'):compare_project(self.b,self.a,self.r)
    def test_outside_changed(self):
        self.a['pages']['P1']['objects']['c1']['x']=900
        with self.assertRaisesRegex(ValueError,'范围外'):compare_project(self.b,self.a,self.r)
    def test_attribute_changed(self):
        self.a['pages']['P2']['parts']['R7']['value']='2k'
        with self.assertRaisesRegex(ValueError,'器件属性'):compare_project(self.b,self.a,self.r)

    def test_missing_port_primitive(self):
        del self.a['pages']['P2']['objects']['portP2']
        with self.assertRaisesRegex(ValueError,'图元缺失'):trace(self.a,self.r['signal'])


    def test_other_project(self):
        self.a['project']='other'
        with self.assertRaisesRegex(ValueError,'工程'):compare_project(self.b,self.a,self.r)

    def test_evidence_upgrade(self):
        self.a['evidence_level']='client-readback'
        with self.assertRaisesRegex(ValueError,'证据'):compare_project(self.b,self.a,self.r)

    def test_different_source_page(self):
        self.b['pages']['P1']['uuid']='original'
        self.a['pages']['P1']['uuid']='other'
        with self.assertRaisesRegex(ValueError,'源页'):compare_project(self.b,self.a,self.r)

    def test_compare_rechecks_scope_of_request(self):
        self.r['signal']['scope']='other'
        with self.assertRaisesRegex(ValueError,'跨页信号'):compare_project(self.b,self.a,self.r)

    def test_extra_object(self):
        self.a['pages']['P2']['objects']['extra']=dict(kind='Wire',owner='indicator')
        with self.assertRaisesRegex(ValueError,'新增对象'):compare_project(self.b,self.a,self.r)

    def test_client_port_drift(self):
        self.a['evidence_level']=self.b['evidence_level']='client-readback'
        self.a['pages']['P1']['ports'][0]['at']=[100,100]
        self.a['pages']['P2']['ports'][0]['at']=[210,100]
        with self.assertRaisesRegex(ValueError,'落点'):compare_project(self.b,self.a,self.r)

if __name__=='__main__':unittest.main()
