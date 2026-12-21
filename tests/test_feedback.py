import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'scripts'))
from check_feedback import check, read


class Feedback(unittest.TestCase):
    def setUp(self):
        self.channel = read(ROOT/'evals/drawing/axp-feedback.json')[0]
        self.drawing = dict(t=[dict(x=565,y=621,content='VIN1 = VSYS'),
                               dict(x=720,y=615,content='AXP_DC1 → FB1 (U1.21) 反馈采样')],
                            w=[dict(net='AXP_DC1',line=[890,600,720,600])])
        self.nets = {'nets':{'VSYS':['U1.23','C7.1'],'AXP_DC1':['L1.2','U1.21']}}

    def issues(self):
        return check([self.channel],self.drawing,self.nets)

    def test_separate(self):
        self.assertEqual(self.issues(), [])

    def test_old_annotation(self):
        self.drawing['t']=[dict(x=738,y=617,content='VIN1 / FB1 ← DC1')]
        self.assertTrue(any('混写' in msg for msg in self.issues()))

    def test_wrong_channel_or_pin(self):
        self.drawing['t'][1]['y']=525
        self.assertTrue(self.issues())
        self.drawing['t'][1].update(y=615,content='AXP_DC1 → FB1 (U1.26) 反馈采样')
        self.assertTrue(self.issues())

    def test_missing_or_duplicate(self):
        self.drawing['t'].append(self.drawing['t'][1])
        self.assertTrue(self.issues())
        del self.drawing['t'][1:]
        self.assertTrue(self.issues())

    def test_invented_net_or_missing_branch(self):
        self.drawing['w'][0]['net']='AXP_FB1'
        self.assertTrue(self.issues())
        self.drawing['w']=[]
        self.assertTrue(self.issues())

    def test_feedback_across_resistor(self):
        self.nets['nets'].update(AXP_DC1=['L1.2','R2.2'],AXP_FB1=['R2.1','U1.21'])
        self.assertTrue(self.issues())
        self.channel['feedback'].update(net='AXP_FB1',peer='R2.1')
        self.drawing['t'][1]['content']='AXP_FB1 → FB1 (U1.21) 反馈采样'
        self.drawing['w'][0]['net']='AXP_FB1'
        self.assertEqual(self.issues(), [])


if __name__ == "__main__":
    unittest.main()
