"""整页排块：把量好尺寸的块排到图纸上。

纯函数，不依赖 EDA，可以离线测试。输入的 w 和 h 必须是读回的真实边界，
不是估算值。

用法：
    python3 scripts/pack.py            # 跑自带的两个小例子
"""

from __future__ import annotations


def pack(blocks: list[dict], cols: int = 2, gap: int = 40,
         mode: str = "masonry",
         page_width: int | None = None) -> tuple[list[dict], int]:
    """给每个块算出左上角坐标。

    blocks: [{"id": ..., "w": ..., "h": ...}]，已按信号顺序排好
    mode:
        masonry  瀑布流：每块放进当前最矮的一列。省纸，但后面的块可能排到
                 前面块的左边。
        rows     同行顶对齐，放满一行换行。阅读顺序严格，矮块下面会留空白。
        bands    功能带：同一 band 的块占一列，自上而下堆叠；band 按首次
                 出现的顺序从左到右排。相关的块不会被打散。cols 不参与。
    page_width: rows 按页宽和列数换行，bands 整带换行。
    返回 (带 x、y、col 的块列表, 内容总高度)
    """
    if cols < 1:
        raise ValueError("cols 至少为 1")
    if not blocks:
        return [], 0

    if mode == "bands":
        return _pack_bands(blocks, gap, page_width)
    if mode not in ("masonry", "rows"):
        raise ValueError(f"未知的 mode：{mode}")

    col_w = max(b["w"] for b in blocks) + gap
    col_bottom = [0] * cols
    placed: list[dict] = []

    row_x, row_y, row_h, row_count = 0, 0, 0, 0

    for block in blocks:
        if mode == "masonry":
            col = col_bottom.index(min(col_bottom))
            x, y = col * col_w, col_bottom[col]
            col_bottom[col] = y + block["h"] + gap
        else:
            if row_count == cols or (row_count and page_width is not None and row_x + block["w"] > page_width):
                row_y += row_h + gap
                row_x, row_h, row_count = 0, 0, 0
            col = row_count
            row_count += 1
            x, y = row_x, row_y
            row_x += block["w"] + gap
            row_h = max(row_h, block["h"])

        placed.append({**block, "x": x, "y": y, "col": col})

    if mode == "masonry":
        height = max(col_bottom) - gap
    else:
        height = row_y + row_h
    return placed, height


def _pack_bands(blocks: list[dict], gap: int,
                page_width: int | None) -> tuple[list[dict], int]:
    """功能带排块。band 相同的块进同一列，列宽取带内最宽的块。"""
    bands: dict[object, list[dict]] = {}
    for block in blocks:
        bands.setdefault(block.get("band", 0), []).append(block)

    placed: list[dict] = []
    x, row_top, row_h = 0, 0, 0

    for col, group in enumerate(bands.values()):
        col_w = max(b["w"] for b in group)
        if page_width is not None and x > 0 and x + col_w > page_width:
            row_top += row_h + gap
            x, row_h = 0, 0
        y = row_top
        for block in group:
            placed.append({**block, "x": x, "y": y, "col": col})
            y += block["h"] + gap
        row_h = max(row_h, y - gap - row_top)
        x += col_w + gap

    height = max((p["y"] + p["h"] for p in placed), default=0)
    return placed, height


def overflow(height: int, page_height: int) -> int:
    """内容高度超出页面多少。返回值大于 0 说明这一页放不下。"""
    return height - page_height


if __name__ == "__main__":
    demo = [
        {"id": "充电", "w": 120, "h": 150, "band": 0},
        {"id": "升压", "w": 120, "h": 64, "band": 0},
        {"id": "振荡", "w": 120, "h": 86, "band": 1},
        {"id": "指示", "w": 120, "h": 64, "band": 1},
    ]
    for mode in ("masonry", "rows", "bands"):
        result, total = pack(demo, cols=2, gap=10, mode=mode)
        print(f"--- {mode}，总高 {total} ---")
        for b in result:
            print(f"  {b['id']}  列 {b['col']}  x={b['x']}  y={b['y']}")
