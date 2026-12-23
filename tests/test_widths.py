import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from plan_cases import setUpModule, tearDownModule
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import widths
import review
from build import build
from draw import plan, svg
from groups import read


class Widths(unittest.TestCase):
    def setUp(self):
        data = ROOT/'evals/drawing'
        self.spec = read(data/'single-widths.json')
        self.library = read(data/'library.json')
        self.p = plan(self.spec,self.library)
        self.review, _ = review.evaluate(self.spec, self.library, self.p, read(data/'single-requirements.json'))
        self.w = self.p['widthPlan']
        g = self.p['legend']
        self.objects = [
            dict(kind='Text',X=x,Y=y,Content=s,FontSize=h) for x,y,s,h in g['texts']
        ] + [
            dict(kind='Rectangle',TopLeftX=x,TopLeftY=y,Width=w,Height=h,
                 LineWidth=1,FillStyle='Solid',FillColor='#17665D') for x,y,w,h in g['bars']
        ]
        self.after = dict(segments=deepcopy(self.w['segments']), objects=self.objects)

    def test_missing_ground_blocks_before_client(self):
        del self.spec['widths']['GND']
        with patch('build._build') as write, self.assertRaisesRegex(ValueError,'禁止新绘'):
            build(self.spec,self.library,'ignored',Path('unused'))
        write.assert_not_called()

    def test_missing_legend_api_blocks_before_open(self):
        for missing in ('Text', 'Rectangle'):
            with self.subTest(missing=missing), patch('build.eda') as client:
                client.has_api.side_effect = lambda kind, op: kind != 'SCH_Primitive' + missing
                with self.assertRaisesRegex(ValueError, '缺图例'):
                    build(self.spec, self.library, 'SchBeauty-Stage4-Offline', Path('unused'), review=self.review)
                client.query.assert_not_called()

    @patch('build.eda')
    @patch('build.collect')
    def test_build_sends_plan_and_rejects_shifted_legend(self, collect, client):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            name = 'SchBeauty-Stage4-Offline'
            path = root / name / (name + '.eprj3')
            folder = root / 'job'
            target = dict(project='demo', schematic='sch', page='p')
            row = dict(sessionId='draw', path=str(path), headless=True, origin='cli', status='alive')

            def provision(session, args):
                if args['op'] == 'probe':
                    return dict(project='demo', pages=[dict(uuid='p')])
                self.assertEqual(args, dict(op='setup', project='demo', fresh=True))
                index = read(path)
                index["profile"].update(schematics={"sch": {}}, sheets={"p": {"schematic_uuid": "sch"}})
                path.write_text(json.dumps(index))
                return target

            client.authorize_build.return_value = dict(report={})
            client.provision.side_effect = provision
            client.draw.return_value = dict(created=[])
            before = dict(path=str(path), target=target, objects={})
            self.objects[0]['X'] += 1
            after = dict(before, objects={str(i): obj for i, obj in enumerate(self.objects)})
            collect.side_effect = [before, after]
            with patch('guard.authorized'), patch('edit_session.eda.query', side_effect=[[], row, [row], [row], [row], {}]) as query, \
                    self.assertRaisesRegex(ValueError, '移位'):
                build(self.spec, self.library, name, folder, review=self.review, project_dir=path.parent)
            self.assertEqual(query.call_args_list[1].args[0], ['open', '--path', str(path), '--headless', 'true'])
            client.draw.assert_called_once()
            session, payload = client.draw.call_args.args
            self.assertEqual((session, payload['target']), ('draw', target))
            self.assertEqual(payload['action']['plan'], self.p)
            self.assertFalse(read(folder / 'incomplete.json')['complete'])
            self.assertFalse((folder / 'result.json').exists())
            self.assertEqual(query.call_args.args[0], ['session','close','--session','draw','--destroy'])

    def test_full_legend_and_report(self):
        self.assertIn('10 级',widths.audit(self.w,self.after))
        self.assertIn('线宽图例',svg(self.p))
        self.assertIn('待核',widths.report(self.w))
        self.assertEqual(len(self.w['segments']),len(self.p['wires']))

    def test_missing_or_repeated_legend(self):
        self.objects.pop()
        with self.assertRaisesRegex(ValueError,'示意'):
            widths.audit(self.w,self.after)
        self.objects.append(self.objects[0])
        with self.assertRaisesRegex(ValueError,'文字'):
            widths.audit(self.w,self.after)

    def test_title_block_reservation(self):
        self.w['reserved'].append([700,700,950,755])
        with self.assertRaisesRegex(ValueError,'重叠'):
            widths.legend(self.w)

    def test_readback_missing_level_or_segment(self):
        self.after['segments'][0]['level']=None
        with self.assertRaisesRegex(ValueError,'覆盖'):
            widths.audit(self.w,self.after)
        del self.after['segments'][0]
        with self.assertRaisesRegex(ValueError,'覆盖'):
            widths.audit(self.w,self.after)

    def test_partial_width_override_requires_separate_role(self):
        s=self.w['segments'][0]
        s['level']=3
        with self.assertRaisesRegex(ValueError,'不一致'):
            widths.validate(self.w)
        s['role']='独立支路'
        widths.validate(self.w)

    def test_reference_is_not_minimum(self):
        s=self.w['segments'][0]
        s['verified_min_mm']=.15
        with self.assertRaisesRegex(ValueError,'参考目标'):
            widths.validate(self.w)
        s['state']='已验证'
        with self.assertRaisesRegex(ValueError,'验证条件'):
            widths.validate(self.w)

    def test_group_width_cannot_mask_mixed_segments(self):
        with TemporaryDirectory() as tmp:
            f=Path(tmp)/'w.svg'
            f.write_text('<svg><polyline c_partid="wire" data-group-id="a" id="x" points="0 0 10 0" style="stroke-width:8;"/>'
                         '<polyline c_partid="wire" data-group-id="a" id="y" points="10 0 10 -20" style="stroke-width:1;"/></svg>')
            c=dict(w=[dict(primitiveId='a',net='DC1',lineWidth=8,line=[0,0,10,0,10,0,10,20])],t=[],r=[])
            rows=widths.rendered(c,f)['segments']
            self.assertEqual([r['level'] for r in rows],[8,1])
            self.assertEqual(rows[1]['line'],[10,0,10,20])


if __name__ == "__main__":
    unittest.main()
