"""单页组合的几何、连接、功能标注及分段线宽检查。"""

from itertools import combinations
from collections import defaultdict
import check_feedback
from check_net_names import endpoints
from groups import require
from lint import overlap, fits


def extent(a, b, pad=0):
    return [min(a[0], b[0]) - pad, min(a[1], b[1]) - pad, max(a[0], b[0]) + pad, max(a[1], b[1]) + pad]


def feedback(plan, texts, lines, nets):
    if plan["channels"]:
        issues = check_feedback.check(plan["channels"], dict(t=texts, w=lines), nets)
        require(not issues, "；".join(issues))


def check_space(p, paths):
    """Estimate text advances for ordinary identifiers. Real glyph ink is checked again on readback."""
    layout = p["appearance"]
    frames = layout["frames"]
    boxes = []

    def reserve(label, box, panel=None, ignore=None):
        areas = [frames[panel]] if panel else frames.values()
        require(any(fits(box, f) for f in areas), "预计出框 " + label)
        for name, other in boxes:
            require(not overlap(box, other), "预计符号或文字重叠 " + name + " / " + label)
        boxes.append((label, box))
        for net, a, b in paths:
            if ignore == net:
                continue
            require(not overlap(box, extent(a, b, 0.5)), "预计文字压线 " + label + " / " + net)

    def width(s, h):
        return h * sum(
            1
            if ord(c) > 127
            else 0.25
            if c in " iIl."
            else 0.5
            if c == "F" or c.isdigit() or c.islower()
            else 0.59
            for c in s
        )

    for part in p["parts"]:
        panel = part["panel"]
        reserve(part["ref"], part["body"], panel)
        for (x, y), value in zip(part["attrs"], (part["ref"], part["value"])):
            reserve(value, [x, y, x + width(value, 8), y + 8], panel)
    for x, y, s, h, _ in layout["labels"]:
        reserve(s, [x, y - h, x + width(s, h), y])
    for n, x, y in layout["names"]:
        reserve(n, [x, y, x + width(n, 7), y + 7], ignore=n)
    for kind, n, x, y in p["flags"]:
        if kind == "Power":
            half = width(n, 7) / 2
            reserve(n, [x - 6, y + 4, x + 6, y + 11])
            reserve(n, [x - half, y + 13, x + half, y + 20])
        else:
            reserve(n, [x - 11, y - 20, x + 11, y - 9])


def preflight(p):
    from draw import line_union, on_segment

    layout = p["appearance"]
    frames = layout["frames"]
    require(frames and layout["labels"] and not p["topology"]["pending"], "缺功能框或存在待定分组")
    for f in frames.values():
        require(fits(f, [20, 20, 1145, 805]) and not overlap(f, [450, 20, 1145, 210]), "模块未避开图签")
    for a, b in combinations(frames.values(), 2):
        require(not overlap(a, b), "功能框重叠")
    line_union(p["wires"])
    require(
        {r for g in p["topology"]["groups"] for r in g["members"]} == set(p["design"]["parts"]),
        "拓扑未覆盖设计",
    )
    require(
        len(p["channels"])
        == sum(len(g["rows"]) for g in p["topology"]["groups"] if g["id"] == "regulators"),
        "缺少反馈核验通道",
    )
    pins = endpoints(p["design"])
    anchors = {}
    bodies = {}
    for part in p["parts"]:
        r = part["ref"]
        require(all(v % 10 == 0 for v in part["at"]), "符号原点不在 10 格点 " + r)
        require(r not in bodies and fits(part["body"], frames[part["panel"]]), "器件重复或越界 " + r)
        bodies[r] = part["body"]
        for num, pt in part["pins"].items():
            anchors[r + "." + num] = pt
    require(
        pins.keys() == anchors.keys() and len(set(map(tuple, anchors.values()))) == len(pins),
        "引脚覆盖不符或重叠",
    )
    for r, t in combinations(bodies, 2):
        require(not overlap(bodies[r], bodies[t]), "符号重叠 " + r + " " + t)
    paths = []
    links = defaultdict(set)
    for w in p["wires"]:
        n = w["net"]
        points = list(zip(w["line"][::2], w["line"][1::2]))
        for a, b in zip(points, points[1:]):
            box = extent(a, b, (w["width"] or 1) / 2)
            require(fits(box, frames[w["panel"]]), "导线越界 " + n)
            for r, body in bodies.items():
                require(not overlap(box, body), "导线穿过 " + r + " " + n)
            for m, c, d in paths:
                if n != m:
                    require(not overlap(extent(a, b), extent(c, d), True), "异网相交 " + n + " " + m)
            paths.append((n, a, b))
            links[n, a].add((n, b))
            links[n, b].add((n, a))
    check_space(p, paths)
    # Split a rail at each T even when the editor merges collinear pieces.
    for (n, x), adjacent in links.items():
        for m, a, b in paths:
            if n == m and on_segment(x, a, b):
                adjacent.update([(n, a), (n, b)])
                links[n, a].add((n, x))
                links[n, b].add((n, x))
    ends = {(pins[key], tuple(a)) for key, a in anchors.items()}
    require(ends <= links.keys(), "引脚未落在同名线端 " + str(ends - links.keys()))
    ports = defaultdict(int)
    for k, n, x, y in p["flags"]:
        require(
            (n, (x, y)) in links
            and k == ("Ground" if p["design"]["nets"][n]["role"] == "ground" else "Power"),
            "电源地符号不符 " + n,
        )
        ports[n, (x, y)] += 1
    for n, x, y in layout["names"]:
        hit = next((a for m, a, b in paths if n == m and on_segment((x, y), a, b)), None)
        require(hit is not None, "标签没有同名导线 " + n)
        ports[n, hit] += 1
    unseen = set(links)
    while unseen:
        queue = [next(iter(unseen))]
        block = set()
        while queue:
            v = queue.pop()
            if v in block:
                continue
            block.add(v)
            queue.extend(links[v] - block)
        unseen -= block
        require(
            block & ends and sum(ports[v] for v in block) == 1,
            "局部实线缺引脚或边界标识不唯一 " + str(v),
        )
    feedback(
        p, [dict(x=x, y=y, content=t) for x, y, t, *_ in layout["labels"]], p["wires"], p["design"]
    )


def audit(raw, p):
    from draw import line_union

    objs = raw["objects"]
    wires = [r for r in objs.values() if r["kind"] == "Wire"]
    desired = [dict(net=(w["net"], w["width"]), line=w["line"]) for w in p["wires"]]
    actual = [dict(net=(w["net"], w["level"]), line=w["line"]) for w in raw["rendered"]]
    require(
        len({w["id"] for w in raw["rendered"]})
        == len(actual)
        == sum(len(w["Line"]) // 4 for w in wires),
        "导出线段遗漏或重复",
    )
    require(line_union(desired) == line_union(actual), "导出逐段线宽与计划不符")
    texts = [
        dict(x=r["X"], y=r["Y"], content=r["Content"]) for r in objs.values() if r["kind"] == "Text"
    ]
    feedback(p, texts, [dict(net=r["Net"], line=r["Line"]) for r in wires], raw["netlist"])
    from appearance import audit as visual

    return visual(raw, p)
