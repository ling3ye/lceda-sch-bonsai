"""读回每块真实边界。

输入：layout-plan.json
输出：每块的 w 和 h，写回 plan 的 measured 字段。

尚未实现。卡在一个前提上：读回原理图图元边界的接口还没有在 4.1.128 上核实。
先在 eda.py 里确认接口名，再实现这里。
"""

from __future__ import annotations


def measure(plan: dict) -> dict:
    """给 plan 里每个块补上 measured.w 和 measured.h。"""
    raise NotImplementedError("量尺寸尚未实现：先核实读回图元边界的接口")


if __name__ == "__main__":
    raise SystemExit("measure.py 尚未实现")
