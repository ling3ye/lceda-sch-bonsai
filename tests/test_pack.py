"""排块算法的离线测试。不需要 EDA。

运行：python3 tests/test_pack.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from pack import overflow, pack  # noqa: E402


def overlaps(placed):
    """找出互相重叠的块。"""
    hits = []
    for i, a in enumerate(placed):
        for b in placed[i + 1:]:
            if (a["x"] < b["x"] + b["w"] and b["x"] < a["x"] + a["w"]
                    and a["y"] < b["y"] + b["h"] and b["y"] < a["y"] + a["h"]):
                hits.append((a["id"], b["id"]))
    return hits


BLOCKS = [
    {"id": "充电", "w": 120, "h": 150},
    {"id": "升压", "w": 120, "h": 64},
    {"id": "振荡", "w": 120, "h": 86},
    {"id": "指示", "w": 120, "h": 64},
]


def test_masonry_fills_shortest_column():
    placed, height = pack(BLOCKS, cols=2, gap=10, mode="masonry")
    assert not overlaps(placed), "块不应重叠"
    # 第二块比第一块矮，应进第二列
    assert placed[1]["col"] == 1
    # 第四块放的时候第一列更矮，应回到第一列
    assert placed[3]["col"] == 0
    assert height == 224, f"总高应为 224，实际 {height}"


def test_rows_keeps_order():
    placed, height = pack(BLOCKS, cols=2, gap=10, mode="rows")
    assert not overlaps(placed), "块不应重叠"
    assert [b["col"] for b in placed] == [0, 1, 0, 1]
    # 同行顶对齐：前两块 y 相同
    assert placed[0]["y"] == placed[1]["y"] == 0
    # 换行后 y 等于第一行最高块加间距
    assert placed[2]["y"] == placed[3]["y"] == 160
    assert height == 246, f"总高应为 246，实际 {height}"


def test_single_column():
    placed, height = pack(BLOCKS, cols=1, gap=10, mode="masonry")
    assert not overlaps(placed)
    assert all(b["col"] == 0 for b in placed)
    assert height == sum(b["h"] for b in BLOCKS) + 10 * (len(BLOCKS) - 1)


def test_empty_and_bad_args():
    assert pack([], cols=2) == ([], 0)
    for bad in ({"cols": 0}, {"mode": "spiral"}):
        try:
            pack(BLOCKS, **bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"应当报错：{bad}")


def test_overflow():
    assert overflow(214, 200) == 14
    assert overflow(180, 200) == -20


if __name__ == "__main__":
    for name, func in sorted(globals().items()):
        if name.startswith("test_"):
            func()
            print(f"通过  {name}")
    print("全部通过")
