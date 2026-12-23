"""外框布局与可选逐组移动预演。原点和输出为 EDA 坐标，pack 内部向下。"""

import argparse
import json
from html import escape
from pathlib import Path

from groups import read, require
from islands import point
from measure import bounds, dump, measure, parent, visible
from pack import pack
from translate import shift, translated


def overlap(a, b, touch=False):
    dx = min(a[2], b[2]) - max(a[0], b[0])
    dy = min(a[3], b[3]) - max(a[1], b[1])
    return min(dx, dy) >= 0 if touch else min(dx, dy) > 0


def fits(b, area):
    return area[0] <= b[0] and area[1] <= b[1] and b[2] <= area[2] and b[3] <= area[3]


def box(v):
    return bounds(dict(PrimitiveId="区域", box=v))


def grid_candidates(goal, edges):
    """A nearest legal interval endpoint must occur at the target or an obstacle edge."""
    from math import floor

    values = set()
    for v in [goal, *edges]:
        base = floor(v / 10) * 10
        values.update((base - 10, base, base + 10))
    return sorted(values, key=lambda v: (abs(v - goal), abs(v), v))


def place(old, target, area, blocks, exclusions, gap):
    """Keep exact bounds. Snap only the translation, never the individual objects."""
    l, b, r, t = old
    x, y = target[0] - l, target[1] - t
    forbidden = [[a - gap, c - gap, d + gap, e + gap] for a, c, d, e in blocks]
    boxes = forbidden + exclusions
    xs = grid_candidates(
        x, [area[0] - l, area[2] - r] + [v for a, _, c, _ in boxes for v in (a - r, c - l)]
    )
    ys = grid_candidates(
        y, [area[1] - b, area[3] - t] + [v for _, a, _, c in boxes for v in (a - t, c - b)]
    )
    best = None
    for dx in xs:
        if best and (dx - x) ** 2 > best[0]:
            break
        if l + dx < area[0] or r + dx > area[2]:
            continue
        for dy in ys:
            score = (dx - x) ** 2 + (dy - y) ** 2
            if best and score >= best[0]:
                break
            if b + dy < area[1] or t + dy > area[3]:
                continue
            rect = shift(old, [dx, dy])
            if any(overlap(rect, o, gap == 0) for o in forbidden) or any(
                overlap(rect, o, True) for o in exclusions
            ):
                continue
            best = score, dx, dy
            break
    return list(best[1:]) if best else [xs[0], ys[0]]


def lint(plan, obstacles=()):
    area = box(plan["area"])
    left, bottom, right, top = area
    x, y = point(plan.get("origin", [left, top]))
    gap = point([plan["gap"], 0])[0]
    require(gap >= 0, "负间距")
    groups = {g["id"]: g for g in plan["groups"]}
    reserved = [box(r) for r in plan["reserved"]]
    exclusions = reserved + list(obstacles)
    fixed = [g["measured"]["frame"] for g in groups.values() if g.get("locked")]
    blocks = [
        dict(id=k, w=g["measured"]["w"], h=g["measured"]["h"], band=g.get("band", k))
        for k, g in groups.items()
        if not g.get("locked")
    ]
    placed, _ = pack(blocks, plan.get("cols", 2), gap, plan["mode"], right - x)
    deltas, tails, issues = {}, {}, []
    for p in placed:
        gid = p["id"]
        old = groups[gid]["measured"]["frame"]
        target = [x + p["x"], y - p["y"]]
        if plan["mode"] == "bands" and p["col"] in tails:
            prev = tails[p["col"]]
            target = [prev[0], prev[1] - gap]
        delta = place(old, target, area, fixed, exclusions, gap)
        deltas[gid] = delta
        new = shift(old, delta)
        if plan["mode"] == "bands" and p["col"] in tails:
            if abs(new[0] - prev[0]) > 5 or new[3] > prev[1] - gap:
                issues.append([gid, "同带顺序或左边界无法保持", p["col"]])
        tails[p["col"]] = new
        fixed.append(new)

    moves = []
    for gid, g in groups.items():
        m = g["measured"]
        old = m["frame"]
        delta = deltas.get(gid, [0, 0])
        rect = shift(old, delta)
        l, b, r, t = rect
        for axis, amount in (
            ("超宽", m["w"] - (right - left)),
            ("超高", m["h"] - (top - bottom)),
            ("左", left - l),
            ("右", r - right),
            ("上", t - top),
            ("下", bottom - b),
        ):
            if amount > 0:
                issues.append([gid, axis, amount])
        for region in reserved:
            if overlap(rect, region, True):
                issues.append([gid, "标题栏", region])
        if not g.get("locked"):
            for region in obstacles:
                if overlap(rect, region, True):
                    issues.append([gid, "外部图元", region])
        for other in moves:
            a = other["to"]
            if overlap(rect, a, True):
                issues.append(
                    [gid, "锁区重叠" if g.get("locked") or other["locked"] else "重叠", other["id"]]
                )
            elif overlap([l - gap, b - gap, r + gap, t + gap], a):
                issues.append([gid, "间距不足", other["id"]])
        moves.append(dict(id=gid, locked=g.get("locked", False), original=old, to=rect, delta=delta))
    return dict(
        mode=plan["mode"],
        area=area,
        reserved=reserved,
        moves=moves,
        issues=issues,
        unit="10mil",
        scope="仅模块外框",
    )


def preflight(raw, plan, design=None):
    """Choose a deterministic legal layout unless the design fixes a mode."""
    import guard
    guard.require_layout(raw, plan, design)
    if plan.get("mode", "auto") != "auto":
        return _simulate(raw, plan, design)
    reports = []
    for mode in ("bands", "rows", "masonry"):
        report = _simulate(raw, plan, design, mode)
        boxes = [m["to"] for m in report["moves"]]
        # Keep a functional band in one column, then minimise occupied height and travel.
        columns = {}
        for g, m in zip(plan["groups"], report["moves"]):
            if "band" in g:
                columns.setdefault(g["band"], []).append(m["to"][0])
        split = sum(max(xs) - min(xs) > 5 for xs in columns.values())
        height = max(b[3] for b in boxes) - min(b[1] for b in boxes)
        travel = sum(abs(d) for m in report["moves"] for d in m["delta"])
        reports.append(((len(report["issues"]), split, height, travel), report))
    score, best = min(reports, key=lambda item: item[0])
    best["selection"] = dict(
        automatic=True, feasible=not best["issues"], score=score,
        criteria=["issues", "splitBands", "height", "travel"],
        candidates={r["mode"]: s for s, r in reports},
    )
    return best


def _simulate(raw, plan, design, mode=None):
    """Simulate legal one-at-a-time moves, including intermediate collisions and anchors."""
    from copy import deepcopy

    from emit import preview
    from evidence import verified

    import guard
    guard.require_layout(raw, plan, design)
    if mode is not None:
        plan = dict(plan, mode=mode)
    measured = measure(raw, plan)
    if design is None:
        return lint(measured)
    verified(raw, design)
    outside = set(plan["outside"])
    obstacles = [
        bounds(r)
        for k, r in raw["objects"].items()
        if visible(r) and (k in outside or (r["kind"] == "Attribute" and parent(r) in outside))
    ]
    report = lint(measured, obstacles)
    report.update(scope="移动预演未通过", order=[])
    if report["issues"]:
        return report
    scene = deepcopy(raw)
    pending = {m["id"]: m["delta"] for m in report["moves"] if any(m["delta"])}
    while pending:
        failures = []
        for gid, delta in list(pending.items()):
            try:
                action = preview(scene, plan, gid, "move", delta=delta)
            except (ValueError, KeyError, TypeError) as exc:
                failures.append([gid, "移动受阻", str(exc)])
                continue
            for k in action["keys"]:
                scene["objects"][k] = translated(scene["objects"][k], delta)
            report["order"].append(gid)
            del pending[gid]
            break
        else:
            report.update(issues=failures, order=[])
            return report
    # The final simulated bounds must be the bounds shown to the reader.
    final = measure(scene, plan)
    for g, m in zip(final["groups"], report["moves"]):
        require(
            all(abs(a - b) < 1e-7 for a, b in zip(g["measured"]["frame"], m["to"])),
            f"{g['id']} 预演边界与目标不符",
        )
    report["scope"] = "移动预演通过"
    return report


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
        f'<text x="{x}" y="{-t - 18}" fill="#475569">{report["scope"]} · {report["mode"]} · 10 mil</text>',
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
    p.add_argument("--design", type=Path)
    args = p.parse_args()
    import guard

    def perform():
        guard.check_output(args.out)
        guard.check_output(args.svg)
        result = preflight(*inputs)
        dump(result, args.out)
        with args.svg.open("x") as f:
            f.write(svg(result))
        return result

    try:
        inputs = (read(args.raw), read(args.plan), read(args.design) if args.design else None)
        print(json.dumps(guard.execute(args.raw, "layout", inputs, perform), ensure_ascii=False))
    except Exception as exc:
        raise SystemExit(f"停止任务，禁止重试或修改技能 {exc}") from None
