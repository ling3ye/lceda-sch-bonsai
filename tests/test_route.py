import sys
import unittest
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from emit import audit, preview, read, verified


class Route(unittest.TestCase):
    def setUp(self):
        self.raw, self.plan, self.spec = [
            read(ROOT / "evals/layout" / (k + ".json")) for k in ("page", "module", "design")
        ]
        self.o = self.raw["objects"]
        self.view = verified(self.raw, self.spec)

    def route(self):
        return preview(self.raw, self.plan, "indicator", "route", net="N17", view=self.view)

    def test_real_anchors(self):
        action = self.route()
        self.assertEqual(action["line"], [610, 490, 710, 490])
        self.assertEqual(len(action["delete"]), 2)
        self.assertEqual(len(action["labels"]), 2)

    def test_third(self):
        self.view["parts"][0]["pins"]["1"]["net"] = "N17"
        with self.assertRaisesRegex(ValueError, "3 个端点"):
            self.route()

    def test_reference(self):
        self.raw["netlist"]["netClass"] = {"group": ["N17"]}
        with self.assertRaisesRegex(ValueError, "引用"):
            self.route()

    def test_branch(self):
        self.o["p18"]["Line"].extend([640, 490, 640, 470])
        with self.assertRaisesRegex(ValueError, "分支"):
            self.route()

    def test_blocked(self):
        for kind in ["Wire", "Text", "Component"]:
            r = next(
                r
                for r in self.o.values()
                if r["kind"] == kind and r.get("Net") != "N17" and r.get("ComponentType") != "sheet"
            )
            old = r["box"]
            r["box"] = [650, 480, 660, 500]
            with self.assertRaisesRegex(ValueError, "路径受阻"):
                self.route()
            r["box"] = old

    def test_auto(self):
        self.view["nets"]["N17"]["kind"] = "auto"
        with self.assertRaisesRegex(ValueError, "原网名"):
            self.route()

    def test_audit(self):
        action = self.route()
        after = deepcopy(self.raw)
        o = after["objects"]
        wire = o.pop(action["delete"][0])
        label = o.pop(action["labels"][0])
        del o[action["delete"][1]], o[action["labels"][1]]
        o["w"] = dict(wire, PrimitiveId="w", Line=action["line"], box=[609.5, 489.5, 710.5, 490.5])
        o["n"] = dict(label, PrimitiveId="n", ParentPrimitiveId="w")

        def verify():
            return audit(self.raw, after, self.spec, action, dict(created=["w"]))

        self.assertEqual(verify()["islands"]["status"], "无提示")
        o["w"]["Net"] = "renamed"
        with self.assertRaises(ValueError):
            verify()


if __name__ == "__main__":
    unittest.main()
