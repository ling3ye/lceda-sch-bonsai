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


def text_width(s, h):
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


def strokes(p):
    for wire in p["wires"]:
        line = wire["line"]
        pts = list(zip(line[::2], line[1::2]))
        for a, b in zip(pts, pts[1:]):
            yield wire["net"], a, b, (wire["width"] or 1) / 2


def position_labels(p):
    """Preserve the electrical attachment while moving the visible ink off the stroke."""
    from draw import on_segment
    from math import ceil
    layout = p["appearance"]
    layout["anchors"] = [row[:] for row in layout["names"]]
    lines = list(strokes(p))
    occupied = [extent(a, b, pad) for _, a, b, pad in lines]
    occupied += [[x, y-h, x+text_width(s,h), y] for x,y,s,h,_ in layout["labels"]]
    for part in p["parts"]:
        occupied.append(part["body"])
        for (x,y), text in zip(part["attrs"], (part["ref"],part["value"])):
            occupied.append([x,y,x+text_width(text,8),y+8])
    for kind, n, x, y in p["flags"]:
        if kind == "Power":
            half = text_width(n, 7) / 2
            occupied.extend(([x-6,y+4,x+6,y+11], [x-half,y+13,x+half,y+20]))
        else:
            occupied.append([x-11,y-20,x+11,y-9])
    for row, anchor in zip(layout["names"], layout["anchors"]):
        n, x, y = row
        width = text_width(n, 7)
        for m,a,b,pad in lines:
            if m != n or not on_segment((x,y),a,b):
                continue
            gap = ceil(pad)
            positions = [(x, y + s, x) for s in (gap + 1, gap, -8 - gap, -7 - gap)]
            # Dense pin rows can use the free space beyond the end of a stub.
            if a[1] == b[1]:
                positions += [(b[0] + gap + 2 if b[0] > a[0] else b[0] - gap - 2 - ceil(width),
                               y - 3, b[0])]
            if "heading" in layout["frames"] and a[1] == b[1] and abs(a[0]-b[0]) == 15:
                positions = positions[-1:] + positions[:-1]
            for u,v,ax in positions:
                box = [u, v, u + width, v + 7]
                if (any(fits(box, f) and fits([ax,y,ax,y], f) for f in layout["frames"].values())
                        and not any(overlap(box, other) for other in occupied)):
                    row[1:] = [u,v]
                    anchor[1] = ax
                    occupied.append(box)
                    break
            break


def check_space(p, paths, report):
    """Estimate text advances for ordinary identifiers. Real glyph ink is checked again on readback."""
    layout = p["appearance"]
    frames = layout["frames"]
    boxes = []
    lines = list(strokes(p))

    def reserve(label, box, panel=None, ignore=None):
        areas = [frames[panel]] if panel else frames.values()
        if not any(fits(box, f) for f in areas):
            report("预计出框", label=label, box=box, panel=panel, frame=frames.get(panel))
        for name, other in boxes:
            if overlap(box, other):
                report("预计符号或文字重叠", label=label, other=name, box=box, otherBox=other)
        boxes.append((label, box))
        for net, a, b, radius in lines:
            if ignore == net and "anchors" not in layout:
                continue
            if overlap(box, extent(a, b, radius if "anchors" in layout else 0.5)):
                report("预计文字压线", label=label, box=box, net=net, segment=[a, b])

    for part in p["parts"]:
        panel = part["panel"]
        reserve(part["ref"], part["body"], panel)
        for (x, y), value in zip(part["attrs"], (part["ref"], part["value"])):
            reserve(value, [x, y, x + text_width(value, 8), y + 8], panel)
    for x, y, s, h, _ in layout["labels"]:
        reserve(s, [x, y - h, x + text_width(s, h), y])
    # Allow for glyphs that extend beyond the estimate beside a switch body.
    key_nets = {row["mid"] for group in p["topology"]["groups"] if group["id"] == "buttons"
                for row in group["rows"]}
    for n, x, y in layout["names"]:
        clearance = 4 if n in key_nets else 0
        reserve(n, [x, y, x + text_width(n, 7) + clearance, y + 7], ignore=n)
    for port in p.get("ports", []):
        x, y = port["at"]
        sign = -1 if port["direction"] == "IN" else 1
        reserve(port["net"], extent([x + 10*sign, y-5], [x + 40*sign, y+5], 0.5), "heading")
    for kind, n, x, y in p["flags"]:
        if kind == "Power":
            half = text_width(n, 7) / 2
            reserve(n, [x - 6, y + 4, x + 6, y + 11])
            reserve(n, [x - half, y + 13, x + half, y + 20])
        else:
            reserve(n, [x - 11, y - 20, x + 11, y - 9])


def check_local(plan, paths, anchors):
    """Require physical paths within converter, indicator and button branches."""
    from draw import wired

    def check(net, refs):
        pins = plan["design"]["nets"][net]["pins"]
        points = [anchors[p] for p in pins if p.split(".")[0] in refs]
        require(len(points) == len(refs) and wired(paths, net, points),
                f"块内支路必须实线连接 {net} {' '.join(refs)}")

    for group in plan["topology"]["groups"]:
        for row in group.get("rows", []):
            if group["id"] == "regulators":
                check(row["output"], [row["coil"], *row["loads"]])
            elif group["id"] == "buttons" and row["mid"] is not None:
                resistor, switch, cap = row["parts"]
                ground = next(n for n, d in plan["design"]["nets"].items() if d["role"] == "ground")
                check(row["signal"], [resistor, cap])
                check(row["mid"], [resistor, switch])
                check(ground, [cap, switch])
            elif group["id"] == "indicators":
                check(row["nets"][1], row["parts"])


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
    nc = set(p["design"].get("noConnect", []))
    require(
        not pins.keys() & nc and pins.keys() | nc == anchors.keys()
        and len(set(map(tuple, anchors.values()))) == len(anchors),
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
    # Independent checks share the same immutable geometry. Structural errors
    # above still stop immediately because later checks depend on valid anchors.
    from guard import Blocked

    issues = []

    def report(reason, **details):
        issues.append(dict(reason=reason, **details))

    try:
        check_local(p, paths, anchors)
    except ValueError as exc:
        report(str(exc))
    check_space(p, paths, report)
    # Split a rail at each T even when the editor merges collinear pieces.
    for (n, x), adjacent in links.items():
        for m, a, b in paths:
            if n == m and on_segment(x, a, b):
                adjacent.update([(n, a), (n, b)])
                links[n, a].add((n, x))
                links[n, b].add((n, x))
    ends = {(n, tuple(anchors[key])) for key, n in pins.items()}
    for pin, point in anchors.items():
        if pin in nc:
            require(not any(on_segment(point, a, b) for _, a, b in paths), "导线触碰 NC " + pin)
            continue
        if (pins[pin], tuple(point)) not in links:
            report("引脚未落在同名线端", pin=pin, net=pins[pin], point=point)
    ports = defaultdict(int)
    for k, n, x, y in p["flags"]:
        require(
            (n, (x, y)) in links
            and k == ("Ground" if p["design"]["nets"][n]["role"] == "ground" else "Power"),
            "电源地符号不符 " + n,
        )
        ports[n, (x, y)] += 1
    for port in p.get("ports", []):
        key = port["net"], tuple(port["at"])
        require(key in links and any(w["net"] == key[0] and w["panel"] == "heading"
                and list(key[1]) in (w["line"][:2], w["line"][-2:]) for w in p["wires"]),
                "跨页端口未接线 " + key[0])
        ends.add(key)
    anchors = layout.get("anchors", layout["names"])
    require(len(anchors) == len(layout["names"]), "网名与锚点数量不符")
    for (n, x, y), (m, u, v) in zip(anchors, layout["names"]):
        require(n == m and abs(x - u) <= text_width(n, 7) + 8 and abs(y - v) <= 13, "网名与锚点不符 " + n)
        hit = next((a for m, a, b in paths if n == m and on_segment((x, y), a, b)), None)
        if hit is None:
            report("标签没有同名导线", net=n, point=[x, y])
        else:
            ports[n, hit] += 1
    if p["channels"]:
        texts = [dict(x=x, y=y, content=t) for x, y, t, *_ in layout["labels"]]
        for issue in check_feedback.check(p["channels"], dict(t=texts, w=p["wires"]), p["design"]):
            report(issue)
    if issues:
        reasons = dict.fromkeys(i["reason"] for i in issues)
        raise Blocked("geometry", "；".join(reasons), issues)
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
