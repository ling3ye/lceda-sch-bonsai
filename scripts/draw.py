"""Explicit indicator design → deterministic geometry. No library selection or circuit inference."""

import math
import re
import sys
from copy import deepcopy

import acceptance
import appearance
import guard
import widths as policy
from evidence import verified
from groups import require
from lint import fits, overlap
from preview import svg


def pinmap(mapping):
    pins = mapping["geometry"]["pins"]
    result = {p["pinNumber"]: p for p in pins}
    require(len(result) == len(pins) == 2, "仅支持两个明确引脚")
    return result


def on_segment(p, a, b):
    return (a[0] == b[0] == p[0] and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])) or (
        a[1] == b[1] == p[1] and min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
    )


def check_lines(lines, anchors, nets):
    """Reject routes that touch another net's pin; prove each intended net is physically joined."""
    segments = []
    for w in lines:
        pts = list(zip(w["line"][::2], w["line"][1::2]))
        segments.extend((w["net"], a, b) for a, b in zip(pts, pts[1:]))
    owners = {p: n for n, ps in nets.items() for p in ps}
    for n, a, b in segments:
        for pin, p in anchors.items():
            require(not on_segment(p, a, b) or owners[pin] == n, "导线穿过其他网络引脚 " + pin)
        for m, c, d in segments:
            if n != m:
                require(
                    not any(on_segment(p, a, b) for p in (c, d))
                    and not any(on_segment(p, c, d) for p in (a, b)),
                    "不同网络在线端相交",
                )
    for n, ps in nets.items():
        require(wired(segments, n, [anchors[p] for p in ps], whole=True), n + " 计划导线不连通")


def wired(segments, net, anchors, *, whole=False):
    """Trace same-net endpoints and T joins. Pure crossings never join two paths."""
    points = {tuple(xy) for xy in anchors}
    require(len(points) >= 2, "缺独立支路端点 " + net)
    lines = [(tuple(a), tuple(b)) for n, a, b in segments if n == net]
    graph = {p: set() for line in lines for p in line}
    if not points <= graph.keys():
        return False
    for a, b in lines:
        touched = [p for p in graph if on_segment(p, a, b)]
        for p in touched:
            graph[p].update(touched)
    seen = set()
    pending = [next(iter(points))]
    while pending:
        p = pending.pop()
        if p not in seen:
            seen.add(p)
            pending.extend(graph[p] - seen)
    return (set(graph) if whole else points) <= seen


def plan(spec, mappings, occupied=None):
    guard.require_inputs(spec, mappings, "preview", "build", "verify", "sheet-check")
    if spec.get("schema") == "topology-v1":
        from composition import plan as compose

        return compose(spec, mappings, occupied)
    return _indicator(spec, mappings, occupied)


def _indicator(spec, mappings, occupied=None):
    guard.require_inputs(spec, mappings, "preview", "build", "verify", "sheet-check")
    require(spec.get("input"), "缺明确输入信息")
    require(spec.get("led_polarity") == {"anode": "1", "cathode": "2"}, "缺 LED 极性映射或脚号交换")
    channels = spec["channels"]
    require(1 <= len(channels) <= 8, "仅支持 1～8 路")
    require(set(spec["library"]) == {"connector", "capacitor", "resistor", "led"}, "缺器件库映射")
    lib = {role: deepcopy(mappings[key]) for role, key in spec["library"].items()}
    for role, m in lib.items():
        require(
            m["device"]["uuid"]
            and m["device"]["libraryUuid"]
            and m["device"]["symbol"]["uuid"] == m["geometry"]["uuid"],
            "库身份不符",
        )
        require(set(pinmap(m)) == {"1", "2"}, "脚号不符")
    require(
        {n: p["pinName"] for n, p in pinmap(lib["led"]).items()} == {"1": "A", "2": "C"},
        "LED 库极性不符",
    )
    power, ground = spec["shared"]["power"], spec["shared"]["ground"]
    require(
        power != ground and all(isinstance(n, str) and n.strip() == n and n for n in [power, ground]),
        "共享轨冲突",
    )
    mids = [c["mid"] for c in channels]
    require(
        all(
            isinstance(n, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", n)
            for n in [power, ground, *mids]
        ),
        "需要明确且有效的网络名",
    )
    require(len(set(mids)) == len(mids) and not set(mids) & {power, ground}, "通道私网重名或复用共享轨")
    parts, nets, placements, anchors, mapping = {}, {power: [], ground: []}, [], {}, []

    def add(role, ref, value, at, rotation, mirror=False, override=None):
        require(
            isinstance(ref, str) and re.fullmatch(r"[A-Za-z]+[0-9]+", ref) and ref not in parts,
            "位号重名或无效",
        )
        require(isinstance(value, str) and bool(value.strip()), "缺参数值")
        m = mappings[override] if override else lib[role]
        pins = deepcopy(pinmap(m))
        rad = math.radians(rotation)
        require(
            m["device"]["symbol"]["uuid"] == m["geometry"]["uuid"] and set(pins) == {"1", "2"},
            "例外库身份或脚号不符",
        )
        require(all(math.isfinite(p[k]) for p in pins.values() for k in ("x", "y")), "库引脚坐标缺失")
        if role in ("resistor", "capacitor"):
            require(
                m["device"]["otherProperty"].get("Value") == value,
                ref + " 参数与库标称值不符，需明确例外库映射",
            )
        if mirror:
            for pin in pins.values():
                pin["x"] = -pin["x"]
        pts = {
            n: [
                round(at[0] + p["x"] * math.cos(rad) - p["y"] * math.sin(rad), 8),
                round(at[1] + p["x"] * math.sin(rad) + p["y"] * math.cos(rad), 8),
            ]
            for n, p in pins.items()
        }
        anchors.update({ref + "." + n: xy for n, xy in pts.items()})
        parts[ref] = {
            "unit": m["device"]["symbol"]["name"] + ".1",
            "value": value,
            "source": "Value" if role in ("resistor", "capacitor") else "Name",
            "pins": [[n, p["pinName"]] for n, p in pins.items()],
        }
        placements.append(
            dict(
                role=role,
                ref=ref,
                value=value,
                at=at,
                rotation=rotation,
                mirror=mirror,
                device=m["device"],
                geometry=m["geometry"],
                pins=pts,
            )
        )

    first = 650
    # Adjacent rows must accommodate the tallest body and its ref/value labels.
    symbols = [lib["led"], lib["resistor"]] + [
        mappings[c["resistor_library"]] for c in channels if c.get("resistor_library")
    ]
    heights = [m["geometry"]["bodyBBox"] for m in symbols]
    pitch = max(50, 10 * math.ceil((max(b["maxY"] - b["minY"] for b in heights) + 24) / 10))
    add("connector", spec["connector"], "2P", [200, 680], 0, True)
    add("capacitor", spec["capacitor"], "100nF", [300, 680], 270)
    nets[power] += [spec["connector"] + ".1", spec["capacitor"] + ".1"]
    nets[ground] += [spec["connector"] + ".2", spec["capacitor"] + ".2"]
    for i, c in enumerate(channels):
        require(
            {"resistor", "led", "mid", "value"}
            <= set(c)
            <= {"resistor", "led", "mid", "value", "resistor_library"},
            "通道拓扑例外不支持，需明确新模板",
        )
        y = first - i * pitch
        add("resistor", c["resistor"], c["value"], [450, y], 0, override=c.get("resistor_library"))
        add("led", c["led"], "LED", [550, y + 10], 0)
        nets[power].append(c["resistor"] + ".1")
        nets[ground].append(c["led"] + ".2")
        nets[c["mid"]] = [c["resistor"] + ".2", c["led"] + ".1"]
        mapping.append(
            dict(
                channel=i + 1,
                y=y,
                **c,
                pins={
                    p: n
                    for n, ps in nets.items()
                    for p in ps
                    if p.split(".")[0] in [c["resistor"], c["led"]]
                },
            )
        )
    actual = spec["nets"]
    require(
        set(actual) == set(nets)
        and all(
            len(actual[n]) == len(set(actual[n])) and set(actual[n]) == set(ps)
            for n, ps in nets.items()
        ),
        "设计连接表与模板逐脚不符（含 LED 极性）",
    )
    owners = deepcopy(spec.get("owners", {"nets": actual, "interfaces": spec.get("interfaces", [])}))
    acceptance.names(owners, {"nets": nets})
    occupied = occupied or {"refs": [], "nets": []}
    require(
        not set(parts) & set(occupied["refs"]) and not set(nets) & set(occupied["nets"]), "目标工程重名"
    )
    widths = spec.get("widths", {})
    require(set(widths) <= set(nets), "线宽网络未知")
    for n, w in widths.items():
        require(
            type(w.get("level")) is int
            and 1 <= w["level"] <= 10
            and w.get("source")
            and w.get("version"),
            "线宽缺来源、版本或等级越界",
        )
    lines = []

    def wire(n, pts):
        require(
            len(pts) >= 2
            and all(a != b and (a[0] == b[0] or a[1] == b[1]) for a, b in zip(pts, pts[1:])),
            "非正交或零长度线",
        )
        lines.append(
            dict(net=n, line=[v for p in pts for v in p], width=widths.get(n, {}).get("level"))
        )

    # Rails are continuous physical wires, branches land at real pin anchors.
    lowest = first - (len(channels) - 1) * pitch
    bottom = lowest - 40
    appearance_plan = appearance.decoration(mapping, bottom)
    wire(power, [[390, 720], [390, lowest]])
    wire(ground, [[610, first], [610, bottom]])
    for c in channels:
        a = anchors[c["resistor"] + ".1"]
        b = anchors[c["led"] + ".2"]
        wire(power, [[390, a[1]], a])
        wire(ground, [b, [610, b[1]]])
        wire(c["mid"], [anchors[c["resistor"] + ".2"], anchors[c["led"] + ".1"]])
    a = anchors[spec["connector"] + ".1"]
    wire(power, [a, [a[0], 720], [300, 720]])
    a = anchors[spec["connector"] + ".2"]
    wire(ground, [a, [250, a[1]], [250, 630], [300, 630]])
    a = anchors[spec["capacitor"] + ".1"]
    wire(power, [a, [300, 720], [390, 720]])
    a = anchors[spec["capacitor"] + ".2"]
    wire(ground, [a, [300, bottom], [610, bottom]])
    check_lines(lines, anchors, nets)
    bodies = {}
    for p in placements:
        b = p["geometry"]["bodyBBox"]
        rad = math.radians(p["rotation"])
        corners = []
        for x in (b["minX"], b["maxX"]):
            for y in (b["minY"], b["maxY"]):
                mx = -x if p["mirror"] else x
                corners.append(
                    [
                        p["at"][0] + mx * math.cos(rad) - y * math.sin(rad),
                        p["at"][1] + mx * math.sin(rad) + y * math.cos(rad),
                    ]
                )
        left, right = min(c[0] for c in corners), max(c[0] for c in corners)
        bottom_box, top = min(c[1] for c in corners), max(c[1] for c in corners)
        require(
            all(math.isfinite(v) for v in [left, right, bottom_box, top])
            and left < right
            and bottom_box < top,
            "缺真实本体边界",
        )
        body = [left, bottom_box, right, top]
        require(fits(body, appearance_plan["frame"]), "器件越界 " + p["ref"])
        for ref, other in bodies.items():
            require(not overlap(body, other), "符号本体重叠 " + p["ref"] + " " + ref)
        bodies[p["ref"]] = body
        for w in lines:
            pts = list(zip(w["line"][::2], w["line"][1::2]))
            for a, z in zip(pts, pts[1:]):
                hit = (
                    a[1] == z[1]
                    and bottom_box < a[1] < top
                    and max(min(a[0], z[0]), left) < min(max(a[0], z[0]), right)
                ) or (
                    a[0] == z[0]
                    and left < a[0] < right
                    and max(min(a[1], z[1]), bottom_box) < min(max(a[1], z[1]), top)
                )
                require(not hit, "计划导线穿过符号本体 " + p["ref"])
    design = dict(
        parts=parts,
        nets={
            n: dict(pins=ps, role="power" if n == power else "ground" if n == ground else "signal")
            for n, ps in nets.items()
        },
    )
    wp = policy.indicator_plan(lines, widths, design) if set(widths) == set(nets) else None
    return dict(
        schema=3,
        appearance=appearance_plan,
        owners=owners,
        widthPlan=wp,
        legend=policy.legend(wp) if wp else None,
        design=design,
        parts=placements,
        wires=lines,
        channels=mapping,
        flags=[["Power", power, 390, 720], ["Ground", ground, 610, bottom]],
        pending=["电压、设计电流、PCB 物理线宽待核"]
        + [n + " 显示线宽使用客户端默认，未定级" for n in nets if n not in widths],
    )


def line_union(lines):
    """Compare occupied collinear intervals; client may split and reorder groups."""
    groups = {}
    for w in lines:
        pts = list(zip(w["line"][::2], w["line"][1::2]))
        for a, b in zip(pts, pts[1:]):
            require(a != b and (a[0] == b[0] or a[1] == b[1]), "实际导线非正交或零长度")
            vertical = a[0] == b[0]
            key = (w["net"], vertical, a[0] if vertical else a[1])
            axis = 1 if vertical else 0
            groups.setdefault(key, []).append(sorted([a[axis], b[axis]]))
    result = {}
    for key, ranges in groups.items():
        merged = []
        for a, b in sorted(ranges):
            require(not merged or a >= merged[-1][1], f"重复或部分重叠导线 {key} 区间 {a}..{b}")
            if merged and a == merged[-1][1]:
                merged[-1][1] = max(b, merged[-1][1])
            else:
                merged.append([a, b])
        result[key] = merged
    return result


def audit(raw, planned, *, book=None):
    if planned.get("schema") == 5:
        from sheet_build import audit as audit_sheets
        return audit_sheets(raw, planned)
    acceptance.ready(planned)
    policy.audit_legend(planned["widthPlan"], list(raw["objects"].values()))
    if not book:
        acceptance.names(planned["owners"], raw["netlist"])
    view = verified(raw, planned["design"], appearance=planned["appearance"], book=book)
    actual_lines = []
    for row in raw["objects"].values():
        if row["kind"] != "Wire":
            continue
        line = row["Line"]
        require(isinstance(line, list) and len(line) % 4 == 0, "实际线段格式不符")
        actual_lines.extend(dict(net=row["Net"], line=line[i : i + 4]) for i in range(0, len(line), 4))
    require(line_union(actual_lines) == line_union(planned["wires"]), "实际导线几何与计划不同")
    anchors = {p["ref"] + "." + n: xy for p in planned["parts"] for n, xy in p["pins"].items()}
    if planned["schema"] == 3:
        check_lines(actual_lines, anchors, {n: v["pins"] for n, v in planned["design"]["nets"].items()})
    rows = {r["Designator"]: r for r in raw["objects"].values() if r.get("ComponentType") == "part"}
    for p in planned["parts"]:
        r = rows[p["ref"]]
        if p.get("dnp"):
            require(r["AddIntoBom"] is False and r["AddIntoPcb"] is True,
                    p["ref"] + " 空贴件须保留 PCB 焊位且不计入 BOM")
        require([r["X"], r["Y"]] == p["at"], p["ref"] + " 放置不符")
        require(
            r["Component"]["name"] == p["device"]["name"]
            and r["Footprint"]["name"] == p["device"]["footprint"]["name"],
            p["ref"] + " 库或封装不符",
        )
        require(
            {x["pinNumber"]: [x["x"], x["y"]] for x in r["pins"]} == p["pins"],
            p["ref"] + " 真实锚点不符",
        )
    for w in planned["wires"] if planned["schema"] == 3 else []:
        matches = [r for r in raw["objects"].values() if r["kind"] == "Wire" and r["Net"] == w["net"]]
        require(matches and all(r["LineWidth"] == w["width"] for r in matches), "线宽回读不符")
    if planned["schema"] == 4:
        from composite_audit import audit as verify_composite

        visual = verify_composite(raw, planned)
    else:
        visual = appearance.audit(raw, planned)
    return dict(
        status="一致",
        appearance=visual,
        parts=len(rows),
        pins=sum(len(p["pins"]) for p in view["parts"]),
        nets=len(view["nets"]),
        channels=planned["channels"],
        pending=planned["pending"],
    )


if __name__ == "__main__":
    from schematic import main

    main(["preview", *sys.argv[1:]])
