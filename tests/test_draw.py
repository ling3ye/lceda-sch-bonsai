import sys
import unittest
from copy import deepcopy
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from draw import plan
from groups import read
from plan_cases import setUpModule, tearDownModule
ROOT = Path(__file__).resolve().parents[1]


class Draw(unittest.TestCase):
    def setUp(self):
        self.s=read(ROOT/'evals/drawing/single.json');self.m=read(ROOT/'evals/drawing/library.json')
    def runplan(self):return plan(self.s,self.m)
    def test_real_geometry(self):
        p=self.runplan();self.assertEqual(p,self.runplan())
        self.assertEqual(p['parts'][3]['pins'],{'2':[570,650],'1':[530,650]})
        self.assertEqual(len(p['design']['parts']),4)
        self.assertIn({'net':'N17','line':[470,650,530,650],'width':None},p['wires'])
    def test_missing_polarity(self):
        del self.s['led_polarity']
        with self.assertRaisesRegex(ValueError,'极性'):self.runplan()
    def test_swapped_polarity(self):
        self.s['led_polarity']={'anode':'2','cathode':'1'}
        with self.assertRaises(ValueError):self.runplan()
    def test_swapped_connections(self):
        self.s['nets']['N17'][1]='D2.2';self.s['nets']['GND'][2]='D2.1'
        with self.assertRaisesRegex(ValueError,'逐脚'):self.runplan()
    def test_library_polarity(self):
        self.m['HX_R_002(RED)']['geometry']['pins'][0]['pinName']='A'
        with self.assertRaisesRegex(ValueError,'库极性'):self.runplan()
    def test_incomplete_table(self):
        self.s['nets']['VCC'].remove('C3.1')
        with self.assertRaises(ValueError):self.runplan()
    def test_occupied(self):
        for d in [{'refs':['R7'],'nets':[]},{'refs':[],'nets':['N17']}]:
            with self.assertRaisesRegex(ValueError,'目标工程重名'):plan(self.s,self.m,d)
    def test_duplicate_ref(self):
        self.s['channels'][0]['led']='R7'
        with self.assertRaisesRegex(ValueError,'位号重名'):self.runplan()
    def test_unknown_input(self):
        self.s['input']=''
        with self.assertRaisesRegex(ValueError,'输入'):self.runplan()
    def test_width_evidence(self):
        self.s['widths']={'N17':{'level':2}}
        with self.assertRaisesRegex(ValueError,'线宽'):self.runplan()
        self.s['widths']['N17'].update(source='fixture display convention',version='1')
        self.assertEqual([w['width'] for w in self.runplan()['wires'] if w['net']=='N17'],[2])
    def test_topology_exception(self):
        self.s['channels'][0]['extra']='unknown'
        with self.assertRaisesRegex(ValueError,'拓扑例外'):self.runplan()

    def test_body_blocks_route(self):
        self.m['HX_R_002(RED)']['geometry']['bodyBBox']['minX']=-100
        self.m['HX_R_002(RED)']['geometry']['bodyBBox']['minY']=-20
        with self.assertRaisesRegex(ValueError,'符号本体'):self.runplan()
    def test_private_net_name_missing(self):
        self.s['channels'][0]['mid']=''
        with self.assertRaisesRegex(ValueError,'网络名'):self.runplan()

if __name__=='__main__':unittest.main()
