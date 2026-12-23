"""校验单页设计或已确认整图范围内的一页，逐脚比对工程库与两份网表。"""

from capture import normalize
from compare import REQUIRED, compare
from groups import require
from measure import parent


def pads(text):
    parts, nets, mode = {}, {}, None
    for line in text.splitlines():
        tokens = line.split()
        if not tokens:
            continue
        key = tokens[0]
        if key == "*PART*":
            mode = "parts"
        elif key == "*NET*":
            mode = None
        elif key == "*SIGNAL*":
            mode = tokens[1]
            require(mode not in nets, f"PADS 重复网 {mode}")
            nets[mode] = set()
        elif key == "*END*":
            return parts, nets
        elif mode == "parts":
            require(len(tokens) == 2 and key not in parts, f"PADS 元件冲突 {key}")
            parts[key] = tokens[1]
        elif mode:
            for pin in tokens:
                require(pin not in nets[mode], f"PADS 重复脚 {pin}")
                nets[mode].add(pin)
    raise ValueError("PADS 未完整导出")


def verified(raw, design, *, appearance=None, book=None):
    target, objects = raw["target"], raw["objects"]
    require(
        (book is not None or raw["pages"] == [target["page"]])
        and raw["netlist"]["projectId"] == target["project"]
        and raw["netlist"]["version"] == "2.0.0",
        "图页或 v2 网表不符",
    )

    def rows(kind):
        return [r for r in objects.values() if r["kind"] == kind]

    attrs = [r for r in rows("Attribute") if objects[parent(r)]["kind"] == "Wire"]
    anchors = None
    if appearance and "anchors" in appearance:
        anchors = {tuple(pos): anchor[1:] for pos, anchor in zip(appearance["names"], appearance["anchors"])}
        require(len(anchors) == len(appearance["names"]), "网名文字位置重复")
    data = normalize(
        dict(
            target=target,
            pages=raw["pages"],
            netlist=raw["netlist"],
            components=rows("Component"),
            wires=rows("Wire"),
            attrs=attrs,
        ), anchors=anchors, project_refs=book["parts"] if book else None
    )
    parts, nets = pads(raw["pads"])
    allowed = {"part", "netflag", "sheet"}
    if book:
        allowed.add("netport")
        require(parts.keys() == book["parts"].keys() and nets == {
            n: set(v["pins"]) for n, v in book["nets"].items()}, "整图 PADS 端点不符")
        parts = {r: parts[r] for r in design["parts"]}
        nets = {n: {p for p in ps if p.split(".")[0] in parts} for n, ps in nets.items()}
        nets = {n: ps for n, ps in nets.items() if ps}
    require(
        parts
        and nets
        and all(r["ComponentType"] in allowed for r in rows("Component")),
        "端口或未知符号",
    )
    require(
        set(parts)
        == set(design["parts"])
        == set(raw["library"])
        == {p["ref"] for p in data["parts"]}
        and len(parts) == len(data["parts"]),
        "器件范围不符",
    )
    require(set(nets) == set(data["nets"]) == set(design["nets"]), "网络范围不符")
    require(all(w["net"] in nets for w in data["geometry"]["wires"]), "导线有未知网络")
    actual = {n: set() for n in nets}
    for p in data["parts"]:
        ref = p["ref"]
        spec = design["parts"][ref]
        require(
            spec["unit"] == p["unit"]
            and parts[ref] == p["footprint"]["name"]
            and sorted(raw["library"][ref])
            == sorted([n, v["name"]] for n, v in p["pins"].items())
            == sorted(spec["pins"]),
            f"{ref} 单元、引脚或封装不匹配",
        )
        if spec.get("source") == "Name":
            # A connector may have an unrelated library Value (e.g. frequency).
            if p["value"] is None:
                data["missing"].remove(ref + ".value")
            p["value"] = p["name"]
        require(spec["value"] == p["value"], f"{ref} 标称值不符")
        for n, pin in p["pins"].items():
            key = ref + "." + n
            if key in design.get("noConnect", []):
                require(pin["state"] == "nc" and pin["nc"] is True and not pin["net"],
                        "NC 未确认 " + key)
                continue
            require(
                pin["state"] == "connected"
                and pin["nc"] is False
                and any(
                    w["net"] == pin["net"] and pin["xy"] in w["points"]
                    for w in data["geometry"]["wires"]
                ),
                f"{key} 锚点或连接未确认",
            )
            actual[pin["net"]].add(key)
    require(not data["missing"], str(data["missing"]))
    for name, net in data["nets"].items():
        spec = design["nets"][name]
        require(
            actual[name] == nets[name] == set(spec["pins"])
            and spec["role"] in ("signal", "power", "ground"),
            f"{name} 设计、网表或 PADS 差异 {actual[name]} / {nets[name]}",
        )
        net.update(scope=target["project"], kind="named", role=spec["role"])
    data["coverage"] = dict.fromkeys(REQUIRED, True)
    data["geometry"]["complete"] = True
    data["limitations"] = ["限单单元设计，逐脚核对工程库、PADS、显式命名和画布线端"]
    if book:
        # Scope and port coverage are verified against all physical pages by sheet_build.audit.
        return data
    require(compare(data, data)["accept"], "逐脚覆盖不足")
    return data
