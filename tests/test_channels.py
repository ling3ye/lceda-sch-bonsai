import sys
import unittest
from plan_cases import setUpModule, tearDownModule
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from draw import plan, check_lines, line_union
from groups import read
ROOT=Path(__file__).resolve().parents[1]

class Channels(unittest.TestCase):
    def setUp(self):
        self.s=read(ROOT/'evals/drawing/eight.json');self.m=read(ROOT/'evals/drawing/library.json')
    def test_eight_distinct(self):
        p=plan(self.s,self.m)
        self.assertEqual(len(p['parts']),18);self.assertEqual(len(p['design']['nets']),10)
        self.assertEqual(len({c['mid'] for c in p['channels']}),8)
        for c in p['channels']:
            self.assertEqual(set(p['design']['nets'][c['mid']]['pins']),{c['resistor']+'.2',c['led']+'.1'})
    def test_exception_library_and_value(self):
        p=plan(self.s,self.m);r=[r for r in p['parts'] if r['ref']=='R12'][0]
        self.assertEqual(r['value'],'2kΩ');self.assertEqual(r['device']['name'],'0603WAF2001T5E')
        del self.s['channels'][5]['resistor_library']
        with self.assertRaisesRegex(ValueError,'参数与库'):plan(self.s,self.m)
    def test_reused_midpoint(self):
        self.s['channels'][5]['mid']=self.s['channels'][1]['mid']
        with self.assertRaisesRegex(ValueError,'私网重名'):plan(self.s,self.m)
    def test_extra_endpoint(self):
        self.s['nets']['N17'].append('R8.2')
        with self.assertRaisesRegex(ValueError,'逐脚'):plan(self.s,self.m)
    def test_empty_or_nine(self):
        for channels in [[],self.s['channels']+[self.s['channels'][0]]]:
            self.s['channels']=channels
            with self.assertRaisesRegex(ValueError,'1～8'):plan(self.s,self.m)
    def test_wire_passes_foreign_pin(self):
        with self.assertRaisesRegex(ValueError,'其他网络引脚'):
            check_lines([dict(net='A',line=[0,0,0,20])],{'J1.1':[0,0],'J1.2':[0,10]},{'A':['J1.1'],'B':['J1.2']})
    def test_disconnected_real_wires(self):
        with self.assertRaisesRegex(ValueError,'不连通'):
            check_lines([dict(net='A',line=[0,0,10,0]),dict(net='A',line=[20,0,30,0])],{'R1.1':[0,0],'R2.1':[30,0]},{'A':['R1.1','R2.1']})
    def test_endpoint_short(self):
        with self.assertRaisesRegex(ValueError,'线端相交'):
            check_lines([dict(net='A',line=[0,0,20,0]),dict(net='B',line=[10,0,10,10])],{'R1.1':[0,0],'R2.1':[10,10]},{'A':['R1.1'],'B':['R2.1']})

    def test_geometry_union_split_and_reverse(self):
        a=[dict(net='A',line=[0,0,30,0])]
        b=[dict(net='A',line=[30,0,10,0]),dict(net='A',line=[0,0,10,0])]
        self.assertEqual(line_union(a),line_union(b))
        b.append(dict(net='A',line=[30,0,40,0]))
        self.assertNotEqual(line_union(a),line_union(b))
    def test_compact_rails(self):
        p=plan(read(ROOT/'evals/drawing/single.json'),self.m)
        self.assertEqual(p['flags'][-1][-1],610)
        self.assertEqual(p['parts'][0]['pins']['1'],[220,685])
        self.assertEqual(p['parts'][0]['pins']['2'],[220,675])

if __name__=='__main__':unittest.main()
