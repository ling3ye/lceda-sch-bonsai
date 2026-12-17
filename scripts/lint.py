"""只预览外框。原点和输出为 EDA 坐标，pack 内部向下。"""

import argparse
import json
from html import escape
from pathlib import Path

from groups import read, require
from islands import point
from measure import bounds, dump, measure
from pack import pack


def overlap(a, b, touch=False):
    dx = min(a[2], b[2]) - max(a[0], b[0])
    dy = min(a[3], b[3]) - max(a[1], b[1])
    return min(dx, dy) >= 0 if touch else min(dx, dy) > 0


def fits(b, area):
    return area[0] <= b[0] and area[1] <= b[1] and b[2] <= area[2] and b[3] <= area[3]


def box(v):
    return bounds(dict(PrimitiveId="区域", box=v))


def lint(plan):
    left, bottom, right, top = box(plan["area"])
    x, y = point(plan.get("origin", [left, top]))
    point([plan["gap"], 0])
    require(plan["gap"] >= 0, "负间距")
    blocks, moves, issues = [], [], []
    for g in plan["groups"]:
        m = g["measured"]
        if not g.get("locked"):
            blocks.append(dict(id=g["id"], w=m["w"], h=m["h"], band=g.get("band", g["id"])))
    placed, _ = pack(blocks, plan.get("cols", 2), plan["gap"], plan["mode"], right - x)
    starts = {b["id"]: (x + b["x"], y - b["y"]) for b in placed}
    for g in plan["groups"]:
        gid, m = g["id"], g["measured"]
        old = m["frame"]
        l, t = starts.get(gid, (old[0], old[3]))
        b = [l, t - m["h"], l + m["w"], t]
        for axis, delta in (
            ("超宽", m["w"] - (right - left)),
            ("超高", m["h"] - (top - bottom)),
            ("左", left - l),
            ("右", b[2] - right),
            ("上", t - top),
            ("下", bottom - b[1]),
        ):
            if delta > 0:
                issues.append([gid, axis, delta])
        for region in plan["reserved"]:
            if overlap(b, box(region)):
                issues.append([gid, "标题栏", region])
        for other in moves:
            if overlap(b, other["to"]):
                issues.append(
                    [gid, "锁区重叠" if g.get("locked") or other["locked"] else "重叠", other["id"]]
                )
        moves.append(
            dict(
                id=gid,
                locked=g.get("locked", False),
                original=old,
                to=b,
                delta=[l - old[0], t - old[3]],
            )
        )
    return dict(
        mode=plan["mode"],
        area=plan["area"],
        reserved=plan["reserved"],
        moves=moves,
        issues=issues,
        unit="10mil",
        scope="仅模块外框",
    )


def svg(report):
    shapes = [(report["area"], "", "#94a3b8", "white")]
    shapes.extend((b, "TITLE", "#bb633b", "#fff2de") for b in report["reserved"])
    bad = {i[0] for i in report["issues"]}
    for m in report["moves"]:
        color = "#b91c1c" if m["id"] in bad else "#4d5987" if m["locked"] else "#03766e"
        shapes.append(
            (
                m["to"],
                m["id"] + (" · LOCK" if m["locked"] else ""),
                color,
                "#eef1fa" if m["locked"] else "#eafff8",
            )
        )
    x, y, r, t = [fn(b[0][i] for b in shapes) for i, fn in enumerate((min, min, max, max))]
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x - 20} {-t - 52} {r - x + 40} {t - y + 72}">',
        f'<text x="{x}" y="{-t - 18}" fill="#475569">仅模块外框 · {report["mode"]} · 10 mil</text>',
    ]
    for (l, b, right, top), label, stroke, fill in shapes:
        out.append(
            f'<rect x="{l}" y="{-top}" width="{right - l}" height="{top - b}" '
            f'fill="{fill}" stroke="{stroke}" stroke-width="2" rx="4"/>'
        )
        out.append(f'<text x="{l + 10}" y="{-top + 23}" fill="{stroke}">{escape(label)}</text>')
    return "\n".join(out + ["</svg>"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dry-run", required=True, action="store_true")
    for k in ("plan", "raw", "out", "svg"):
        p.add_argument("--" + k, required=True, type=Path)
    args = p.parse_args()
    report = lint(measure(read(args.raw), read(args.plan)))
    dump(report, args.out)
    with args.svg.open("x") as f:
        f.write(svg(report))
    print(json.dumps(report, ensure_ascii=False))
    raise SystemExit(int(bool(report["issues"])))
