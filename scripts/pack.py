"""整页排块：把量好尺寸的块排到图纸上。

纯函数，不依赖 EDA，可以离线测试。输入的 w 和 h 必须是读回的真实边界，
不是估算值。

用法：
    python3 scripts/pack.py            # 跑自带的两个小例子
"""

from __future__ import annotations


def pack(blocks: list[dict], cols: int = 2, gap: int = 40,
         mode: str = "masonry") -> tuple[list[dict], int]:
    """给每个块算出左上角坐标。

    blocks: [{"id": ..., "w": ..., "h": ...}]，已按信号顺序排好
    mode:
        masonry  瀑布流：每块放进当前最矮的一列。省纸，但后面的块可能排到
                 前面块的左边。
        rows     同行顶对齐，放满一行换行。阅读顺序严格，矮块下面会留空白。
    返回 (带 x、y、col 的块列表, 内容总高度)
    """
    if cols < 1:
        raise ValueError("cols 至少为 1")
    if not blocks:
        return [], 0

    col_w = max(b["w"] for b in blocks) + gap
    col_bottom = [0] * cols
    placed: list[dict] = []

    row_x, row_y, row_h = 0, 0, 0

    for block in blocks:
        if mode == "masonry":
            col = col_bottom.index(min(col_bottom))
            x, y = col * col_w, col_bottom[col]
            col_bottom[col] = y + block["h"] + gap
        elif mode == "rows":
            if row_x > 0 and row_x + block["w"] > cols * col_w:
                row_y += row_h + gap
                row_x, row_h = 0, 0
            col = min(row_x // col_w, cols - 1)
            x, y = row_x, row_y
            row_x += block["w"] + gap
            row_h = max(row_h, block["h"])
        else:
            raise ValueError(f"未知的 mode：{mode}")

        placed.append({**block, "x": x, "y": y, "col": col})

    if mode == "masonry":
        height = max(col_bottom) - gap
    else:
        height = row_y + row_h
    return placed, height


def overflow(height: int, page_height: int) -> int:
    """内容高度超出页面多少。返回值大于 0 说明这一页放不下。"""
    return height - page_height


if __name__ == "__main__":
    demo = [
        {"id": "充电", "w": 120, "h": 150},
        {"id": "升压", "w": 120, "h": 64},
        {"id": "振荡", "w": 120, "h": 86},
        {"id": "指示", "w": 120, "h": 64},
    ]
    for mode in ("masonry", "rows"):
        result, total = pack(demo, cols=2, gap=10, mode=mode)
        print(f"--- {mode}，总高 {total} ---")
        for b in result:
            print(f"  {b['id']}  列 {b['col']}  x={b['x']}  y={b['y']}")
