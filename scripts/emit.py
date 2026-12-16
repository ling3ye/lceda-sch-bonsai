"""落图：画框、写标题、平移块。

输入：已经量好尺寸、排好位置的 plan
动作：调用 EDA 接口写图

尚未实现。依赖两件事先核实：
1. 画矩形和写文字的接口在 4.1.128 上是否稳定（写文字的接口标为 beta）。
2. 原理图有没有事务回滚。没有的话，落图前先另存一份工程副本。
"""

from __future__ import annotations


def emit(plan: dict, session: str) -> None:
    """把 plan 写到当前打开的原理图页。"""
    raise NotImplementedError("落图尚未实现")


if __name__ == "__main__":
    raise SystemExit("emit.py 尚未实现")
