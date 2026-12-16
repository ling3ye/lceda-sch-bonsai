"""嘉立创 EDA 命令行适配层。

本项目唯一调用 EDA 的地方。其他脚本只调用这里的函数，不直接拼命令行。

用法：
    python3 scripts/eda.py            # 冒烟测试：打印几个关键接口是否存在
"""

from __future__ import annotations

import json
import os
import subprocess

# 别人机器上路径不同，用环境变量覆盖
CLI = os.environ.get(
    "LCEDA_CLI",
    "/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro",
)

NOISE = "NODE_OPTIONs"


def _run(args: list[str], timeout: int = 120) -> str:
    """执行一条 CLI 命令，返回去掉噪音后的输出文本。

    必须清掉 ELECTRON_RUN_AS_NODE，否则客户端会被当成 node 解释器。
    """
    env = {k: v for k, v in os.environ.items() if k != "ELECTRON_RUN_AS_NODE"}
    proc = subprocess.run(
        [CLI, *args], capture_output=True, text=True, env=env, timeout=timeout
    )
    lines = [
        line
        for line in (proc.stdout + "\n" + proc.stderr).splitlines()
        if NOISE not in line
    ]
    return "\n".join(lines).strip()


def _first_json(text: str):
    """从输出里取出第一个 JSON 对象。"""
    start = text.find("{")
    if start < 0:
        raise ValueError(f"输出里没有 JSON：{text[:200]}")
    return json.loads(text[start:])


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


def invoke(session: str, code_path: str):
    """在 EDA 里执行一段代码并取回返回值。

    尚未实现：invoke 的参数形式还没有在本机核实，先跑 `LCEDA-Pro invoke --help`。
    """
    raise NotImplementedError("invoke 尚未核实参数，未实现")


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
