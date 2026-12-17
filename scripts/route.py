"""只处理两端同轴、各带一根无分支标签短线的信号。"""

from groups import named, require
from islands import check, point, on_segment
from lint import fits, overlap
from measure import bounds, parent, visible
from translate import segments


def avoid(objects, removed, zone, keys, ends):
    for k, r in objects.items():
        if k in removed or not visible(r):
            continue
        host = objects[parent(r)] if r["kind"] == "Attribute" else r
        if host.get("ComponentType") == "sheet":
            continue
        b = bounds(r)
        if r["kind"] == "Rectangle" and k in keys and fits(zone, b):
            continue
        require(not overlap(zone, b, True), f"路径受阻 {k}")
        for pin in r.get("pins", []):
            xy = point([pin["x"], pin["y"]])
            require(xy in ends or not fits([*xy, *xy], zone), f"路径经过其他引脚 {k} {xy}")


def empty_link(r, wires):
    return (
        r["kind"] == "Attribute"
        and parent(r) in wires
        and r["Key"] == "Relevance"
        and r["Value"] == "[]"
        and not visible(r)
    )


def route(raw, plan, group, keys, net, view):
    require(
        named(net) and net in view["nets"] and view["nets"][net]["kind"] == "named", "原网名不明"
    )
    pins = [
        (p["ref"] + "." + n, point(pin["xy"]))
        for p in view["parts"]
        for n, pin in p["pins"].items()
        if pin["net"] == net
    ]
    require(len(pins) == 2, f"{net} 有 {len(pins)} 个端点 {pins}，仅支持两端")
    report = check(view, plan)
    require(
        not report["missing"]
        and any(f["group"] == group and f["net"] == net for f in report["findings"]),
        "没有已核实的块内孤岛",
    )
    objects = raw["objects"]
    wires = [k for k, r in objects.items() if r["kind"] == "Wire" and r["Net"] == net]
    attrs = [k for k, r in objects.items() if r["kind"] == "Attribute" and parent(r) in wires]
    links = [k for k in attrs if empty_link(objects[k], wires)]
    attrs = [k for k in attrs if k not in links]
    require(
        len(wires) == len(attrs) == 2 and set(wires + attrs) <= set(keys),
        "额外支路、属性或跨组引用",
    )
    for k, r in objects.items():
        if k not in wires + attrs:
            require(
                net not in (r.get("Value"), r.get("Net"), r.get("Name"))
                and net not in str(r.get("Content", "")),
                f"其他引用 {k}",
            )
    for field in ("differentialPair", "netClass", "equalLengthNetGroup", "differentialPairGroups"):
        require(net not in str(raw["netlist"].get(field, {})), f"存在约束引用 {field}")
    a, b = sorted(xy for _, xy in pins)
    require(
        sum(point([p["x"], p["y"]]) in (a, b) for r in objects.values() for p in r.get("pins", []))
        == 2,
        "锚点重合",
    )
    for r in objects.values():
        if r.get("ComponentType") == "netflag":
            require(not on_segment(point([r["X"], r["Y"]]), a, b), "路径经过网络标识")
    require((a[0] == b[0]) != (a[1] == b[1]), "只支持同轴正交直连")
    ends = []
    for k in wires:
        r = objects[k]
        lines = list(segments(r))
        require(
            len(lines) == 1
            and not r.get("LineType")
            and not r.get("Color")
            and r.get("LineWidth") is None,
            "存在分支或非默认线型",
        )
        c, d = sorted(lines[0])
        require(on_segment(c, a, b) and on_segment(d, a, b), "支路方向不符")
        ends.append((c, d))
        labels = [objects[j] for j in attrs if parent(objects[j]) == k]
        require(
            len(labels) == 1
            and labels[0]["Key"] == "Name"
            and labels[0]["Value"] == net
            and labels[0]["ValueVisible"] is True,
            "标签归属不明",
        )
    first, last = sorted(ends)
    require(first[0] == a and last[1] == b and first[1] < last[0], "锚点或支路间隙不符")
    # 双端原线的真实横向范围作为直线走廊，保留两枚旧标签的实测净空。
    boxes = [bounds(objects[k]) for k in wires + attrs]
    zone = [fn(v[i] for v in boxes) for i, fn in enumerate((min, min, max, max))]
    avoid(objects, wires + attrs, zone, keys, [a, b])
    groups = [dict(id=g["id"], members=g["members"]) for g in plan["groups"]]
    return dict(
        op="route",
        group=group,
        net=net,
        pins=[[name, list(xy)] for name, xy in pins],
        groups=groups,
        delete=wires,
        labels=attrs,
        links=links,
        line=[*a, *b],
        frames=[k for k in keys if objects[k]["kind"] == "Rectangle"],
    )


def check_route(before, after, action, created, view, unchanged):
    removed = action["delete"] + action["labels"] + action["links"]
    require(len(created) == 1 and not set(removed).intersection(after), "旧导线或标签残留")
    k = created[0]
    new = after.keys() - before.keys()
    links = {j for j in new if empty_link(after[j], [k])}
    require(k in new and len(new - links) == 2 and len(links) <= 1, "新增对象数量异常")
    unchanged(before, after, removed + list(new))
    w = after[k]
    net = action["net"]
    line = action["line"]
    a, b = tuple(line[:2]), tuple(line[2:])
    require(
        w["kind"] == "Wire" and w["Net"] == net and list(segments(w)) in ([(a, b)], [(b, a)]),
        "回读线段或网名不符",
    )
    (j,) = new - {k} - links
    label = after[j]
    require(
        label["kind"] == "Attribute"
        and parent(label) == k
        and label["Key"] == "Name"
        and label["Value"] == net
        and label["ValueVisible"],
        "原网名未保留",
    )
    for key in new - links:
        avoid(after, new, bounds(after[key]), action["frames"], [a, b])
    draft = dict(project=view["project"], groups=action["groups"])
    report = check(view, draft)
    require(
        report["checked"]
        and not report["missing"]
        and not any(f["net"] == net for f in report["findings"]),
        "孤岛仍在或未验证",
    )
    return report
