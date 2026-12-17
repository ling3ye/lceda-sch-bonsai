"""仅验收本次新建的单页 LED 设计。原始快照不改，所有补充证据须能相互印证。"""
import json
import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from compare import compare, REQUIRED
from groups import read, require
from islands import check, on_segment

DESIGN = {"VCC": {"J1.1", "R7.1", "C3.1"}, "N17": {"R7.2", "D2.1"},
          "GND": {"J1.2", "D2.2", "C3.2"}}
VALUES = {"J1": "2P", "R7": "1kΩ", "C3": "100nF", "D2": "LED"}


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


def verify(snapshot, library, export):
    data = deepcopy(snapshot)
    footprints, nets = pads(export)
    require(nets == DESIGN, f"PADS 和设计不符 {nets}")
    require(data["project"] == library["project"] and data["pages"] == library["pages"]
            == data["schematic_pages"] and len(data["pages"]) == 1, "工程或页面范围不符")
    page = data["pages"][0]
    require(set(data["nets"]) == set(nets) and not data["ports"], "网络或端口不符")
    require(len(data["parts"]) == 4 and {p["ref"] for p in data["parts"]}
            == set(footprints) == set(library["parts"]) == set(VALUES), "器件覆盖不同")
    geo = data["geometry"]
    require(geo["pages"] == [page] and geo["wires"] and geo["labels"], "缺几何证据")
    require({c["Net"] for c in geo["symbols"] if c["ComponentType"] == "netflag"}
            == {"VCC", "GND"}, "电源地符号不符")
    require(all(c["ComponentType"] in ("sheet", "netflag") for c in geo["symbols"]),
            "存在不支持的符号")
    for p in data["parts"]:
        ref = p["ref"]
        symbol = library["parts"][ref]
        require(p["page"] == page and p["unit"] == symbol["unit"]
                and p["footprint"]["name"] == footprints[ref], f"{ref} 单元或封装不符")
        require(sorted(symbol["pins"]) == sorted([n, v["name"]] for n, v in p["pins"].items())
                and set(p["pins"]) == {"1", "2"}, f"{ref} 库引脚覆盖不符")
        if ref == "D2":
            require([p["pins"][i]["name"] for i in ("1", "2")] == ["A", "C"], "LED 极性不符")
        if ref in ("J1", "D2") and p["value"] is None:
            # 本设计只指定接口规格和 LED 类型。保留 Name 来源，不伪造物理参数。
            p["value"] = p["name"]
            data["missing"].remove(ref + ".value")
        require(p["value"] == VALUES[ref], f"{ref} 标称值不符")
        for n, pin in p["pins"].items():
            key = ref + "." + n
            require(pin["state"] == "connected" and pin["nc"] is False
                    and key in nets[pin["net"]], f"{key} 与 PADS 不符或 NC 状态异常")
            require(any(w["net"] == pin["net"] and pin["xy"] in w["points"]
                        for w in geo["wires"]), f"{key} 不在导线端点")
    require(not data["missing"], str(data["missing"]))
    for label in geo["labels"]:
        require(label["name"] == label["net"] == "N17" and any(
            w["net"] == "N17" and on_segment(label["xy"], *w["points"]) for w in geo["wires"]),
            "标签证据不符")
    require(len(geo["labels"]) == len([w for w in geo["wires"] if w["net"] == "N17"]),
            "N17 标注覆盖不全")
    for name, net in data["nets"].items():
        require(name == net["name"], "原网名不符")
        net.update(scope=data["project"], kind="named",
                   role={"VCC": "power", "GND": "ground", "N17": "signal"}[name])
    data["sources"]["verification"] = "单页设计表 + 工程库 getGeometry + PADS；J1/D2 取 Name，R7/C3 取 Value"
    data["limitations"] = ["只适用于本次已核对的单页设计，未验证实际供电、亮度或 PCB"]
    data["coverage"] = dict.fromkeys(REQUIRED, True)
    geo["complete"] = True
    return data


def audit(folder):
    library = read(folder / "library.json")
    groups = dict(project=library["project"], pending=[], groups=[
        dict(id="interface", members=["J1", "C3"]), dict(id="indicator", members=["R7", "D2"])])
    checked, reports = {}, {}
    for version in ("final", "labels"):
        checked[version] = verify(read(folder / (version + ".json")), library,
                                  (folder / (version + ".net")).read_text())
        reports[version] = check(checked[version], groups)
    diff = compare(checked["final"], checked["labels"])
    require(diff["accept"], str(diff))
    for key, count in (("final", 0), ("labels", 1)):
        r = reports[key]
        require(r["checked"] == 1 and not r["missing"] and len(r["findings"]) == count, str(r))
    return dict(comparison=diff, groups=groups, islands=reports)


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), ensure_ascii=False, indent=2))
