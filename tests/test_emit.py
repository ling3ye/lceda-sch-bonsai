import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from emit import drawing, preview, unchanged, execute, read


class Emit(unittest.TestCase):
    def setUp(self):
        self.raw, self.plan = [
            read(ROOT / "evals/layout" / (s + ".json")) for s in ("objects", "groups")
        ]

    def test_frame(self):
        a = preview(self.raw, self.plan, "indicator", "frame")
        self.assertEqual(a["frame"], [502, 360, 820.5, 608])
        self.assertEqual(a["at"], [522, 588])

    def test_manual(self):
        self.raw["objects"]["p309"]["box"] = [501, 300, 530, 600]
        with self.assertRaisesRegex(ValueError, "碰撞"):
            preview(self.raw, self.plan, "indicator", "frame")

    def test_save_time(self):
        sheet = dict(ComponentType="sheet", OtherProperty={"@Update Time": "now"})
        old, _ = drawing({"s": sheet})
        sheet["OtherProperty"]["@Update Time"] = "later"
        unchanged(old, drawing({"s": sheet})[0], [])
        sheet["OtherProperty"]["Name"] = "changed"
        with self.assertRaisesRegex(ValueError, "Name"):
            unchanged(old, drawing({"s": sheet})[0], [])

    @patch("emit.isolated")
    @patch("emit.collect")
    @patch("emit.verified")
    @patch("emit.compare", return_value={"accept": True})
    @patch("emit.eda.layout", side_effect=ValueError("标题失败"))
    def test_quarantine(self, write, compare, verify, collect, isolate):
        self.raw.update(path="copy", pages=["P1"], library={}, netlist={})
        collect.return_value = self.raw
        with tempfile.TemporaryDirectory() as d:
            folder = Path(d) / "job"
            with self.assertRaisesRegex(ValueError, "标题失败"):
                execute("s", self.raw, {}, {}, {}, folder)
            self.assertFalse(read(folder / "incomplete.json")["complete"])
            with self.assertRaisesRegex(ValueError, "隔离"):
                execute("s", self.raw, {}, {}, {}, folder)
            write.assert_called_once()


class Translation(unittest.TestCase):
    def setUp(self):
        self.raw, self.plan, self.spec = [
            read(ROOT / "evals/layout" / (k + ".json")) for k in ("page", "module", "design")
        ]
        self.o = self.raw["objects"]
        self.g = self.plan["groups"][1]

    def move(self):
        return preview(self.raw, self.plan, "indicator", "move", delta=[20, 0])

    def test_move(self):
        action = self.move()
        self.assertEqual(
            {self.o[k]["kind"] for k in action["changes"]},
            {"Component", "Text", "Attribute", "Wire", "Rectangle"},
        )
        self.assertEqual(sum(p.get("net") == "N17" for p in action["changes"].values()), 2)
        self.assertTrue(all(self.o[k].get("Designator") != "J1" for k in action["keys"]))

    def test_shared(self):
        self.plan["groups"][0]["members"].append("R7")
        with self.assertRaisesRegex(ValueError, "共享"):
            self.move()

    def test_locked(self):
        self.plan["locks"] = [self.g["include"][0]]
        with self.assertRaisesRegex(ValueError, "锁定"):
            self.move()

    def test_anchor(self):
        next(r for r in self.o.values() if r.get("Designator") == "R7")["pins"][0]["x"] = None
        with self.assertRaisesRegex(ValueError, "坐标"):
            self.move()

    def test_crossing(self):
        self.o["bridge"] = dict(
            kind="Wire",
            PrimitiveId="bridge",
            Net="VCC",
            Line=[360, 490, 530, 490],
            box=[359.5, 489.5, 530.5, 490.5],
        )
        self.plan["outside"].append("bridge")
        with self.assertRaisesRegex(ValueError, "跨边界实线.*bridge"):
            self.move()

    def test_hit(self):
        with self.assertRaisesRegex(ValueError, "碰撞"):
            preview(self.raw, self.plan, "indicator", "move", delta=[100, 0])

    def test_wrong_name(self):
        from evidence import verified

        verified(self.raw, self.spec)
        self.raw["pads"] = self.raw["pads"].replace("N17", "$1N7")
        with self.assertRaisesRegex(ValueError, "网络范围"):
            verified(self.raw, self.spec)

    def test_outside(self):
        with self.assertRaisesRegex(ValueError, "J1"):
            unchanged({"J1": {"X": 1}}, {"J1": {"X": 2}}, ["R7"])

    def test_reframing(self):
        with self.assertRaisesRegex(ValueError, "已有框"):
            preview(self.raw, self.plan, "indicator", "frame")

    def test_wrong_library(self):
        from evidence import verified

        self.raw["library"]["D2"].pop()
        with self.assertRaisesRegex(ValueError, "引脚"):
            verified(self.raw, self.spec)

    def test_stale(self):
        from copy import deepcopy

        other = deepcopy(self.raw)
        other["objects"]["p1"]["X"] += 1
        with (
            patch("emit.isolated"),
            patch("emit.collect", return_value=other),
            patch("emit.eda.layout") as write,
        ):
            with self.assertRaisesRegex(ValueError, "过期"):
                execute("s", self.raw, {}, self.spec, self.move(), Path("unused-test-folder"))
            write.assert_not_called()

    def test_original_uuid(self):
        from emit import isolated

        with tempfile.TemporaryDirectory() as path:
            entry = Path(path).resolve() / "test.eprj3"
            entry.touch()
            raw = dict(path=str(entry), target=dict(project="p"))
            with self.assertRaisesRegex(ValueError, "独立测试身份"):
                isolated("s", raw, dict(**raw, created_for_test=True, original_project="p"))

    @patch("emit.eda.query")
    def test_user_window(self, query):
        from emit import isolated

        with tempfile.TemporaryDirectory() as path:
            entry = Path(path).resolve() / "test.eprj3"
            entry.touch()
            raw = dict(path=str(entry), target=dict(project="p"))
            query.return_value = [
                dict(sessionId="s", status="alive", origin="user", headless=False, path=str(entry))
            ]
            with self.assertRaisesRegex(ValueError, "独占"):
                isolated("s", raw, dict(**raw, created_for_test=True, original_project="original"))

    def test_wrong_shift(self):
        from copy import deepcopy
        from emit import audit
        from translate import translated

        action = self.move()
        after = deepcopy(self.raw)
        for k in action["keys"]:
            after["objects"][k] = translated(self.o[k], [20, 0])
        self.assertTrue(
            audit(self.raw, after, self.spec, action, {"created": []})["comparison"]["accept"]
        )
        k = next(k for k in action["keys"] if self.o[k]["kind"] == "Text")
        after["objects"][k] = self.o[k]
        with self.assertRaisesRegex(ValueError, k):
            audit(self.raw, after, self.spec, action, {"created": []})


if __name__ == "__main__":
    unittest.main()
