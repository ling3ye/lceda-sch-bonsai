"""Indicator and composite sheets. Coordinates use 10 mil units and Y up."""

from itertools import combinations

from groups import require
from lint import fits, overlap
from measure import bounds, parent, visible
from translate import segments


def decoration(channels, bottom):
    n = len(channels)
    frame = [140, bottom - 40, 650, 790]
    require(frame[1] > 210, "阵列超出可用空间，底部需避开标题栏")
    labels = [
        [160, 760, f"LED 指示电路    /    {n} 路", 15, "#173F52"],
        [160, 720, "电源输入", 10, "#17665D"],
        [430, 695, "限流电阻", 10, "#17665D"],
        [535, 695, "指示灯", 10, "#17665D"],
    ]
    if n > 1:
        labels.extend([340, c["y"] + 5, f"CH {c['channel']:02}", 9, "#496476"] for c in channels)
    return dict(frame=frame, labels=labels)


def audit(raw, plan):
    """Use measured boxes for the rendered page, including real text and symbol extents."""
    objs = raw["objects"]
    layout = plan["appearance"]
    composite = plan.get("schema") == 4
    panels = layout["frames"] if composite else {"main": layout["frame"]}
    frame = list(panels.values()) if composite else layout["frame"]
    bars = plan["legend"]["box"]
    area = plan["widthPlan"]["area"]
    frames = [o for o in objs.values() if o["kind"] == "Rectangle" and o["LineType"] == 1]
    require(len(frames) == len(panels) + 1, "功能框或图例框数量异常")
    for a, y, c, z in (*panels.values(), bars):
        require(
            any(
                o["LineWidth"] == 1
                and [o[k] for k in ("TopLeftX", "TopLeftY", "Width", "Height")] == [a, z, c - a, z - y]
                for o in frames
            ),
            "功能框或图例框缺失或移位",
        )
    expected = {(x, y, s, h) for x, y, s, h, _ in layout["labels"]}
    legend = {(x, y, s, h) for x, y, s, h in plan["legend"]["texts"]}
    texts, bodies, wires, names = {}, {}, [], []
    bar_boxes = {}
    displayed = set()
    for key, row in objs.items():
        host = objs[parent(row)] if row["kind"] == "Attribute" else row
        if host.get("ComponentType") == "sheet" or not visible(row):
            continue
        if row["kind"] == "Attribute" and row.get("ValueVisible"):
            displayed.add((parent(row), row["Key"], row["Value"]))
        box = bounds(row)
        require(fits(box, area), f"图元越界 {key}")
        if row["kind"] == "Rectangle":
            if row not in frames:
                bar_boxes[key] = box
                require(fits(box, bars), f"图例条越界 {key}")
            continue
        if row["kind"] == "Text":
            item = tuple(row[k] for k in ("X", "Y", "Content", "FontSize"))
            if item in legend:
                require(fits(box, bars), f"图例文字越界 {item[2]}")
                texts[key] = box
                continue
            require(item in expected, f"未知或重复文字 {item[2]}")
            expected.remove(item)
        require(any(fits(box, area) for area in panels.values()), f"内容出框 {key}")
        if row["kind"] == "Wire":
            wires.extend((key, a, z) for a, z in segments(row))
        elif row["kind"] == "Component":
            bodies[key] = box
        elif row["kind"] == "Attribute" and row["Key"] in ("Pin Name", "Pin Number"):
            # Text embedded in the source symbol has its own alignment rules.
            continue
        else:
            if host["kind"] == "Wire" and row.get("Key") == "Name":
                require(row["Value"] == host["Net"], f"标签与导线网名不符 {key}")
                names.append([row["Value"], row["X"], row["Y"]] if composite else row["Value"])
            texts[key] = box
    # Net ports have their names on wires. A local flag can share the
    # same net, but only the flag itself has a visible Name attribute.
    power_flags = {(n, x, y) for kind, n, x, y in plan["flags"] if kind == "Power"}
    for k in bodies:
        obj = objs[k]
        if obj["ComponentType"] == "part":
            ref = obj["Designator"]
            require((k, "Designator", ref) in displayed, ref + " 缺可见位号")
            value = plan["design"]["parts"][ref]["value"]
            require(
                (k, "Name", value) in displayed
                or (k, "Value", value) in displayed
                or (
                    (k, "Name", "={Value}") in displayed and obj["OtherProperty"].get("Value") == value
                ),
                ref + " 缺可见参数",
            )
        elif (obj["ComponentType"] == "netflag"
              and (obj["Net"], obj["X"], obj["Y"]) in power_flags):
            require((k, "Name", obj["Net"]) in displayed, "缺电源轨名 " + obj["Net"])
    require(len(bar_boxes) == 10, "图例示意条数量不符")
    require(not expected, f"缺功能标题或通道标注 {expected}")
    require(
        sorted(names)
        == (sorted(layout["names"]) if composite else sorted(c["mid"] for c in plan["channels"])),
        "轨上重复网名或支路标签缺失",
    )
    require(
        sorted((o["Net"], o["X"], o["Y"]) for o in objs.values() if o.get("ComponentType") == "netflag")
        == sorted((n, x, y) for _, n, x, y in plan["flags"]),
        "电源或地标识不符",
    )
    occupied = {**bodies, **texts, **bar_boxes}
    for a, z in combinations(sorted(occupied), 2):
        require(not overlap(occupied[a], occupied[z]), f"符号或文字重叠 {a} {z}")
    if composite:
        from composite_audit import extent

        for seg in raw["rendered"]:
            a, b = seg["line"][:2], seg["line"][2:]
            occupied_line = extent(a, b, seg["level"] / 2)
            for key, box in bodies.items():
                require(not overlap(box, occupied_line), f"实际导线穿符号 {seg['net']} {key}")
    for k, box in texts.items():
        for w, a, z in wires:
            # A net label is anchored on its own line.
            if objs[k]["kind"] == "Attribute" and parent(objs[k]) == w and "anchors" not in layout:
                continue
            pad = (objs[w]["LineWidth"] or 1) / 2
            path = [
                min(a[0], z[0]) - pad,
                min(a[1], z[1]) - pad,
                max(a[0], z[0]) + pad,
                max(a[1], z[1]) + pad,
            ]
            require(not overlap(box, path), f"文字压线 {k} {w}")
    return dict(frame=frame, visibleWireNames=sorted(names), checkedTexts=len(texts))
