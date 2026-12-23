"""按工程完整路径选择编辑会话。直接运行仅查询，不打开或写入工程。"""
import argparse
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

import eda


def project_path(path):
    path = Path(path).resolve(strict=True)
    if not path.is_file() or path.suffix != ".eprj3":
        raise ValueError("需要有效的 .eprj3 路径")
    return path


def inventory(path):
    rows = eda.query(["session", "list"])
    matches = [r for r in rows if r["status"] == "alive" and r.get("path")
               and Path(r["path"]).resolve() == path]
    if len(matches) > 1:
        raise ValueError("目标工程存在多个会话")
    return matches[0] if matches else None, {r["sessionId"] for r in rows}


def choose(path):
    row, ids = inventory(path)
    if row is None:
        return "headless", None, ids
    if row.get("headless") is False and row.get("sessionId"):
        return "live", row["sessionId"], ids
    raise ValueError("已有后台会话或模式不明，禁止重复打开")


@dataclass(frozen=True)
class EditSession:
    path: Path
    mode: str
    session: str

    def check(self):
        row, _ = inventory(self.path)
        hidden = self.mode == "headless"
        if (not row or row["sessionId"] != self.session or row.get("headless") is not hidden
                or (hidden and row.get("origin") != "cli")):
            raise ValueError("目标会话或模式已变化")

    def verify(self, session, target):
        if self.session != session or not all(target.get(k) for k in ("project", "schematic", "page")):
            raise ValueError("缺少匹配的会话或图页身份")
        self.check()
        if eda.invoke(session, {}) != target:
            raise ValueError("目标工程或图页已切换")


def open_hidden(path, known):
    opened = eda.query(["open", "--path", str(path), "--headless", "true"])
    sid = opened["sessionId"]
    if not sid or sid in known or opened.get("headless") is not True or opened.get("path") != str(path):
        raise ValueError("未取得目标工程独立后台会话")
    binding = EditSession(path, "headless", sid)
    binding.check()
    return binding


def close_hidden(binding):
    if binding.mode != "headless":
        raise ValueError("不能关闭可见会话")
    binding.check()
    return eda.query(["session", "close", "--session", binding.session, "--destroy"])


@contextmanager
def edit_session(path, target=None):
    """已有可见工程原位编辑。只释放本次创建并确认归属的后台会话。"""
    eda.check_ready()
    path = project_path(path)
    mode, sid, known = choose(path)
    if mode == "headless":
        binding = open_hidden(path, known)
        sid = binding.session
    else:
        binding = EditSession(path, mode, sid)
        binding.check()
    try:
        if mode == "headless":
            deadline = time.monotonic() + 30
            while True:
                probe = eda.provision(sid, {"op": "probe"})
                project = probe.get("project")
                if project and probe.get("pages"):
                    break
                if time.monotonic() >= deadline:
                    raise ValueError("工程初始化超时")
                time.sleep(0.5)
            if target and project != target["project"]:
                raise ValueError("工程身份不符")
            eda.provision(sid, dict(op="setup", project=project, page=target["page"] if target else None))
        if target is not None:
            binding.verify(sid, target)
        yield binding
    finally:
        if mode == "headless":
            close_hidden(binding)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    args = parser.parse_args()
    eda.check_ready()
    mode, sid, _ = choose(project_path(args.path))
    print(mode, sid or "")
