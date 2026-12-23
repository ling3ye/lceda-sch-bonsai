import json
import sys
from copy import deepcopy
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import edit_session as edit
import emit
from translate import translated


class SessionTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name).resolve() / "board.eprj3"
        self.path.touch()
        self.target = dict(project="p", page="a", schematic="s")
        self.live = dict(path=str(self.path), status="alive", sessionId="user",
                         headless=False, origin="user")
        self.rows = [self.live]
        self.events = []
        for name in ("check_ready", "query", "invoke", "provision", "preflight", "_launch"):
            mock = patch.object(edit.eda, name)
            self.addCleanup(mock.stop)
            setattr(self, name, mock.start())
        self.provision.return_value = dict(project="p", pages=["a"])
        self.invoke.return_value = self.target
        self.query.side_effect = self.cli
        self._launch.side_effect = lambda args, timeout: json.dumps(
            {"ok": True, "value": self.query(args, timeout)}
        )

    def cli(self, args, timeout=20):
        if args == ["session", "list"]:
            return self.rows
        self.events.append(args)
        if args[0] == "invoke":
            return {"created": []}
        if args[0] == "open":
            row = dict(self.live, sessionId="new", headless=True, origin="cli")
            self.rows.append(row)
            return row

    def test_live(self):
        alias = self.path.with_name("alias.eprj3")
        alias.symlink_to(self.path)
        with edit.edit_session(alias, self.target) as binding:
            self.assertEqual((binding.mode, binding.session), ("live", "user"))
        self.assertFalse(self.events)
        self.provision.assert_not_called()

    def test_same_name_elsewhere_and_cleanup_on_error(self):
        self.rows = [dict(self.live, path=str(self.path.parent / "other" / self.path.name))]
        with self.assertRaises(RuntimeError):
            with edit.edit_session(self.path, self.target) as binding:
                self.assertEqual(binding.mode, "headless")
                raise RuntimeError()
        self.assertEqual(self.events, [["open", "--path", str(self.path), "--headless", "true"],
                                       ["session", "close", "--session", "new", "--destroy"]])

    def test_reused_or_wrong_open_is_never_closed(self):
        for opened in (dict(self.live, headless=True), dict(self.live, sessionId="other"),
                       dict(self.live, sessionId="new", headless=True, path="/wrong.eprj3")):
            with self.subTest(opened=opened), patch.object(edit.eda, "query", return_value=opened) as query:
                with self.assertRaisesRegex(ValueError, "独立后台"):
                    edit.open_hidden(self.path, {"user"})
                query.assert_called_once_with(["open", "--path", str(self.path), "--headless", "true"])

    def test_conflicts(self):
        for rows in ([self.live, dict(self.live, sessionId="other")],
                     [dict(self.live, headless=True)], [dict(self.live, headless=None)]):
            self.rows = rows
            with self.assertRaises(ValueError), edit.edit_session(self.path):
                self.fail()
        self.assertFalse(self.events)

    def test_switched_page_blocks_layout(self):
        with edit.edit_session(self.path, self.target) as binding:
            self.invoke.return_value = dict(self.target, page="b")
            with self.assertRaises(ValueError):
                edit.eda.layout("user", dict(target=self.target, action={"op": "move"}), binding=binding)
        self.assertFalse(self.events)

    def test_layout_verifies_before_dispatch(self):
        self.target.update(project="demo", page="P1")
        with edit.edit_session(self.path, self.target) as binding:
            data = Path(__file__).resolve().parents[1] / "evals/layout"
            raw, plan, design = [emit.read(data / (n + ".json")) for n in ("page", "module", "design")]
            raw["target"] = self.target
            action = emit.preview(raw, plan, "indicator", "move", delta=[20, 0])
            args = dict(target=self.target, action=action, baseline=raw["objects"], fields=emit.FIELDS)
            self.invoke.reset_mock()

            def verify_target(session, args):
                self.assertFalse(self.events, "目标校验必须早于写入")
                return self.target

            self.invoke.side_effect = verify_target
            self.assertEqual(edit.eda.layout("user", args, binding=binding, source=(raw, plan, design)), {"created": []})
            self.invoke.assert_called_once_with("user", {})
        command, = self.events
        self.assertEqual(command[:3], ["invoke", "--session", "user"])
        self.assertEqual(json.loads(command[command.index("--args") + 1]), args)
        self.assertTrue(command[command.index("--code") + 1].endswith(
            Path(emit.__file__).with_suffix(".js").read_text()))

    def test_layout_rejects_different_session(self):
        with edit.edit_session(self.path, self.target) as binding:
            with self.assertRaisesRegex(ValueError, "会话"):
                edit.eda.layout("other", dict(target=self.target, action={"op": "move"}), binding=binding)
        self.assertFalse(self.events)

    def run_apply(self, folder):
        data = Path(__file__).resolve().parents[1] / "evals/layout"
        raw = emit.read(data / "page.json")
        raw["path"] = str(self.path)
        raw["target"]["schematic"] = "sch"
        self.invoke.return_value = raw["target"]
        self.provision.return_value = dict(project=raw["target"]["project"], pages=raw["pages"])
        action = emit.preview(raw, emit.read(data / "module.json"), "indicator", "move", delta=[20, 0])
        after = deepcopy(raw)
        for key in action["keys"]:
            after["objects"][key] = translated(raw["objects"][key], action["delta"])
        snapshot = folder.parent / "raw.json"
        emit.dump(raw, snapshot)
        argv = ["emit.py", "--raw", str(snapshot), "--plan", str(data / "module.json"),
                "--design", str(data / "design.json"), "--group", "indicator", "--op", "move",
                "--delta", "20", "0", "--apply", "--journal", str(folder)]
        with (patch.object(sys, "argv", argv), patch("builtins.print"),
              patch("emit.collect", side_effect=[raw, after]) as collect):
            emit.main()
        return action, collect

    def test_apply_live_writes_once_and_audits(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "job"
            action, collect = self.run_apply(folder)
            command, = self.events
            self.assertEqual(command[:3], ["invoke", "--session", "user"])
            args = json.loads(command[command.index("--args") + 1])
            self.assertEqual(args["action"], action)
            intent = emit.read(folder / "intent.json")
            self.assertEqual((intent["mode"], intent["session"]), ("live", "user"))
            self.assertEqual(args["target"], intent["target"])
            self.assertEqual([c.args for c in collect.call_args_list], [("user", args["target"])] * 2)
            self.assertTrue(emit.read(folder / "result.json")["complete"])

    def test_apply_with_project_local_journal(self):
        folder = self.path.parent / ".bonsai" / "edit"
        folder.parent.mkdir()
        self.run_apply(folder)
        self.assertTrue(emit.read(folder / "result.json")["complete"])

    def test_apply_headless_write_failure_closes_owned_session(self):
        self.rows = []

        def fail_write(args, timeout=20):
            result = self.cli(args, timeout)
            if args[0] == "invoke":
                raise ValueError("写入失败")
            return result

        self.query.side_effect = fail_write
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "job"
            with self.assertRaisesRegex(ValueError, "写入失败"):
                self.run_apply(folder)
            opened, write, closed = self.events
            self.assertEqual(opened, ["open", "--path", str(self.path), "--headless", "true"])
            self.assertEqual(write[:3], ["invoke", "--session", "new"])
            self.assertEqual(closed, ["session", "close", "--session", "new", "--destroy"])
            self.assertEqual(emit.read(folder / "intent.json")["mode"], "headless")
            self.assertFalse(emit.read(folder / "incomplete.json")["complete"])
            self.assertFalse((folder / "result.json").exists())

    def test_never_close_replaced_session(self):
        self.rows = []
        with self.assertRaises(ValueError):
            with edit.edit_session(self.path, self.target):
                self.rows = [self.live]
        self.assertEqual(len(self.events), 1)

    @patch("edit_session.time.sleep")
    def test_wait_for_initialization(self, sleep):
        self.rows = []
        self.provision.side_effect = [{}, dict(project="p", pages=["a"]), self.target]
        with edit.edit_session(self.path, self.target):
            sleep.assert_called_once_with(0.5)
        self.assertEqual(self.events[-1][1], "close")


if __name__ == "__main__":
    unittest.main()
