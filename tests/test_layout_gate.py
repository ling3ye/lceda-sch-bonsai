"""Offline tests for the real four-page failure and the supported write paths."""

import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from plan_cases import setUpModule, tearDownModule
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "evals")]

import acceptance
import axp_linear
import build
import draw
import eda
import emit
import lint
import review
import schematic
from groups import read
from measure import FIELDS


def fixture(name):
    return read(ROOT / "evals" / (name + ".json"))


class LinearRegression(unittest.TestCase):
    def test_four_pages(self):
        pages = read(axp_linear.FIXTURE)
        result = axp_linear.diagnose(pages)
        self.assertEqual(result["counts"], dict(pages=4, parts=53, wires=199, labels=199,
                                                segments=215, defaultWidths=215))
        self.assertEqual([row[1] for row in result["localGaps"]],
                         ["VREF", "DCDC1", "DCDC2", "DCDC3", "DCDC4", "DCDC5"])
        self.assertEqual(len(result["overlaps"]), 14)
        self.assertEqual([n for page, n, *_ in result["overlaps"] if page.startswith("02")],
                         ["PWROK_KEY", "PWRON_KEY"])
        # A real path removes just one finding, with externally visible names unchanged.
        pages["03_Measurement"]["wires"].append(dict(
            labels=[["DCDC1", 295, 180]],
            lines=[[295, 180, 380, 180, 2], [380, 180, 380, 200, 2]]))
        self.assertEqual(len(axp_linear.diagnose(pages)["localGaps"]), 5)

    def test_readback_duplicate_cannot_hide_in_union(self):
        p = draw.plan(fixture("drawing/axp2101"), fixture("drawing/axp-library"))
        raw = fixture("drawing/axp-readback")
        w = next(r for r in raw["objects"].values() if r["kind"] == "Wire")
        w["Line"] += w["Line"][2:4] + w["Line"][:2]
        with self.assertRaisesRegex(ValueError, "重复或部分重叠"):
            draw.audit(raw, p)

    def test_gap_even_with_one_label_per_side(self):
        p = draw.plan(fixture("drawing/axp2101"), fixture("drawing/axp-library"))
        w = next(w for w in p["wires"] if w["role"] == "output" and len(w["line"]) == 6)
        x, y, tap, _, end, _ = w["line"]
        w["line"] = [x, y, tap, y]
        p["wires"].append(dict(w, line=[tap + 20, y, end, y]))
        p["appearance"]["names"].append([w["net"], tap + 20, y])
        with self.assertRaisesRegex(ValueError, "块内支路必须实线连接"):
            acceptance.ready(p)

    def test_auto_select_without_prompt(self):
        raw, plan, design = [fixture("layout/" + f) for f in ("page", "module", "design")]
        del plan["mode"]
        result = lint.preflight(raw, plan, design)
        self.assertFalse(result["issues"])
        self.assertEqual(result["scope"], "移动预演通过")
        self.assertEqual(set(result["selection"]["candidates"]), {"rows", "bands", "masonry"})
        self.assertEqual(result, lint.preflight(raw, dict(plan, mode="auto"), design))
        plan["area"] = [60, 160, 70, 170]
        failed = lint.preflight(raw, plan, design)
        self.assertFalse(failed["selection"]["feasible"])
        self.assertEqual(failed["order"], [])


class Gate(unittest.TestCase):
    def setUp(self):
        self.spec = fixture("drawing/single-widths")
        self.lib = fixture("drawing/library")
        self.plan = draw.plan(self.spec, self.lib)
        self.record, self.report = review.evaluate(self.spec, self.lib, self.plan,
                                                   fixture("drawing/single-requirements"))
        self.source = self.spec, self.lib, self.record
        self.args = dict(target={}, fields=FIELDS, baseline={}, action=dict(plan=self.plan))

    @patch("eda.require_hidden")
    @patch("eda._launch")
    def test_auto_move_cannot_replace_program_delta(self, launch, *_):
        raw, plan, design = [fixture("layout/" + f) for f in ("page", "module", "design")]
        plan["mode"] = "auto"
        action = emit.preview(raw, plan, "indicator", "move", delta=[20, 0])
        args = dict(target=raw["target"], baseline=raw["objects"], fields=FIELDS, action=action)
        with self.assertRaisesRegex(ValueError, "位移与自动排版不符"):
            eda.layout("s", args, source=(raw, plan, design))
        launch.assert_not_called()

    def test_reject_arbitrary_code(self):
        with patch("eda._launch") as launch:
            for option in ("--code", "--code-file", "--code-stdin"):
                with self.assertRaisesRegex(ValueError, "禁止通用 invoke"):
                    eda.query(["invoke", "--session", "s", option, "bad"])
            launch.assert_not_called()

    def test_reject_missing_or_stale_panel_before_open(self):
        with patch("build.eda") as cli:
            for record in (None, dict(self.record, layout=""), dict(self.record, blockers=["待核"]),
                           dict(self.record, inputs="old"), dict(self.record, plan="old")):
                with self.assertRaisesRegex(ValueError, "评审"):
                    build.build(self.spec, self.lib, "unused", Path("unused"), review=record)
            self.assertFalse(cli.mock_calls)

    def test_review_files(self):
        with TemporaryDirectory() as tmp:
            base = ROOT / "evals/drawing"
            out = Path(tmp) / "preview"
            spec = Path(tmp) / "design.json"
            spec.write_text(json.dumps(self.spec))
            (Path(tmp)/".bonsai").mkdir()
            (Path(tmp)/".bonsai/requirements.json").write_bytes((base / "single-requirements.json").read_bytes())
            args = ["schematic.py", "preview", str(spec),
                    str(base / "library.json"), "--out", str(out)]
            with patch.object(sys, "argv", args), patch("builtins.print"), patch("guard.Path.home", return_value=Path(tmp)):
                schematic.main()
            path = out / "review.json"
            self.assertEqual(read(path), self.record)
            review.check(self.spec, self.lib, self.plan, read(path))
            review.verify_files(path, self.record, self.report)
            (out / "preview.svg").write_text("altered")
            with self.assertRaisesRegex(ValueError, "预览已改变"):
                review.verify_files(path, self.record, self.report)

    @patch("eda.preflight")
    @patch("eda.require_hidden")
    @patch("eda._launch", return_value='{"ok":true,"value":{"created":[]}}')
    def test_dispatch(self, launch, *_):
        with self.assertRaisesRegex(ValueError, "原始设计"):
            eda.draw("s", self.args)
        with self.assertRaisesRegex(ValueError, "完整采集"):
            eda.draw("s", dict(self.args, fields={}), source=self.source)
        with self.assertRaisesRegex(ValueError, "局部排版"):
            eda.layout("s", dict(action={"op": "route"}))
        tampered = deepcopy(self.args)
        tampered["action"]["plan"]["parts"][0]["at"][0] += 10
        with self.assertRaisesRegex(ValueError, "程序排版"):
            eda.draw("s", tampered, source=self.source)
        launch.assert_not_called()
        with self.assertRaisesRegex(ValueError, "禁止直接生成"):
            eda.draw("s", self.args, source=self.source)
        with patch("guard.require_build"):
            self.assertEqual(eda.draw("s", self.args, source=self.source), {"created": []})
        launch.assert_called_once()


if __name__ == "__main__":
    unittest.main()
