import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import eda


def record(kind, key, **props):
    return json.dumps(dict(type=kind,id=key))+'||'+json.dumps(props)+'|\n'


class Transfer(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name).resolve()
        path = self.folder/'SchBeauty-Stage4-Test.eprj3'
        path.touch()
        self.targets = [dict(page=p,name=p) for p in ('P1','P2')]
        self.reg = dict(path=str(path),target=self.targets[0],created_for_test=True)
        self.pages = self.folder/'sch/Schematic1'
        self.pages.mkdir(parents=True)
        self.src = self.pages/'P1.esch2'
        self.dst = self.pages/'P2.esch2'
        self.src.write_text(record('DOCHEAD','a',docType='SCH_PAGE',uuid='P1')+
                            record('COMPONENT','jack')+record('COMPONENT','led')+
                            record('ATTR','uid',parentId='led',value='gge3')+
                            record('WIRE','stub')+record('ATTR','label',parentId='stub')+
                            record('LINE','seg',lineGroup='stub').rstrip('|\n'))
        self.dst.write_text(record('DOCHEAD','b',docType='SCH_PAGE',uuid='P2')+
                            record('COMPONENT','sheet').rstrip('|\n'))
        self.original = [p.read_bytes() for p in (self.src,self.dst)]

    def move(self, validation=(True,True), sessions=()):
        with patch.object(eda,'validate_sheet',side_effect=validation),patch.object(eda,'sessions',return_value=sessions):
            eda.transfer_records(self.reg,self.targets,['led','stub'],self.folder,self.original[0])

    def test_attachment_closure_and_final_delimiter(self):
        self.move()
        def ids(p):
            return [json.loads(l.split('||')[0])['id'] for l in p.read_text().splitlines()]
        self.assertEqual(ids(self.src),['a','jack'])
        self.assertEqual(ids(self.dst),['b','sheet','led','uid','stub','label','seg'])
        self.assertIn('gge3',self.dst.read_text())

    def test_second_page_validation_failure(self):
        with self.assertRaisesRegex(ValueError,'invalid'):
            self.move((True,ValueError('invalid')))
        self.assertEqual(self.original,[p.read_bytes() for p in (self.src,self.dst)])

    def test_concurrent_open(self):
        with self.assertRaisesRegex(ValueError,'会话'):
            self.move(sessions=[dict(path=self.reg['path'])])
        self.assertEqual(self.original,[p.read_bytes() for p in (self.src,self.dst)])

    def test_stale_same_electrical_baseline(self):
        self.src.write_bytes(self.original[0]+b'\n')
        with self.assertRaisesRegex(ValueError,'源页已变化'):
            self.move()

    def test_locked_child(self):
        self.src.write_text(self.src.read_text().replace('"lineGroup":','"locked":true,"lineGroup":'))
        self.original[0]=self.src.read_bytes()
        with self.assertRaisesRegex(ValueError,'锁定'):
            self.move()


if __name__=='__main__':
    unittest.main()
