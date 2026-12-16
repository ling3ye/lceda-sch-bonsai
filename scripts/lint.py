"""检查。

两种模式：
    --dry-run  只读 plan，不碰 EDA，把能静态判断的问题一次报全
    默认       落图后读回真实数据，逐项对照 references/checklist.md

尚未实现。检查项见 references/checklist.md。
"""

from __future__ import annotations


def lint(plan: dict, baseline_netlist: dict | None = None) -> list[dict]:
    """返回问题列表，每项包含检查项名称、位置和实际数值。"""
    raise NotImplementedError("检查尚未实现")


if __name__ == "__main__":
    raise SystemExit("lint.py 尚未实现")
