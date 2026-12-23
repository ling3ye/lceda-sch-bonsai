"""按识别结果拼装原理图。所有坐标由布局器生成。"""

from copy import deepcopy
from math import ceil

import widths
from groups import require
from templates import Scene, array, SLATE
from topology import recognize

ROLES = dict(signal="信号", sense="反馈", power="供电", ground="回流", switch="开关", output="输出")


def regulator(s, row, y, left=580, compact=False):
    vin, fb = row["input"], row["feedback"]
    phase = s.nets[row["switch"]]
    out = row["output"]
    x = left - 580
    if not compact:
        s.note(x + 592, y - 24, f"DC {row['index']:02}", 11)
    dec = left + (55 if compact else 80)
    s.rail([(row["decoupling"], vin["net"], dec)], y - 30, y, y - 55, feed=-35 if compact else -35)
    vin["box"] = s.note(left + (91 if compact else 120), y - (21 if compact else 24),
                        vin["label"] + " = " + vin["net"], 8, SLATE)
    a, b = s.series([row["coil"]], [phase, out], left + (185 if compact else 290), y)
    rc = row["snubber"]
    if rc:
        branch = [x + 785, y]
        s.wire(phase, [x + 730, y], branch, a, role="switch", label=[x + 730, y])
        mid = next(n for p, n in s.nets.items() if p.split(".")[0] == rc[0] and n != phase)
        first, last = s.series(rc, [phase, mid, s.gnd], x + 820, y - 30, 100)
        s.wire(phase, branch, [branch[0], y - 30], first, role="signal")
        s.wire(s.gnd, last, [x + 960, y - 30])
        s.flag(s.gnd, x + 960, y - 30)
    else:
        start = [left + (95 if compact else 188), y]
        s.wire(phase, start, a, role="switch", label=start)
    loads = row["loads"]
    xs = [left + (335 if compact else 480) + i * 40 for i in range(len(loads))]
    s.rail(
        [(r, out, x) for x, r in zip(xs, loads)],
        y - 30,
        y,
        y - 55,
        "output",
        feed=40 if len(xs) == 1 else 0,
    )
    tap = left + (285 if compact else 420)
    s.wire(out, b, [tap, y], [xs[0], y], role="output")
    end = [x + 780, y - 60] if rc and not row["divider"] else [left + (105 if compact else 190), y - 55]
    if row["divider"]:
        s.divider(row["divider"], out, fb["net"], tap, y, end)
        s.note(
            left + (105 if compact else 187), y - 83 if rc else y - 75, "分压取样    /    " + "  +  ".join(row["divider"]), 9, SLATE
        )
    elif row["link"]:
        top, low = s.pair(row["link"][0], out, tap, y - 30, True)
        s.wire(out, [tap, y], top, role="sense")
        s.wire(fb["net"], low, [tap, end[1]], end, role="sense", label=end)
    else:
        s.wire(out, [tap, y], [tap, end[1]], end, role="sense")
    fb["end"] = end
    fb["box"] = s.note(
        end[0], end[1] - 3 if rc else y - (32 if compact else 34), f"{fb['net']} → {fb['label']} ({fb['pin']}) 反馈采样", 8 if compact else 9
    )
    return dict(input=vin, feedback=fb)


def width_plan(spec, scene):
    rules = spec.get("widths", {})
    if any(w["width"] is None for w in scene.wires):
        return None
    if any(w["role"] == "sense" for w in scene.wires):
        require(rules["levels"]["sense"] < rules["levels"]["output"], "反馈采样应细于输出主干")
    segments = [
        dict(
            id=f"W{i}",
            net=w["net"],
            line=w["line"],
            level=w["width"],
            role=ROLES[w["role"]],
            source=rules["source"],
            state="参考",
            current="待核",
        )
        for i, w in enumerate(scene.wires, 1)
    ]
    uses = [
        " / ".join(sorted({r["role"] for r in segments if r["level"] == level})) or "未使用"
        for level in range(1, 11)
    ]
    return dict(
        segments=segments,
        uses=uses,
        version=rules["version"],
        source=rules["source"],
        mm=list(widths.DEFAULT_MM),
        style="compact",
        origin=[40, 135],
        area=[20, 20, 1145, 805],
        reserved=[*scene.frames.values(), [450, 20, 1145, 210]],
        title="原理图线宽    /    分段参考",
        subtitle="等级     PCB 参考目标（mm / mil）     用途",
        note="显示等级仅表达布线意图，分段依据见 net-class.md",
        conditions="电流、铜厚、温升和压降待核，未写入 PCB 规则。",
    )


def plan(spec, library, occupied=None):
    import guard
    guard.require_inputs(spec, library, "preview", "build", "verify", "sheet-check")
    topo = recognize(spec, library)
    require(not topo["pending"], "未确定分组 " + str(topo["pending_reasons"]))
    if occupied is not None:
        require(
            not set(spec["parts"]).intersection(occupied["refs"])
            and not set(spec["nets"]).intersection(occupied["nets"]),
            "目标工程重名",
        )
    import panels
    import sheets
    if "sheets" not in spec:
        try:
            return compose_page(spec, library, topo)
        except panels.NoSpace:
            if spec.get("layout") == "columns-v1":
                raise
    return sheets.compose(spec, library, topo)


def compose_page(spec, library, topo, sheet=None):
    groups = {g["id"]: deepcopy(g) for g in topo["groups"]}
    cores = [k for k in groups if k.startswith("core-")]
    s = Scene(spec, library)
    rows = groups.get("regulators", {}).get("rows", [])
    s.pin_roles = {row["switch"]: "switch" for row in rows}
    s.pin_roles.update({row["feedback"]["pin"]: "sense" for row in rows})
    if spec.get("layout") == "columns-v1":
        # Preserve the geometry of archived two-column plans for exact readback verification.
        require(len(cores) == 1, "旧版双栏仅支持一个芯片")
        core = groups[cores[0]]["members"][0]
        # The two page columns have separate vertical budgets. Reserve the space for
        # a title, two component attributes and the top pad before placing peripherals.
        geom = library[spec["parts"][core]["library"]]["geometry"]
        body = geom["bodyBBox"]
        above = max(-body["minY"] + 70, max(pin["y"] for pin in geom["pins"]) + 60)
        below = max(body["maxY"] + 30, 30 - min(pin["y"] for pin in geom["pins"]))
        core_y = 10 * ((795 - ceil(above)) // 10)
        core_bottom = core_y - ceil(below)
        s.frame(cores[0], [25, core_bottom, 565, 795], "电源管理    /    " + spec["parts"][core]["value"])
        s.fanout(core, 290, core_y)
        channels = standard_layout(s, groups, rows, core_bottom, cores[0])
    else:
        import panels
        s.rails.update(spec.get("rails", []))
        s.rails.update(row["output"] for row in rows)
        top = 795
        if sheet:
            from sheets import heading
            top = heading(s, sheet)
            s.rails.update(sheet["rails"])
        channels = panels.layout(s, groups, rows, cores, top)
    refs = set(sheet["members"]) if sheet else spec["parts"].keys()
    require(s.parts.keys() == refs, "未布局的器件")
    design = dict(
        parts={},
        nets={
            n: dict(
                pins=sorted(local), role="ground" if n == s.gnd else "power" if n in s.rails else "signal"
            )
            for n, ps in sorted(spec["nets"].items())
            if (local := [p for p in ps if p.split(".")[0] in refs])
        },
    )
    nc = sorted(p for p in spec.get("noConnect", []) if p.split(".")[0] in refs)
    if nc:
        design["noConnect"] = nc
    for r, item in s.parts.items():
        unused = [p.split(".")[1] for p in nc if p.split(".")[0] == r]
        if unused:
            item["noConnect"] = unused
        design["parts"][r] = dict(
            unit=item["device"]["symbol"]["name"] + ".1",
            value=item["value"],
            source="Value" if item["role"] in ("capacitor", "resistor") else "Name",
            pins=[[p["pinNumber"], p["pinName"]] for p in item["geometry"]["pins"]],
        )
        if spec["parts"][r].get("dnp"):
            item["dnp"] = True
            design["parts"][r]["dnp"] = True
    wp = width_plan(spec, s)
    planned = dict(
        schema=4,
        parts=list(s.parts.values()),
        wires=s.wires,
        flags=s.flags,
        channels=channels,
        topology=topo,
        design=design,
        owners=spec.get("owners", dict(nets=design["nets"], interfaces=spec.get("interfaces", []))),
        appearance=dict(frames=s.frames, labels=s.notes, names=s.labels),
        widthPlan=wp,
        legend=widths.legend(wp) if wp else None,
        pending=["电气性能、载流能力与 PCB 物理线宽待核"] + ([] if wp else ["缺分段显示等级"]),
    )
    if sheet:
        planned.update(sheet=sheet, ports=s.ports, owners=dict(nets=design["nets"]))
    from composite_audit import preflight, position_labels
    if spec.get("layout") != "columns-v1":
        position_labels(planned)

    preflight(planned)
    return planned


def standard_layout(s, groups, rows, core_bottom, core_id):
    channels = []
    if rows:
        extra = sum(50 for row in rows if row["divider"])
        floor = 300 if "ports" in groups else 215
        bottom = max(floor, 750 - 80 - extra - 104 * (len(rows) - 1))
        s.frame("regulators", [580, bottom, 1140, 795], "开关稳压    /    " + str(len(rows)) + " 路")
        for x, label in [(768, "开关节点"), (852, "电感"), (1010, "输出与采样")]:
            s.note(x, 782, label, 9, SLATE)
        span = 750 - bottom - 80 - extra
        offset = 0

        def dc(row, y):
            nonlocal offset
            channels.append(regulator(s, row, y - offset))
            if row["divider"]:
                offset += 50

        array(rows, 750, span, 90 if any(row["snubber"] for row in rows) else 80, 104, dc, -1)
    banks = [groups[k] for k in ("ldo", "aux") if k in groups]
    if banks:
        top = core_bottom - 12
        bank_span = 106 * (len(banks) - 1)
        s.frame("banks", [25, top - 122 - bank_span, 565, top], "稳压输出与辅助电源")

        def bank(g, y):
            if len(g["rows"]) <= 6:
                s.note(43, y + 6, g["function"], 10, SLATE)
            cols = []
            array(
                g["rows"], 52, 470, 40, 60, lambda item, x: cols.append((item["ref"], item["rail"], x))
            )
            s.rail(cols, y, y + 22, y - 22)

        array(banks, top - 70, bank_span, 98, 110, bank, -1)
    if "ports" in groups:
        port_top = s.frames["regulators"][1] - 12 if rows else 795
        s.frame("ports", [580, port_top - 76, 1140, port_top], "外部接口")
        array(
            groups["ports"]["members"],
            618,
            390,
            120,
            130,
            lambda r, x: s.connector(r, x, 10 * round((port_top - 48) / 10)),
        )
    if "indicators" in groups:
        top = s.frames.get("banks", s.frames[core_id])[1] - 11
        chain_span = 60 * (len(groups["indicators"]["rows"]) - 1)
        s.frame("indicators", [25, top - 79 - chain_span, 440, top], "状态指示")

        def chain(row, y):
            a, b = s.series(row["parts"], row["nets"], 170, y, 100)
            n, _, sink = row["nets"]
            s.wire(n, [107, y], a)
            s.flag(n, 107, y)
            if sink == s.gnd:
                s.wire(sink, b, [355, y])
                s.flag(sink, 355, y)
            else:
                s.wire(sink, b, [376, y], label=[b[0] + 4, y])

        array(groups["indicators"]["rows"], top - 54, chain_span, 55, 60, chain, -1)
    return channels
