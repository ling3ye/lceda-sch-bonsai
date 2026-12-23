"""Measure functional blocks, wrap repeated branches and pack them on the free A4 area."""

from math import ceil
from groups import require
from templates import array
from composite_audit import text_width


def grid(value):
    return 10 * ceil(value / 10)


class NoSpace(ValueError):
    pass


def pack(blocks, top=795):
    """Choose the first deterministic fit. Each variant carries its own rendering parameters."""
    # Screen-independent EDA coordinates, with the origin at the top left of each block.
    positions = {}
    attempts = 0

    def fit(i):
        nonlocal attempts
        if i == len(blocks):
            return True
        if attempts >= 10000:
            return False
        attempts += 1
        name, _, variants = blocks[i]
        placed = [box for box, _ in positions.values()]
        xs = sorted({25, *(box[2] + 10 for box in placed)})
        ys = sorted({top, *(box[1] - 10 for box in placed)}, reverse=True)
        for width, height, info in variants:
            for t in ys:
                b = t - height
                if b < 155:
                    continue
                for l in xs:
                    r = l + width
                    if r > (1135 if top < 795 else 1145) or (r > 445 and b < 215):
                        continue
                    if any(l < c + 10 and r > a - 10 and b < d + 10 and t > z - 10
                           for a, z, c, d in placed):
                        continue
                    positions[name] = ([l, b, r, t], info)
                    if fit(i + 1):
                        return True
                    del positions[name]
        return False

    if not fit(0):
        raise NoSpace("预计单页空间不足，请拆页。各功能块候选宽高 " +
            str({k: [v[:2] for v in variants[:4]] for k, _, variants in blocks}))
    return positions


def geometry(s, ref):
    return s.library[s.spec["parts"][ref]["library"]]["geometry"]


def core_size(s, ref):
    geom = geometry(s, ref)
    body, pins = geom["bodyBBox"], geom["pins"]
    above = max(-body["minY"] + 70, max(p["y"] for p in pins) + 60)
    below = max(body["maxY"] + 30, 30 - min(p["y"] for p in pins))
    top = [p for p in pins if p.get("side") == "top"]
    bottom = [p for p in pins if p.get("side") == "bottom"]
    if top and (len(top) > 1 or s.nets.get(ref + "." + top[0]["pinNumber"]) != s.gnd):
        above = max(above, max(p["y"] for p in top) + 12 * len(top) + 65)
    if bottom:
        below = max(below, -min(p["y"] for p in bottom) + 12 * len(bottom) + 15)
    offset = grid(above - 5) + 5
    sides = []
    for sign in (-1, 1):
        margin = max(sign * p["x"] for p in pins)
        sides.append(grid(max(margin + 145, 115)) + 5)
    width = max(sum(sides), grid(125 + text_width(s.spec["parts"][ref]["value"], 12)))
    return width, grid(offset + below), (sides[0], offset)


def columns(count, step, margin, base, pitch, minimum=1):
    return [(step * n + margin, base + pitch * ceil(count / n), n)
            for n in range(min(count, (1120 - margin) // step), minimum - 1, -1)]


def key_spacing(s, rows):
    # Allow a full signal name before the first tap, and a private label before the switch.
    lead = middle = tail = 0
    for row in rows:
        sw = row["parts"][1 if row["mid"] else 0]
        g = geometry(s, sw)
        half = max(abs(p["x"]) for p in g["pins"])
        signal = text_width(row["signal"], 7)
        lead = max(lead, grid(signal + 10) - (40 if row["mid"] else 60))
        middle = max(middle, grid(half - 30), grid(text_width(row["mid"] or "", 7) - 43))
        tail = max(tail, grid(half - 30), grid(text_width(s.spec["parts"][sw]["value"], 8) - 50))
    return lead, middle, tail


def key(s, row, x, y, spacing):
    lead, middle, tail = spacing
    start = [x + 5, y]
    x += lead
    signal, mid = row["signal"], row["mid"]
    if mid is None:
        a, b = s.pair(row["parts"][0], signal, x + 100 + middle, y)
        s.wire(signal, start, a, label=start)
        s.wire(s.gnd, b, [x + 170 + middle + tail, y])
        s.flag(s.gnd, x + 170 + middle + tail, y)
        return
    resistor, switch, cap = row["parts"]
    left, right = s.pair(resistor, signal, x + 70, y)
    a, b = s.pair(switch, mid, x + 160 + middle, y)
    c, d = s.pair(cap, signal, x + 100, y - 40)
    tap, end = [x + 40, y], [x + 198 + middle + tail, y]
    s.wire(signal, start, tap, left, label=start)
    s.wire(signal, tap, [tap[0], y - 40], c)
    s.wire(mid, right, a, label=[right[0] + 1, y])
    s.wire(s.gnd, b, end, [end[0], y - 40], d)
    s.flag(s.gnd, end[0], y - 40)


def control_rows(groups, width):
    """Keep a complete branch together. Pack independent rows without assuming shared supplies."""
    lines, used = [], width
    for k in ("bias", "bridges", "links", "indicators"):
        for row in groups.get(k, {}).get("rows", []):
            if k == "bias":
                nets = [row["rail"], row["signal"]]
            elif k == "bridges":
                nets = [row["system"], row["peer"]]
            else:
                nets = row["nets"]
            left, right = [grid(max(25, text_width(n, 7) + 7)) for n in (nets[0], nets[-1])]
            span = max(80, grid(text_width(nets[1], 7) + 50)) if len(nets) == 3 else 0
            size = max(120, left + right + 50 + span)
            if size > width:
                return []
            if used + size > width:
                lines.append([])
                used = 0
            lines[-1].append((row, nets, used + left + 20, span, used, used + size - 5))
            used += size
    return lines


def row_height(s, line):
    if any(entry[3] for entry in line):
        return 50
    extent = max(max(abs(g["minY"]), abs(g["maxY"])) for g in
                 (geometry(s, item[0]["ref"])["bodyBBox"] for item in line))
    return max(30, 2 * grid(extent + 6) + 10)


def controls(s, lines, x, y):
    for line in lines:
        half = row_height(s, line) // 2
        y -= half
        for row, nets, center, span, offset, end in line:
            if span:
                a, b = s.series(row["parts"], nets, x + center, y, span)
            else:
                a, b = s.pair(row["ref"], nets[0], x + center, y)
                if row.get("dnp"):
                    s.note(x + center + 12, y + 15, "DNP", 8, "#A73827")
            start = x + offset
            role = "power" if "system" in row else None
            s.wire(nets[0], [start, y], a, label=[start, y], role=role)
            s.wire(nets[-1], b, [x + end, y], label=[b[0] + 3, y], role=role)
        y -= half


def port_columns(s, refs, budget=560):
    """Single-pin pads and arbitrary pin-count horizontal headers share a wrapping column."""
    cols, width, gutter = [[]], 140, 70
    heights = [0]
    for ref in refs:
        g = geometry(s, ref)
        pins, body = g["pins"], g["bodyBBox"]
        require(all(p["side"] in ("left", "right") for p in pins), "接口需左右引脚 " + ref)
        h = grid(max(body["maxY"] - body["minY"] + (8 if len(pins) == 1 else 12), 20))
        if len(pins) > 1:
            h = max(h, 50)
        length = max(text_width(s.nets.get(ref + "." + p["pinNumber"], ""), 7) for p in pins)
        value = text_width(s.spec["parts"][ref]["value"], 8)
        if any(p["side"] == "right" for p in pins):
            h = max(h, grid(body["maxY"] - body["minY"] + 34))
            width = max(width, grid(value * 2 + 24))
            extra = 60 if len(pins) > 8 else 28
            width = max(width, grid(max(abs(p["x"]) for p in pins) * 2 + 2 * length + extra))
        else:
            gutter = max(gutter, grid(body["maxX"] + value + (45 if len(pins) == 1 else 15)))
            extra = 115 if len(pins) > 8 else 70
            width = max(width, grid(length + max(abs(p["x"]) for p in pins) + extra))
        col = next((i for i, used in enumerate(heights) if used + h <= budget), len(cols))
        if col == len(cols):
            cols.append([])
            heights.append(0)
        cols[col].append((ref, heights[col], h))
        heights[col] += h
    height = max(70, max(heights) + 20)
    width += gutter - 70
    return width * len(cols), height, (cols, width, gutter)


def ports(s, info, x, t):
    cols, width, gutter = info
    for col in cols:
        for ref, offset, h in col:
            y = t - 25 - offset - 10 * (h // 20)
            g = geometry(s, ref)
            right = any(p["side"] == "right" for p in g["pins"])
            center = x + (width // 20 * 10 if right else width - gutter)
            pins = s.place(ref, center, y)
            part = s.parts[ref]
            l, b, r, top = part["body"]
            if len(pins) == 1:
                a = l - 55 if right else r + 8
                part["attrs"] = [[a, y - 4], [a + 25, y - 4]]
            elif not right:
                part["attrs"] = [[r + 4, y + 2], [r + 4, y - 9]]
            for p in g["pins"]:
                number = p["pinNumber"]
                n = s.nets.get(ref + "." + number)
                if n is None:
                    continue
                a, v = pins[number]
                end = x + (5 if p["side"] == "left" else width - 13)
                # Dense headers need a free lane beyond each stub for wide supply names.
                crowded = any(other["side"] == p["side"] and 0 < abs(other["y"] - p["y"]) <= 10
                              for other in g["pins"])
                if crowded and len(pins) > 8 and "heading" in s.frames:
                    end = a + (15 if end > a else -15)
                elif crowded and max(s.levels.values(), default=1) >= 3:
                    inset = ceil(text_width(n, 7)) + 8
                    if abs(a - end) >= inset + 10:
                        end += inset if end < a else -inset
                s.wire(n, [a, v], [end, v], label=[min(a, end) + 2, v])
        x += width


def clock_loads(s, crystals, shunts):
    """Match one left/right crystal with one grounded load on each signal."""
    if len(crystals) != 1:
        return
    ref = crystals[0]
    pins = geometry(s, ref)["pins"]
    if any(p["side"] not in ("left", "right") for p in pins):
        return
    if len(pins) not in (2, 4) or any(abs(p["y"]) > 15 or abs(p["x"]) > 40 for p in pins):
        return
    loads = {}
    for p in pins:
        n = s.nets.get(ref + "." + p["pinNumber"])
        if n == s.gnd:
            continue
        caps = [r["ref"] for r in shunts if r["rail"] == n]
        if len(caps) != 1 or p["side"] in loads or n in s.rails or text_width(n, 7) > 39:
            return
        loads[p["side"]] = caps[0]
    if set(loads) == {"left", "right"} and len(set(loads.values())) == 2:
        return loads


def clock_circuit(s, ref, loads, x, y):
    pins = s.place(ref, x, y)
    for p in geometry(s, ref)["pins"]:
        number, side = p["pinNumber"], p["side"]
        n = s.nets[ref + "." + number]
        a, b = pins[number]
        sign = -1 if side == "left" else 1
        if n == s.gnd:
            end = a + sign * 25
            s.wire(n, [a, b], [end, b], label=[min(a, end) + 3, b])
            continue
        lane = x + sign * 90
        high, low = s.pair(loads[side], n, lane, y - 60, True)
        s.wire(n, [a, b], [lane, b], high, label=[min(a, lane) + 3, b])
        s.wire(s.gnd, low, [lane, y - 85])
    s.wire(s.gnd, [x - 90, y - 85], [x + 90, y - 85])
    s.flag(s.gnd, x - 90, y - 85)


def bank_variants(banks, pitch):
    variants = []
    for count in range(min(12, len(banks)), 0, -1):
        lines = [banks[i:i+count] for i in range(0, len(banks), count)]
        variants.append((max(180, grid(pitch * count + 40)), 20 + 90 * len(lines), lines))
    return variants


def control_variants(s, groups, margin):
    variants = []
    for width in range(160, 1130, 10):
        lines = control_rows(groups, width - 20)
        if lines:
            height = margin + sum(row_height(s, line) for line in lines)
            if not variants or height < variants[-1][1]:
                variants.append((width, height, lines))
    return list(reversed(variants))


def layout(s, groups, rows, cores, top=795, *, join_clock=True):
    from composition import regulator

    blocks = []
    for name in cores:
        ref = groups[name]["members"][0]
        blocks.append((name, "芯片引脚    /    " + s.spec["parts"][ref]["value"], [core_size(s, ref)]))
    if rows:
        compact = not any(r["snubber"] for r in rows)
        pitch = 80 if compact else 90
        extra = 40 * max(0, max(len(r["loads"]) for r in rows) - 2)
        height = (40 if compact else 60) + pitch * len(rows) + 50 * sum(bool(r["divider"]) for r in rows)
        blocks.append(("regulators", "开关稳压与反馈", [((410 if compact else 560) + extra, height, pitch)]))
    refs = [r for k in ("probes", "ports") for r in groups.get(k, {}).get("members", [])]
    multi = "heading" in s.frames
    from topology import layout_role
    crystals = [r for r in refs if layout_role(s.spec["parts"][r],
                s.library[s.spec["parts"][r]["library"]]) == "crystal"]
    if multi and crystals:
        refs = [r for r in refs if r not in crystals]
    if refs:
        title = "外部接口" if multi and "probes" not in groups else "测试点与接口"
        blocks.append(("ports", title, [port_columns(s, refs)]))
    bypass = groups.get("bypass", {}).get("rows", [])
    shunts = groups.get("shunts", {}).get("rows", [])
    loads = clock_loads(s, crystals, shunts) if multi and join_clock else None
    if loads:
        blocks.append(("clock", "晶振与负载电容", [(270, 180, loads)]))
        shunts = [r for r in shunts if r["ref"] not in loads.values()]
    elif multi and crystals:
        blocks.append(("clock", "时钟源", [port_columns(s, crystals)]))
    if multi:
        if bypass:
            blocks.append(("banks", "电源去耦", bank_variants(bypass, 55)))
        if shunts:
            blocks.append(("shunts", "信号对地电容", bank_variants(shunts, 55)))
    elif bypass or shunts:
        blocks.append(("banks", "对地电容", bank_variants(bypass + shunts, 44)))
    keys = groups.get("buttons", {}).get("rows", [])
    if keys:
        spacing = key_spacing(s, keys)
        step = 200 + sum(spacing)
        blocks.append(("buttons", "按键输入", columns(len(keys), step, 20, 30, 80)))
    controls_order = ("bias", "bridges", "links", "indicators")
    if multi:
        for k in controls_order:
            if k in groups:
                blocks.append((k, groups[k]["function"], control_variants(s, {k: groups[k]}, 40)))
        if rows:
            blocks.sort(key=lambda b: b[0] != "ports")
    elif groups.keys() & set(controls_order):
        blocks.append(("controls", "偏置与支路", control_variants(s, groups, 20)))
    # A tall bank may leave only short strips free. Keep one full column
    # and wrap the remainder into the space below other functional blocks.
    def fit(items):
        try:
            return pack(items, top)
        except NoSpace:
            if loads:
                return None
            raise

    if refs:
        index = next(i for i, block in enumerate(blocks) if block[0] == "ports")
        cols = blocks[index][2][0][2][0]
        if len(cols) > 1:
            first = [r for r, *_ in cols[0]]
            extra = sorted((ref for ref in refs if ref not in first),
                           key=lambda r: -len(geometry(s,r)["pins"]))
            for budget in (90, 70, 120, 160, 210, 280):
                split = [*blocks[:index], ("ports", "测试点与接口", [port_columns(s, first)]),
                         *blocks[index+1:], ("ports-extra", "接口续表",
                                             [port_columns(s, extra, budget)])]
                try:
                    positions = pack(split, top)
                except ValueError:
                    continue
                blocks = split
                break
            else:
                positions = fit(blocks)
        else:
            positions = fit(blocks)
    else:
        positions = fit(blocks)
    if positions is None:
        return layout(s, groups, rows, cores, top, join_clock=False)
    if multi:
        # Number panels in visual order even when a narrow block filled a gap.
        blocks.sort(key=lambda b: (-positions[b[0]][0][3], positions[b[0]][0][0]))
    channels = []
    for name, title, _ in blocks:
        box, info = positions[name]
        l, bottom, right, t = box
        s.frame(name, box, title)
        if name in cores:
            s.fanout(groups[name]["members"][0], l + info[0], t - info[1])
        elif name == "clock" and loads:
            clock_circuit(s, crystals[0], loads, l + 125, t - 65)
        elif name in ("ports", "ports-extra", "clock"):
            ports(s, info, l + 5, t)
        elif name == "regulators":
            y = t - 45
            for row in rows:
                channels.append(regulator(s, row, y, l, compact))
                y -= info + (50 if row["divider"] else 0)
        elif name in ("banks", "shunts"):
            for i, line in enumerate(info):
                cols = []
                array(line, l + 25, right - l - 65, 40, 65,
                      lambda item, x: cols.append((item["ref"], item["rail"], x)))
                y = t - 65 - i * 90
                s.rail(cols, y, y + 22, y - 22)
        elif name == "buttons":
            for i, row in enumerate(keys):
                key(s, row, l + 5 + (i % info) * step, t - 45 - (i // info) * 80, spacing)
        elif name in controls_order:
            controls(s, info, l + 15, t - 30)
        elif name == "controls":
            s.notes[-1][1] += 4
            controls(s, info, l + 15, t - 20)
    return channels
