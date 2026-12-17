"""整块平移，使用读回的独立线段和精确锚点。"""

from copy import deepcopy

from groups import require
from islands import on_segment, point
from measure import bounds, parent, visible


def shift(values, delta):
    return [v + delta[i % 2] for i, v in enumerate(values)]


def translated(obj, delta):
    row = deepcopy(obj)
    if visible(row):
        row["box"] = shift(bounds(row), delta)
    if row["kind"] == "Wire":
        row["Line"] = shift(row["Line"], delta)
    else:
        x, y = ("TopLeftX", "TopLeftY") if row["kind"] == "Rectangle" else ("X", "Y")
        if visible(row) or (row[x] is not None and row[y] is not None):
            row[x], row[y] = shift(point([row[x], row[y]]), delta)
        for p in row.get("pins", []):
            p["x"], p["y"] = shift(point([p["x"], p["y"]]), delta)
    return row


def segments(row):
    line = row["Line"]
    require(line and len(line) % 4 == 0, "未知导线格式")
    for i in range(0, len(line), 4):
        a, b = point(line[i : i + 2]), point(line[i + 2 : i + 4])
        require((a[0] == b[0]) != (a[1] == b[1]), "未知线段")
        yield a, b


def contained(objects, keys):
    anchors, wires = [], []
    for k, r in objects.items():
        if r.get("ComponentType") == "part":
            require(r.get("pins"), f"{k} 引脚未知")
            for p in r["pins"]:
                anchors.append((k, point([p["x"], p["y"]]), r["Designator"] + "." + p["pinNumber"]))
        elif r.get("ComponentType") == "netflag":
            anchors.append((k, point([r["X"], r["Y"]]), r["Net"]))
        elif r["kind"] == "Wire":
            wires.extend((k, a, b) for a, b in segments(r))
    for k, xy, label in anchors:
        hits = {w for w, a, b in wires if on_segment(xy, a, b)}
        for w in hits:
            require((k in keys) == (w in keys), f"跨边界实线 {w} 接 {label} {xy}")
        if k in keys:
            require(len(hits) == 1, f"{label} 锚点不明确")
    for k, a, b in wires:
        if k not in keys:
            continue
        for j, c, d in wires:
            if j not in keys:
                require(
                    not any(
                        on_segment(p, u, v)
                        for p, u, v in ((a, c, d), (b, c, d), (c, a, b), (d, a, b))
                    ),
                    f"跨边界实线 {k} 与 {j}",
                )


def movement(objects, keys, delta):
    dx, dy = point(delta)
    require((dx or dy) and dx % 10 == dy % 10 == 0, "位移需非零且为整网格")
    contained(objects, keys)
    require(
        all(
            not (
                r["kind"] == "Attribute"
                and parent(r) in keys
                and r["Key"] == "Relevance"
                and r["Value"] not in ("[]", "", None)
            )
            for r in objects.values()
        ),
        "存在关联对象",
    )
    changes = {}
    for k in keys:
        r = translated(objects[k], delta)
        if r["kind"] == "Wire":
            props = dict(net=r["Net"], line=[[*a, *b] for a, b in segments(r)])
        elif r["kind"] == "Rectangle":
            props = dict(topLeftX=r["TopLeftX"], topLeftY=r["TopLeftY"])
        elif r["kind"] == "Attribute":
            if not visible(r):
                continue
            props = dict(x=r["X"], y=r["Y"])
            if objects[parent(r)]["kind"] == "Wire":
                props["value"] = r["Value"]
        else:
            props = dict(x=r["X"], y=r["Y"])
        changes[k] = props
    return dict(delta=delta, keys=keys, changes=changes)


def normalized(row):
    row = dict(row)
    if row["kind"] == "Wire":
        row["Line"] = sorted(sorted([a, b]) for a, b in segments(row))
    if row.get("ComponentType") == "netflag":
        for field in ("Designator", "UniqueId"):
            if row[field] is None:
                row[field] = ""
    return row


def check_move(a, b, action, unchanged):
    keys = set(action["keys"])
    extra = b.keys() - a.keys()
    # 4.1.128 Component.done materializes these invisible defaults on power flags.
    defaults = dict.fromkeys(
        (
            "Designator",
            "Unique ID",
            "Supplier",
            "Supplier Part",
            "Manufacturer",
            "Manufacturer Part",
        ),
        "",
    )
    defaults.update({"Add into BOM": "yes", "Convert to PCB": "yes"})
    for k in extra:
        r = b[k]
        host = r.get("ParentPrimitiveId")
        require(
            host in keys
            and a[host].get("ComponentType") == "netflag"
            and r["kind"] == "Attribute"
            and not visible(r)
            and r["X"] is None
            and r["Key"] in defaults
            and defaults[r["Key"]] == r["Value"],
            f"意外新增 {k}",
        )
    unchanged(a, b, keys | extra)
    expected = {k: normalized(translated(a[k], action["delta"])) for k in keys}
    unchanged(expected, {k: normalized(b[k]) for k in keys}, [])
    return sorted(extra)
