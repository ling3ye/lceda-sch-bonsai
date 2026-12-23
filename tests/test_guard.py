"""Offline task limits, including fresh processes and independent failure evidence."""
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build
import composite_audit
import draw
import guard
import review
import schematic
from groups import read

FIX = ROOT / "evals/drawing"
LIB = FIX / "library.json"


class Limits(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.spec = self.dir / "design.json"
        self.spec.write_bytes((FIX / "single-widths.json").read_bytes())
        self.baseline = read(FIX / "single-requirements.json")
        (self.dir / ".bonsai").mkdir()
        (self.dir / ".bonsai/requirements.json").write_text(json.dumps(self.baseline))
        self.raw = self.dir / "page.json"
        self.raw.write_bytes((ROOT / "evals/layout/page.json").read_bytes())
        env = patch.dict(os.environ, HOME=str(self.dir), BONSAI_TASK_ID="",
                         LCEDA_CLI=str(self.dir / "no-client"), PYTHONDONTWRITEBYTECODE="1")
        env.start()
        self.addCleanup(env.stop)

    def cli(self, *args, script="schematic", ok=False):
        proc = subprocess.run([sys.executable, ROOT / f"scripts/{script}.py", *args],
                              capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 0 if ok else 2, proc.stderr)
        result = json.loads(proc.stdout if ok else proc.stderr)
        if not ok:
            self.assertFalse(result["retryable"])
        return result

    def preview(self, folder="first", ok=True):
        return self.cli("preview", self.spec, LIB, "--out", self.dir / folder, ok=ok)

    def test_restart_symlink_and_legacy_preview(self):
        self.preview()
        alias = self.dir / "alias"
        alias.symlink_to(self.spec)
        # Whitespace, alternate output, symlinks and the old CLI do not reset the task.
        self.spec.write_text(json.dumps(read(self.spec)))
        result = self.cli(alias, LIB, "--out", self.dir / "again", script="draw")
        self.assertEqual(result["code"], "duplicate")
        self.assertFalse((self.dir / "again").exists())
        self.assertEqual(self.cli("status", alias, ok=True)["attempts"], {"preview": 1})

    def test_one_correction_only(self):
        self.preview()
        self.spec.write_text(json.dumps(dict(read(self.spec), input="new evidence")))
        self.preview("second")
        self.spec.write_text(json.dumps(dict(read(self.spec), input="more evidence")))
        self.assertEqual(self.preview("third", False)["code"], "limit")
        self.assertFalse((self.dir / "third").exists())

    def test_host_task_survives_renaming_input(self):
        os.environ["BONSAI_TASK_ID"] = self.dir.name
        self.preview()
        self.spec = self.spec.rename(self.dir / "moved")
        self.assertEqual(self.preview("again", False)["code"], "duplicate")

    def test_concurrent_claim(self):
        def launch(out):
            return subprocess.Popen([sys.executable, ROOT / "scripts/schematic.py", "preview",
                                     self.spec, LIB, "--out", self.dir / out],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        processes = [launch(name) for name in ["one", "two"]]
        logs = [p.communicate(timeout=10) for p in processes]
        self.assertEqual(sorted(p.returncode for p in processes), [0, 2], logs)
        self.assertEqual(len(list(self.dir.glob("*/preview.svg"))), 1)

    def test_interrupted_attempt_persists(self):
        with self.assertRaises(KeyboardInterrupt):
            guard.execute(self.spec, "preview", [], Mock(side_effect=KeyboardInterrupt))
        self.assertEqual(self.preview("again", False)["code"], "closed")

    def test_upgrade_only_known_first_geometry_failure(self):
        spec, lib = read(FIX / "eeprom-pins.json"), read(FIX / "eeprom-library.json")
        spec.update(sheets="auto", portSources={"MEM_SCL":"J1.4", "MEM_SDA":"BI"})
        path = self.dir / ".bonsai/input"
        schematic.prepare(spec, lib, path)
        source, mapping = path / "design.json", path / "library.json"
        baseline = read(FIX / "eeprom-requirements.json")
        (self.dir / ".bonsai/requirements.json").write_text(json.dumps(baseline))
        inputs = read(source), read(mapping)
        old = sorted(guard.FLAG_FIX_RUNTIMES)[0]
        error = guard.Blocked("geometry", "P02 核心电路 J1 · 预计文字压线")
        with patch("guard.check_runtime", return_value=old), patch("guard.time.time", return_value=1):
            with self.assertRaises(guard.Blocked):
                guard.execute(source, "preview", inputs, Mock(side_effect=error), baseline=baseline)
        status = guard.status(source)
        self.assertIn("upgradePreview", status)
        revision = status["revision"]
        args = ["preview", source, mapping, "--out", self.dir / "new"]
        self.assertEqual(self.cli(*args)["code"], "closed")
        self.assertEqual(self.cli(*args, "--upgrade-preview", "wrong")["code"], "upgrade")
        for cmd, data, base in [("build", inputs, baseline), ("preview", inputs, {}),
                                ("preview", (inputs[0], {}), baseline)]:
            with self.assertRaisesRegex(guard.Blocked, "原任务"):
                guard.execute(source, cmd, data, Mock(), baseline=base, upgrade=revision)
        self.assertEqual(guard.status(source)["revision"], revision)
        result = self.cli(*args, "--upgrade-preview", revision, ok=True)
        self.assertTrue(result["buildable"])
        self.assertEqual(guard.status(source)["attempts"], {"preview": 2})
        with guard.database() as db:
            saved = guard.load(db, guard.identify(db, source))
        self.assertEqual(saved["previousFailure"]["revision"], revision)
        self.assertNotIn("upgradePreview", guard.status(source))
        with self.assertRaises(guard.Blocked):
            guard.execute(source, "preview", inputs, Mock(), baseline=baseline, upgrade=revision)
        guard.execute(source, "build", inputs, Mock(), baseline=baseline)
        self.assertEqual(guard.status(source)["state"], "finished")

    def test_other_failures_do_not_allow_upgrade(self):
        old = sorted(guard.FLAG_FIX_RUNTIMES)[0]
        for runtime, err, attempts in [
            ("other", "P02 · 预计文字压线", {"preview":["a"]}),
            (old, "P02 · 异网相交", {"preview":["a"]}),
            (old, "P02 · 预计文字压线", {"preview":["a"],"build":["a"]}),
            (old, "P02 · 预计文字压线", {"preview":["a","a"]}),
        ]:
            state = dict(state="blocked", versions=["a"], attempts=attempts, baseline="test",
                         error=err, runtime=runtime)
            self.assertFalse(guard.flag_fix_available(state))

    def test_timeout_and_changed_code(self):
        self.preview()
        with patch("guard.time.time", return_value=guard.WINDOW + 20000000000):
            with self.assertRaisesRegex(guard.Blocked, "10 分钟"):
                guard.execute(self.spec, "build", [], Mock())
        with patch("guard.check_runtime", return_value="edited"):
            with self.assertRaisesRegex(guard.Blocked, "程序或规则"):
                guard.execute(self.spec, "recognize", [], Mock())

    def test_direct_import_cannot_create_project(self):
        spec, library = read(self.spec), read(LIB)
        self.preview()
        record = dict(read(self.dir / "first/review.json"),
                      mode="role-review", electrical="A", layout="B", acceptance="C", resolution="D")
        with patch("eda.has_api") as api, self.assertRaisesRegex(guard.Blocked, "禁止直接调用"):
            build.build(spec, library, "SchBeauty-Stage4-Direct", self.dir / "job", review=record)
        api.assert_not_called()
        path = self.dir / "first/review.json"
        path.write_text(json.dumps(record))
        args = SimpleNamespace(command="build", spec=self.spec, mapping=LIB, review=path,
                               name=None, project_dir=self.dir, journal=self.dir / "job")
        with patch("eda.has_api", return_value=False) as api, self.assertRaisesRegex(ValueError, "程序评审报告"):
            schematic.run(args)
        api.assert_not_called()
        self.assertEqual(guard.status(self.spec)["state"], "blocked")

    def test_legacy_build_failure_terminal(self):
        self.preview()
        args = [self.spec, LIB, "--review", self.dir / "first/review.json",
                "--project-dir", self.dir, "--journal"]
        (self.dir / "first/review.json").write_text("{}")
        self.assertIn("评审", self.cli(*args, self.dir / "job", script="build")["message"])
        self.assertEqual(self.cli("build", *args, self.dir / "other")["code"], "closed")
        self.assertEqual(guard.status(self.spec)["attempts"]["build"], 1)
        self.assertFalse((self.dir / "job").exists())

    def test_only_matching_preview_can_build_once(self):
        operation = Mock(return_value={})
        spec = read(self.spec)
        inputs = (spec, read(LIB))
        with self.assertRaisesRegex(guard.Blocked, "预览"):
            guard.execute(self.spec, "build", inputs, operation, baseline=self.baseline)
        self.preview()
        with self.assertRaisesRegex(guard.Blocked, "预览"):
            guard.execute(self.spec, "build", (spec, {}), operation)
        guard.execute(self.spec, "build", inputs, operation, baseline=self.baseline)
        with self.assertRaisesRegex(guard.Blocked, "禁止重试"):
            guard.execute(self.spec, "build", inputs, operation, baseline=self.baseline)
        operation.assert_called_once()

    def test_missing_width_cannot_build(self):
        self.spec.write_bytes((FIX / "single.json").read_bytes())
        self.assertFalse(self.preview()["buildable"])
        with self.assertRaisesRegex(guard.Blocked, "预览"):
            guard.execute(self.spec, "build", (read(self.spec), read(LIB)), Mock())

    def test_unsupported_task_stops_before_planning(self):
        spec = read(FIX / "axp2101.json")
        spec.update(auxiliaries=[{}], supplyLinks=[{}], page={"extraHeight": 350})
        spec["parts"]["SW1"] = {"kind": "switch"}
        self.spec.write_text(json.dumps(spec))
        result = self.cli("recognize", self.spec, FIX / "axp-library.json")
        self.assertEqual(result["code"], "unsupported")
        self.assertGreaterEqual(result["issueCount"], 4)
        self.assertEqual(self.preview("again", False)["code"], "closed")
        self.assertFalse((self.dir / "again").exists())

    def test_layout_failure_retains_evidence(self):
        plan = read(ROOT / "evals/layout/module.json")
        plan["area"] = [60, 160, 70, 170]
        self.spec.write_text(json.dumps(plan))
        args = ["layout", self.raw, self.spec, "--out"]
        result = self.cli(*args, self.dir / "layout")
        self.assertEqual(result["code"], "layout")
        self.assertTrue(read(self.dir / "layout/moves.json")["issues"])
        self.assertEqual(self.cli(*args, self.dir / "new")["code"], "closed")

    def test_integrity_and_output_alias(self):
        for name in ["scripts", "references", "tests"]:
            (self.dir / name).mkdir()
        (self.dir / "SKILL.md").write_text("test")
        check = self.dir / "scripts/check.py"
        check.write_text("original")
        manifest = self.dir / "runtime-manifest.json"
        with self.assertRaisesRegex(guard.Blocked, "缺少发布清单"):
            guard.check_runtime(self.dir)
        manifest.write_text(json.dumps(guard.inventory(self.dir)))
        guard.check_runtime(self.dir)
        check.write_text("changed")
        with self.assertRaisesRegex(guard.Blocked, "清单"):
            guard.check_runtime(self.dir)
        alias = self.dir / "linked"
        alias.symlink_to(ROOT / "scripts", target_is_directory=True)
        with self.assertRaisesRegex(guard.Blocked, "技能目录"):
            guard.check_output(alias / "notes")

    def test_multiple_geometry_diagnostics(self):
        with patch("guard.require_inputs"):
            plan = draw.plan(read(FIX / "axp2101.json"), read(FIX / "axp-library.json"))
        plan["appearance"]["names"][0][1] = -500
        plan["channels"][0]["feedback"]["end"] = [-1, -1]
        with self.assertRaises(guard.Blocked) as caught:
            composite_audit.preflight(plan)
        self.assertEqual(caught.exception.code, "geometry")
        for label in ("预计出框", "标签没有同名导线", "反馈支路端点"):
            self.assertIn(label, str(caught.exception))

    def test_scope_does_not_touch_installation(self):
        before = guard.inventory(ROOT)
        invalid = {"schema": "topology-v1", "parts": {"SW1": {"kind": "switch"}}}
        self.spec.write_text(json.dumps(invalid))
        with patch("schematic.draw.plan") as plan, patch("schematic.build.build") as build:
            self.assertRaises(guard.Blocked, schematic.run, SimpleNamespace(
                command="preview", spec=self.spec, mapping=LIB, out=self.dir / "blocked"))
        plan.assert_not_called()
        build.assert_not_called()
        self.assertEqual(before, guard.inventory(ROOT))

    def test_sheet_check_never_reserves_or_authorizes(self):
        data = read(FIX / "eeprom-pins.json")
        data["sheets"] = "auto"
        folder = self.dir / ".bonsai/input"
        schematic.prepare(data, read(FIX / "eeprom-library.json"), folder)
        spec, lib = folder / "design.json", folder / "library.json"
        (self.dir / ".bonsai/requirements.json").write_bytes((FIX / "eeprom-requirements.json").read_bytes())
        result = self.cli("sheet-check", spec, lib, ok=True)
        self.assertEqual(result["pageCount"], 2)
        self.assertEqual([x["code"] for x in result["blockers"]], ["port-source", "port-source"])
        self.assertNotIn("plan", result)
        self.assertNotIn("receipt", result)
        self.assertEqual(self.cli("status", spec, ok=True)["attempts"], {})
        self.assertFalse((folder / "preview.svg").exists())
        with self.assertRaises(guard.Blocked):
            draw.plan(read(spec), read(lib))

    def test_recognition_and_preview_share_correction(self):
        perform = Mock(return_value={"buildable": True})
        guard.execute(self.spec, "recognize", 1, perform)
        guard.execute(self.spec, "recognize", 2, perform)
        with self.assertRaisesRegex(guard.Blocked, "次数上限"):
            guard.execute(self.spec, "recognize", 3, perform)
        guard.execute(self.spec, "preview", 2, perform)
        with self.assertRaisesRegex(guard.Blocked, "一次输入补正"):
            guard.execute(self.spec, "preview", 3, perform)
        self.assertEqual(perform.call_count, 3)

    def test_legacy_layout_uses_same_limit(self):
        raw, plan = self.raw, ROOT / "evals/layout/module.json"
        self.cli("layout", raw, plan, "--out", self.dir / "first", ok=True)
        result = subprocess.run([sys.executable, ROOT / "scripts/lint.py", "--dry-run",
                                 "--raw", raw, "--plan", plan, "--out", self.dir / "new.json",
                                 "--svg", self.dir / "new.svg"], capture_output=True, text=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("输入未变化", result.stderr)
        self.assertFalse((self.dir / "new.json").exists())


if __name__ == "__main__":
    unittest.main()
