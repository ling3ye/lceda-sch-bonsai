import plistlib
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import call, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import eda


class StartupTests(unittest.TestCase):
    def setUp(self):
        eda.preflight.cache_clear()
        self.addCleanup(eda.preflight.cache_clear)
        cli = patch.object(eda, "CLI", sys.executable)
        cli.start()
        self.addCleanup(cli.stop)

    def test_missing(self):
        with patch.object(eda, "CLI", "/missing/lceda-sch-bonsai/cli"), patch.object(eda, "_execute") as run:
            with self.assertRaisesRegex(ValueError, "未找到"):
                eda.preflight()
            run.assert_not_called()

    def test_cli_checks(self):
        for version, option, error in [
            ("4.1.99", "--headless", "低于技能最低版本"),
            ("unknown", "--headless", "无法识别"),
            ("4.1.128", "--path", "无头"),
        ]:
            with self.subTest(version=version), patch.object(eda, "_execute", side_effect=[
                f"JLCEDA Pro {version}\nopen session invoke", option
            ]), self.assertRaisesRegex(ValueError, error):
                eda.preflight()

    def test_bundle_mismatch(self):
        with TemporaryDirectory() as tmp:
            binary = Path(tmp) / "Contents/MacOS/LCEDA-Pro"
            binary.parent.mkdir(parents=True)
            binary.touch(mode=0o755)
            (binary.parents[1] / "Info.plist").write_bytes(
                plistlib.dumps(dict(CFBundleShortVersionString="4.1.128")))
            with patch.object(eda, "CLI", str(binary)), patch.object(
                eda, "_execute", return_value="JLCEDA Pro 4.1.129"
            ), self.assertRaisesRegex(ValueError, "不一致"):
                eda.preflight()

    def test_local_check_never_fetches_versions(self):
        with (
            patch("urllib.request.OpenerDirector.open", side_effect=AssertionError("网络请求")) as http,
            patch("socket.getaddrinfo", side_effect=AssertionError("DNS 查询")) as dns,
            patch.object(eda, "_execute", side_effect=[
                "JLCEDA Pro 4.1.128.eafc08c8\nopen session invoke", "--headless"
            ]) as run,
        ):
            self.assertEqual(eda.check_ready(), (eda.BASELINE, eda.BASELINE))
            self.assertEqual(run.call_args_list, [call(["--help"], 12), call(["open", "--help"], 12)])
            http.assert_not_called()
            dns.assert_not_called()

    def test_newer_local_version_is_accepted_before_open(self):
        with patch.object(eda, "_execute", side_effect=[
            "JLCEDA Pro 4.1.129\nopen session invoke", "--headless", '{"ok":true,"value":"ready"}'
        ]) as run:
            self.assertEqual(eda.query(["open", "--headless", "true"]), "ready")
            self.assertEqual(eda.check_ready(), ((4, 1, 129), eda.BASELINE))
            self.assertEqual(run.call_count, 3)

    def test_no_visible_open(self):
        for args in ([], ["activate"], ["open"], ["open", "--headless", "false"],
                     ["open", "--headless", "true", "--headless", "false"]):
            with patch.object(eda, "_execute") as run, self.assertRaises(ValueError):
                eda.query(args)
            run.assert_not_called()

    @patch.object(eda, "preflight", return_value=eda.BASELINE)
    def test_session_before_write(self, *_):
        row = dict(sessionId="s", status="alive", origin="cli", headless=True)
        for fn in (eda.draw, eda.layout, eda.provision, eda.migration, eda.ports_probe):
            for change in (dict(headless=False), dict(headless="true"), dict(origin="user"), dict(status="closed")):
                with patch.object(eda, "query", return_value=[row | change]) as query, self.assertRaises(ValueError):
                    fn("s", {"action": {"op": "frame"}})
                query.assert_called_once_with(["session", "list"])
        with patch.object(eda, "query", return_value=[row]), patch.object(
            eda, "_launch", return_value='{"ok":true,"value":"ok"}'
        ):
            with self.assertRaisesRegex(ValueError, "禁止绕过"):
                eda.provision("s", {"op": "create"})
            self.assertEqual(eda.provision("s", {"op": "probe"}), "ok")


if __name__ == "__main__":
    unittest.main()
