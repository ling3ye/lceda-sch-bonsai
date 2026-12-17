"""嘉立创 EDA 命令行适配层。

本项目唯一调用 EDA 的地方。其他脚本只调用这里的函数，不直接拼命令行。

用法：
    python3 scripts/eda.py            # 冒烟测试：打印几个关键接口是否存在
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

# 别人机器上路径不同，用环境变量覆盖
CLI = os.environ.get(
    "LCEDA_CLI",
    "/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro",
)


def _run(args: list[str], timeout: int = 120) -> str:
    """执行一条 CLI 命令，保留原始标准输出供解析。

    必须清掉 ELECTRON_RUN_AS_NODE，否则客户端会被当成 node 解释器。
    """
    env = {k: v for k, v in os.environ.items() if k != "ELECTRON_RUN_AS_NODE"}
    proc = subprocess.run(
        [CLI, *args], capture_output=True, text=True, env=env, timeout=timeout
    )
    if proc.returncode:
        raise ValueError(f"CLI 退出 {proc.returncode}: {(proc.stderr or proc.stdout)[-400:]}")
    return proc.stdout


def _first_json(text: str):
    """只接受一个顶层 CLI 信封，忽略前后日志，不能用嵌套 ok 掩盖失败。"""
    decoder = json.JSONDecoder()
    found = []
    pos = 0
    while (pos := text.find("{", pos)) >= 0:
        try:
            data, pos = decoder.raw_decode(text, pos)
        except ValueError:
            pos += 1
            continue
        if isinstance(data, dict) and isinstance(data.get("ok"), bool):
            found.append(data)
    if len(found) != 1:
        raise ValueError(f"CLI 信封数量异常 {len(found)}")
    return found[0]


def query(args, timeout=20):
    data = _first_json(_run(args, timeout))
    if not data["ok"] or data.get("value") is None:
        raise ValueError(f"CLI 未返回有效结果 {str(data.get('error'))[:300]}")
    return data["value"]


def doc_api(class_name: str | None = None,
            method_name: str | None = None,
            search: str | None = None) -> dict:
    """查询接口文档。返回解析后的 JSON。"""
    args = ["doc", "api"]
    if class_name:
        args += ["--class-name", class_name]
    if method_name:
        args += ["--method-name", method_name]
    if search:
        args += ["--search", search]
    return _first_json(_run(args))


def has_api(class_name: str, method_name: str) -> bool:
    """确认接口在当前客户端版本里真的存在。调任何接口前先问这个。"""
    try:
        result = doc_api(class_name, method_name)
    except (ValueError, json.JSONDecodeError):
        return False
    return bool(result.get("ok")) and bool(result.get("value"))


def sessions():
    rows = query(["session", "list"])
    if not isinstance(rows, list):
        raise ValueError("会话响应格式错误")
    return [{"session": r["sessionId"], "path": r.get("path")} for r in rows
            if isinstance(r, dict) and r.get("status") == "alive"]


def invoke(session: str, args: dict):
    """仅运行随技能发布的只读脚本，不接受外部代码。"""
    script = Path(__file__).with_name("capture.js")
    return query(["invoke", "--session", session, "--code-file", str(script),
                  "--args", json.dumps(args), "--timeout", "45000"], 50)


def layout(session, args):
    """运行随技能发布的当前页几何读取或受限写入。"""
    code = Path(__file__).with_name("layout.js").read_text()
    if args.get("action"):
        code += Path(__file__).with_name("emit.js").read_text()
    return query(["invoke", "--session", session, "--code", code,
                  "--args", json.dumps(args, separators=(",", ":")), "--timeout", "100000"], 110)


def draw(session, args):
    """Bundled empty-page builder; caller must verify isolated registration."""
    code = Path(__file__).with_name("layout.js").read_text() + Path(__file__).with_name("draw.js").read_text()
    return query(["invoke", "--session", session, "--code", code,
                  "--args", json.dumps(args, separators=(",", ":")), "--timeout", "100000"], 110)


def provision(session, args):
    return query(["invoke", "--session", session, "--code-file",
                  str(Path(__file__).with_name("provision.js")), "--args", json.dumps(args),
                  "--timeout", "60000"], 65)


def ports_probe(session, args):
    """Dedicated new-project two-page port semantics probe, not a migration API."""
    return query(["invoke", "--session", session, "--code-file",
                  str(Path(__file__).with_name("ports.js")), "--args", json.dumps(args),
                  "--timeout", "100000"], 110)


if __name__ == "__main__":
    print(f"CLI: {CLI}")
    for cls, method in [
        ("SCH_PrimitiveRectangle", "create"),
        ("SCH_PrimitiveText", "create"),
        ("SCH_PrimitiveComponent", "create"),
        ("SCH_PrimitiveWire", "create"),
    ]:
        ok = has_api(cls, method)
        print(f"{'有' if ok else '无'}  {cls}.{method}")
