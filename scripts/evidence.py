"""已独立确认的单页、单单元全接通设计。生成单独的核对视图。"""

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


def verified(raw, design):
    target, objects = raw["target"], raw["objects"]
    require(
        raw["pages"] == [target["page"]]
        and raw["netlist"]["projectId"] == target["project"]
        and raw["netlist"]["version"] == "2.0.0",
        "仅支持单页 v2 网表",
    )

    def rows(kind):
        return [r for r in objects.values() if r["kind"] == kind]

    attrs = [r for r in rows("Attribute") if objects[parent(r)]["kind"] == "Wire"]
    data = normalize(
        dict(
            target=target,
            pages=raw["pages"],
            netlist=raw["netlist"],
            components=rows("Component"),
            wires=rows("Wire"),
            attrs=attrs,
        )
    )
    parts, nets = pads(raw["pads"])
    require(
        parts
        and nets
        and not data["ports"]
        and all(r["ComponentType"] in ("part", "netflag", "sheet") for r in rows("Component")),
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
        if spec.get("source") == "Name" and p["value"] is None:
            p["value"] = p["name"]
            data["missing"].remove(ref + ".value")
        require(spec["value"] == p["value"], f"{ref} 标称值不符")
        for n, pin in p["pins"].items():
            key = ref + "." + n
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
    data["limitations"] = ["仅限独立确认的单页单单元设计，逐脚核对工程库、PADS、显式命名和画布线端"]
    require(compare(data, data)["accept"], "逐脚覆盖不足")
    return data
