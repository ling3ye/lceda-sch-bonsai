"""Exercise the real gates, without a signer, model decisions or EDA writes."""
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
FIX = ROOT / "evals/drawing"
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools")]
import composition
import draw
import electrical
import guard
import project
import schematic
import topology
from groups import read


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False))


class Fixture(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "board"
        self.folder = self.root / ".bonsai"
        self.folder.mkdir(parents=True)
        self.original = FIX / "eeprom-requirements.json"
        self.baseline = read(self.original)
        self.b = self.folder / "requirements.json"
        write(self.b, self.baseline)
        self.lib = read(FIX / "eeprom-library.json")
        result = schematic.prepare(read(FIX / "eeprom-pins.json"), self.lib, self.folder / "input")
        self.spec, self.mapping = Path(result["spec"]), Path(result["library"])
        self.data = dict(read(self.spec), confirmed=True)
        write(self.spec, self.data)
        self.out = self.folder / "preview"
        self.record = self.out / "review.json"
        self.target = self.root / "board.eprj3"
        for item in (patch.dict(os.environ, BONSAI_TASK_ID=""), patch("guard.home", return_value=self.base)):
            item.start()
            self.addCleanup(item.stop)

    def run_cli(self, cmd, **kwargs):
        options = dict(command=cmd, spec=self.spec, mapping=self.mapping, out=self.out, occupied=None,
                       review=self.record, journal=self.folder / "job", name=None, project_dir=self.root)
        return schematic.run(SimpleNamespace(**(options | kwargs)))

    def issues(self):
        return {(x["code"], x["subject"]) for x in electrical.assess(
            self.data, self.lib, self.baseline)["issues"]}

class Project(Fixture):
    def test_no_direct_calculation_or_creation(self):
        for method in (draw.plan, composition.plan, topology.recognize):
            with self.assertRaises(guard.Blocked):
                method(self.data, self.lib)
        with self.assertRaises(guard.Blocked):
            project.initialize(self.target)
        self.assertFalse(self.target.exists())
        self.assertRaises(guard.Blocked, guard.readback, {}, self.data, self.lib)
        import lint
        self.assertRaises(guard.Blocked, lint._simulate, {}, {}, None)

    def test_renaming_and_switching_ids(self):
        with patch.dict(os.environ, BONSAI_TASK_ID="original"):
            self.run_cli("preview")
        moved = self.spec.rename(self.folder / "renamed.json")
        for task in ("new-id", ""):
            with patch.dict(os.environ, BONSAI_TASK_ID=task), self.assertRaisesRegex(guard.Blocked, "输入未变化"):
                self.run_cli("preview", spec=moved)
        self.assertEqual(guard.status(moved)["attempts"], {"preview": 1})

    def test_no_requirements_no_receipt(self):
        self.b.unlink()
        result = self.run_cli("preview")
        self.assertFalse(result["buildable"])
        self.assertFalse((self.out / "request.json").exists())
        self.assertTrue((self.out / "preview.svg").exists())
        self.assertRaises(guard.Blocked, self.run_cli, "build")

    def test_frozen_evidence(self):
        self.run_cli("recognize")
        write(self.b, dict(self.baseline, testpoints=[]))
        with self.assertRaisesRegex(guard.Blocked, "独立需求已变化"):
            self.run_cli("preview")

    def test_independent_testpoints_and_supplies(self):
        self.assertFalse(self.issues())
        self.data["requirements"] = {"testpoints":[]}
        self.data["parts"]["TP2"]["dnp"] = True
        self.data["parts"]["C1"]["dnp"] = True
        self.baseline["voltage_V"] = {"VCC":5}
        self.assertTrue({("testpoints","MEM_SCL"), ("local-bypass","U7.8"),
                         ("rated_V","C1"), ("dnp","装配")} <= self.issues())

    def test_shared_input_cannot_reuse_cap(self):
        self.data["parts"]["U8"] = self.data["parts"]["U7"]
        self.data["nets"]["VCC"].append("U8.8")
        self.data["decoupling"] = {"C1":"U7.8"}
        self.assertIn(("local-bypass","U8.8"), self.issues())
        self.assertNotIn(("local-bypass","U7.8"), self.issues())

    def test_unreviewed_and_missing_connections(self):
        del self.baseline["connections"]["U7.5"]
        del self.baseline["parts"]["R1"]
        self.baseline["connections"]["U7.6"] = "GND"
        self.assertTrue({("unreviewed-part","R1"),("unreviewed-pin","U7.5"),
                         ("connection","U7.6")} <= self.issues())
        self.baseline["bypass"]["U7.8"]["min_uF"] = -1
        self.assertRaisesRegex(ValueError, "去耦", self.issues)

    def test_coil_limits_are_part_specific(self):
        self.data["parts"]["L9"] = dict(kind="inductor",value="1µH",library="chosen")
        self.lib["chosen"] = dict(device=dict(otherProperty={"Supplier Part":"C123", "Value":"1000nH"}))
        self.baseline["parts"]["L9"] = "inductor"
        self.baseline["values"]["L9"] = "0.001mH"
        self.assertIn(("inductor-limit","L9"), self.issues())
        self.baseline["inductors"] = dict(L9=dict(maxDcr_mOhm=45,load_A=2,margin_pct=20))
        rated = dict(source="bench fixture", dcrMax_mOhm=50, isat_A=2.3, irms_A=1.5)
        self.baseline["ratings"] = {"C123":rated}
        self.assertEqual(self.issues(), {(k,"L9") for k in ["dcrMax_mOhm", "isat_A", "irms_A"]})
        rated.update(dcrMax_mOhm=45, isat_A=2.4, irms_A=2)
        self.assertFalse(self.issues())
        self.lib["chosen"]["device"]["otherProperty"]["Supplier Part"] = "C456"
        self.assertIn(("isat_A","L9"), self.issues())

    def test_claimed_team_is_not_approval(self):
        self.run_cli("preview")
        write(self.record, dict(read(self.record), mode="team", electrical="ok",
                                layout="ok", acceptance="ok", resolution="ok"))
        with self.assertRaisesRegex(ValueError, "程序评审报告"):
            self.run_cli("build")
        self.assertFalse(self.target.exists())


class Automatic(Fixture):
    def test_auto_uses_real_reservations_without_handwritten_approval(self):
        write(self.spec, dict(self.data, confirmed=False))
        def check(*args, **kwargs):
            record = kwargs["review"]
            self.assertEqual(record["status"], "passed")
            self.assertNotIn("mode", record)
            guard.require_build(read(self.spec), self.lib, record)
            guard.authorized(self.target)
            self.assertRaises(guard.Blocked, guard.authorized, self.root / "other.eprj3")
            return {"ok": True}

        with patch("build.build", side_effect=check) as client:
            self.assertTrue(self.run_cli("auto")["ok"])
            self.assertRaises(guard.Blocked, self.run_cli, "build")
            client.assert_called_once()
        self.assertEqual(guard.status(self.spec)["attempts"], dict(preview=1, build=1))
        for old in ("request.json", "approval.json"):
            self.assertFalse((self.out / old).exists())

    def test_finished_workspace_archives_each_design_only_once(self):
        with patch("build.build", return_value={"ok": True}):
            self.run_cli("auto")
            before = guard.status(self.spec)
            self.assertEqual(before["nextAction"], "same-design")
            previous = read(self.record)
            write(self.spec, dict(self.data, project="changed label", confirmed=False))
            self.assertEqual(guard.status(self.spec)["nextAction"], "same-design")
            write(self.spec, dict(self.data, sheets="auto",
                                  portSources={"MEM_SDA":"BI", "MEM_SCL":"J1.4"}))
            self.assertEqual(guard.status(self.spec)["nextAction"], "new-design")
            self.target.touch()
            with self.assertRaisesRegex(ValueError, "禁止覆盖"):
                self.run_cli("auto", out=None, journal=None)
            self.assertEqual(guard.status(self.spec)["revision"], before["revision"])
            self.target.unlink()
            (self.folder / "build").mkdir()
            self.run_cli("recognize")
            result = self.run_cli("auto", out=None, journal=None)
            self.assertEqual(result["run"], 2)
            self.assertEqual(Path(result["journal"]), self.folder / "runs/2/build")
            self.assertEqual(read(self.record), previous)
            self.assertTrue((self.folder / "runs/2/preview/review.json").is_file())
            status = guard.status(self.spec)
            self.assertEqual(status["state"], "finished")
            self.assertEqual(status["attempts"], {"recognize":1, "preview":1, "build":1})
            with guard.database() as db:
                row, = db.execute("SELECT payload FROM task_history WHERE job=? AND run=1",
                                  (guard.task_key(self.spec),)).fetchone()
            self.assertEqual(guard.digest(json.loads(row)), before["revision"])

    def test_legacy_completed_workspace_requires_independent_change(self):
        with patch("build.build", return_value={"ok": True}):
            self.run_cli("auto")
            with guard.database() as db:
                key = guard.task_key(self.spec)
                state = guard.load(db, key)
                state.pop("designKey")
                state["start"] = 1
                guard.save(db, key, state)
            write(self.spec, dict(self.data, sheets="auto",
                                  portSources={"MEM_SDA":"BI", "MEM_SCL":"J1.4"}))
            self.assertEqual(guard.status(self.spec)["nextAction"], "legacy-baseline-unchanged")
            write(self.b, dict(self.baseline, source="Updated revision"))
            self.assertEqual(guard.status(self.spec)["nextAction"], "new-design")
            self.assertTrue(self.run_cli("auto", out=None, journal=None)["created"])
            self.assertEqual(guard.status(self.spec)["attempts"], {"preview":1, "build":1})

    def test_auto_reuses_registered_preview(self):
        self.run_cli("preview")
        self.assertEqual(guard.status(self.spec)["nextAction"], "build")
        with patch("build.build", return_value={"ok": True}):
            self.assertTrue(self.run_cli("auto")["created"])
        self.assertEqual(guard.status(self.spec)["attempts"], {"preview":1, "build":1})

    def test_auto_geometry_error_does_not_close_workspace(self):
        with patch("guard.sheet_check", side_effect=guard.Blocked("geometry", "压线")):
            with self.assertRaisesRegex(guard.Blocked, "压线"):
                self.run_cli("auto")
        self.assertEqual(guard.status(self.spec)["state"], "new")
        self.assertFalse(self.out.exists())

    def test_bad_auto_never_spends_build(self):
        self.baseline["testpoints"].append("VCC")
        write(self.b, self.baseline)
        with patch("build.build") as client:
            result = self.run_cli("auto")
            self.assertFalse(result["created"])
            self.assertEqual(result["testpointCoverage"]["missing"], ["VCC"])
            self.assertEqual(guard.status(self.spec)["attempts"], dict(preview=1))
            record = read(self.record)
            write(self.record, dict(record, status="passed", blockers=[]))
            write(self.out / "approval.json", dict(approved=True))
            self.assertRaises(guard.Blocked, self.run_cli, "build")
            client.assert_not_called()

    def test_second_failed_preview_invalidates_first(self):
        self.assertTrue(self.run_cli("preview")["buildable"])
        del self.data["widths"]
        write(self.spec, self.data)
        out = self.folder / "second"
        self.assertFalse(self.run_cli("preview", out=out)["buildable"])
        with self.assertRaisesRegex(guard.Blocked, "可写预览"):
            self.run_cli("build", review=out / "review.json")

    def test_changed_report_and_rehashed_review(self):
        import review
        self.run_cli("preview")
        path = self.out / "electrical.json"
        changed = dict(read(path), checks=[])
        write(path, changed)
        write(self.record, dict(read(self.record), electrical=review.digest(changed)))
        with patch("build.build") as client, self.assertRaisesRegex(ValueError, "程序评审报告"):
            self.run_cli("build")
        client.assert_not_called()

    def test_recompute_disagrees(self):
        self.run_cli("preview")
        with patch("electrical.assess", return_value={"issues":[dict(code="fail", subject="U7")], "checks":[]}), \
                self.assertRaisesRegex(ValueError, "程序评审未通过"):
            self.run_cli("build")

    def test_changed_target(self):
        self.run_cli("preview")
        with self.assertRaisesRegex(ValueError, "登记记录不符"):
            self.run_cli("build", name="other")

    def test_wrong_review_directory(self):
        self.run_cli("preview")
        with self.assertRaisesRegex(ValueError, "已登记"):
            self.run_cli("build", review=self.root / "invented.json")

    def test_changed_report_before_dispatch(self):
        self.run_cli("preview")
        def tamper(*args, **kwargs):
            write(self.out / "electrical.json", {})
            guard.authorized(self.target)
        with patch("build.build", side_effect=tamper), self.assertRaisesRegex(ValueError, "电气报告已改变"):
            self.run_cli("build", review=None)

    def test_no_free_text_override(self):
        del self.baseline["bypass"]["U7.8"]
        self.baseline["exempt"] = {"U7.8":"approved"}
        self.assertIn(("unverified-exemption", "U7.8"), self.issues())

    def test_agreeing_but_wrong_ground(self):
        self.data["nets"]["GND"].remove("U7.4")
        self.data["nets"]["VCC"].append("U7.4")
        self.baseline["connections"]["U7.4"] = "VCC"
        self.assertIn(("ground-pin", "U7.4"), self.issues())

    def test_disguised_power_pin(self):
        del self.baseline["bypass"]["U7.8"]
        self.data["power"] = []
        self.assertIn(("supply-pin", "U7.8"), self.issues())

    def test_transitive_short_even_when_requirements_match(self):
        self.lib["C4190"]["device"]["otherProperty"]["Value"] = "0Ω"
        self.data["nets"]["VCC"].remove("R2.1")
        self.data["nets"]["GND"].append("R2.1")
        self.data["nets"]["MEM_SCL"].remove("R2.2")
        self.data["nets"]["MEM_SDA"].append("R2.2")
        self.baseline["connections"].update({"R2.1":"GND", "R2.2":"MEM_SDA"})
        for r in ("R1","R2"):
            self.data["parts"][r]["value"] = self.baseline["values"][r] = "0Ω"
        self.assertIn(("supply-short","VCC"), self.issues())


    def test_mid_build_source_change(self):
        self.run_cli("preview")
        def tamper(*args, **kwargs):
            write(self.b, dict(self.baseline, testpoints=[]))
            guard.authorized(self.target)
        with patch("build.build", side_effect=tamper), self.assertRaisesRegex(guard.Blocked, "写入前"):
            self.run_cli("build")

    def test_mid_build_design_change(self):
        self.run_cli("preview")
        def tamper(*args, **kwargs):
            write(self.spec, dict(self.data, project="other"))
            guard.authorized(self.target)
        with patch("build.build", side_effect=tamper), self.assertRaisesRegex(guard.Blocked, "写入前"):
            self.run_cli("build")

    def test_no_model_claim_can_waive_a_missing_requirement(self):
        self.b.unlink()
        write(self.spec, dict(self.data, confirmed=True, approved=True, team="expert"))
        with patch("build.build") as client:
            result = self.run_cli("auto")
            self.assertFalse(result["created"])
            self.assertIn("independent-requirements", {b["code"] for b in result["blockers"]})
            client.assert_not_called()
