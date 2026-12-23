"""指定会话的当前图页 → 局部证据。不会打开、激活或切换图页。"""
import argparse
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import eda
from groups import named, require

IDENTITY = {"DMT_Project": ["getCurrentProjectInfo"],
            "DMT_Schematic": ["getCurrentSchematicPageInfo"],
            "DMT_SelectControl": ["getCurrentDocumentInfo"]}
READ = {"DMT_Schematic": ["getCurrentSchematicAllSchematicPagesInfo"],
        "SCH_Document": ["waitForAllDocsConsistent"],
        "SCH_PrimitiveComponent": ["getAll", "getAllPinsByPrimitiveId"],
        "SCH_PrimitiveWire": ["getAll"], "SCH_PrimitiveAttribute": ["getAll"],
        "SCH_Netlist": ["getNetlist"]}
FIELDS = {
    "Component": "PrimitiveId ComponentType Designator Component Footprint Name SubPartName OtherProperty Net X Y",
    "Wire": "PrimitiveId Net Line",
    "Attribute": "ParentPrimitiveId Key Value ValueVisible X Y",
}


def preflight():
    require("invoke" in eda._run(["--help"]), "无 invoke")
    help_text = eda._run(["invoke", "--help"])
    for flag in ("--session", "--code-file", "--args", "--timeout"):
        require(flag in help_text, f"invoke 缺少 {flag}")
    require("session" in eda._run(["session", "list", "--help"]), "无会话列表")


def check_api(methods):
    for cls, names in methods.items():
        for name in names:
            require(eda.has_api(cls, name), f"无法核实 {cls}.{name}")


def select(rows, session=None):
    matches = [r for r in rows if session is None or r["session"] == session]
    require(matches, "无活动会话或指定会话不存在")
    require(len(matches) == 1, "多个活动会话，需要指定 --session")
    return matches[0]


def read_target(session, expected=None):
    row = select(eda.sessions(), session)
    check_api(IDENTITY)
    session = row["session"]
    target = eda.invoke(session, {})
    require(isinstance(target, dict) and all(named(target.get(k)) for k in
            ("project", "schematic", "page")), "无法确认当前工程或图页")
    print(json.dumps({**row, **target}, ensure_ascii=False), file=sys.stderr, flush=True)
    if not expected:
        require(select(eda.sessions(), session) == row, "目标已切换")
        return target
    require(all(target[k] == v for k, v in expected.items()), "目标不匹配，停止")
    check_api(READ)
    fields = {}
    for kind, names in FIELDS.items():
        cls = "ISCH_Primitive" + kind
        available = {m["name"] for m in eda.doc_api(cls)["value"]["methods"]}
        fields[kind] = names.split()
        for field in fields[kind]:
            require("getState_" + field in available, f"缺少 {kind}.{field}")
    raw = eda.invoke(session, {"expected": target, "fields": fields})
    require(raw.get("target") == target and select(eda.sessions(), session) == row,
            "会话或工程已变化，丢弃结果")
    require(target["page"] in raw["pages"], "页不在当前原理图中")
    return normalize(raw)


def net_index(netlist):
    """只匹配明确的位号和脚号，不按数组下标或顺序配对。"""
    index = {}
    rows = (netlist or {}).get("components", [])
    for row in rows.values() if isinstance(rows, dict) else rows:
        ref = row.get("designator") or (row.get("props") or {}).get("Designator")
        pins = row.get("pinInfoMap") or row.get("pins") or {}
        if isinstance(pins, list):
            entries = ((p["pinNumber"], p) for p in pins if "pinNumber" in p)
        else:
            entries = pins.items()
        for number, record in entries:
            key = (ref, str(number))
            net = record.get("net") if isinstance(record, dict) else record
            if isinstance(record, dict) and str(record.get("number", number)) != str(number):
                net = None
            index[key] = net if key not in index and named(net) else None
    return index


def geometry_for_page(raw, page, symbols, missing, anchors=None):
    """保留原始多段线和标签属性。文字坐标不能冒充电气锚点。"""
    from islands import on_segment

    wires, labels, ends = [], [], Counter()
    by_id = {}
    issues = []
    for wire in raw["wires"]:
        wid, net = wire.get("PrimitiveId"), wire.get("Net")
        line = wire.get("Line") or []
        paths = line if line and isinstance(line[0], list) else [line]
        if not wid or wid in by_id or not named(net):
            issues.append(f"导线 {wid} 标识或网络异常")
        by_id[wid] = []
        # 4.1.128 返回扁平的独立线段四元组，不能把相邻记录首尾连起来。
        for coords in paths:
            if not isinstance(coords, list) or not coords or len(coords) % 4:
                issues.append(f"导线 {wid} 无有效端点")
                continue
            for i in range(0, len(coords), 4):
                a, b = coords[i:i+2], coords[i+2:i+4]
                if (not all(type(x) in (int, float) for x in a+b) or a == b
                        or (a[0] != b[0] and a[1] != b[1])):
                    issues.append(f"导线 {wid} 线段不明确")
                    continue
                wires.append(dict(page=page, net=net, id=wid, points=[a, b]))
                by_id[wid].append((net, a, b))
                ends[net, tuple(a)] += 1
                ends[net, tuple(b)] += 1
    for attr in raw["attrs"]:
        if attr.get("Key") != "Name" or attr.get("ValueVisible") is not True:
            continue
        name = attr.get("Value")
        xy = [attr.get("X"), attr.get("Y")]
        host = by_id.get(attr.get("ParentPrimitiveId"), [])
        if anchors is not None:
            xy = anchors.get((name, *xy), [None, None])
        if all(type(x) in (int, float) for x in xy) and any(
                net == name and on_segment(xy, a, b) for net, a, b in host):
            labels.append(dict(page=page, net=name, name=name, xy=xy))
        else:
            issues.append(f"{name} 标签未落在同名宿主线上")
    # 客户端没有独立 Junction 图元，以共享线段端点和实际引脚推导。
    anchors = Counter()
    for c in raw.get("components", []):
        if c.get("ComponentType") == "netflag":
            anchors[c.get("X"), c.get("Y")] += 1
        for p in c.get("pins") or []:
            anchors[p.get("x"), p.get("y")] += 1
    junctions = [dict(page=page, net=n, xy=list(xy)) for (n, xy), count in ends.items()
                 if count + anchors[xy] >= 3]
    missing.extend(issues)
    return dict(wires=wires, raw_wires=raw["wires"], attributes=raw["attrs"],
                symbols=symbols, pages=[page], junctions=junctions, labels=labels or None,
                complete=False)


def normalize(raw, *, anchors=None, project_refs=None):
    t = raw["target"]
    page = t["page"]
    missing = list(raw.get("missing", []))
    netlist = raw.get("netlist") or {}
    require(netlist.get("projectId", t["project"]) == t["project"], "网表工程身份不匹配")
    index = net_index(netlist)
    parts, ports, symbols, nets = [], [], [], {}
    rows = [r for r in raw["components"] if r.get("ComponentType") == "part"]
    counts = Counter(c.get("Designator") for c in rows)
    for c in raw["components"]:
        kind = c.get("ComponentType")
        if kind != "part":
            if kind in ("netport", "offPageConnector"):
                ports.append(dict(page=page, name=c.get("Name"), net=c.get("Net"),
                                  xy=[c.get("X"), c.get("Y")], raw=c))
            else:
                symbols.append(c)
            continue
        ref = c.get("Designator")
        props = c.get("OtherProperty") or {}
        part = dict(ref=ref, page=page, unit=c.get("SubPartName"), device=c.get("Component"),
                    value=props.get("Value", props.get("值")), footprint=c.get("Footprint"),
                    name=c.get("Name"), pins={})
        for field in ("ref", "unit", "device", "value", "footprint"):
            if not part[field]:
                missing.append(f"{ref}.{field}")
        if not c.get("pins"):
            missing.append(f"{ref} 引脚未取得")
        for p in c.get("pins") or []:
            num = str(p.get("pinNumber") or "")
            if not num or num in part["pins"]:
                missing.append(f"{ref} 脚号缺失或重复 {num}")
                if num:
                    part["pins"][num] = {"state": "unknown"}
                continue
            net = index.get((ref, num)) if named(ref) and counts[ref] == 1 else None
            nc = p.get("noConnected")
            state = "unknown"
            if net and p.get("connected") is False:
                missing.append(f"{ref}.{num} 引脚与网表冲突")
            elif nc is True and not net:
                state = "nc"
            elif net and nc is not True:
                state = "connected"
                nets[net] = dict(name=net, scope=None, kind="unknown", role="unknown")
            elif p.get("connected") is False and nc is False:
                state = "open"
            else:
                missing.append(f"{ref}.{num} 连接未知或冲突")
            if not p.get("pinName"):
                missing.append(f"{ref}.{num} 脚名")
            part["pins"][num] = dict(name=p.get("pinName"), state=state, net=net,
                                     xy=[p.get("x"), p.get("y")], nc=nc)
        parts.append(part)
    if netlist.get("version") == "2.0.0":
        visible = {(part["ref"], num) for part in parts for num in part["pins"]}
        for key in index.keys() - visible:
            if not project_refs or key[0] not in project_refs or key[0] in counts:
                missing.append(f"网表存在页外或未匹配端点 {key}")
    geometry = geometry_for_page(raw, page, symbols, missing, anchors)
    return dict(project=t["project"], target=t, pages=[page], schematic_pages=raw["pages"],
                parts=parts, nets=nets, ports=ports, geometry=geometry, missing=missing,
                coverage={}, limitations=["仅当前图页，未证明隐藏脚和全部单元覆盖",
                    "网络作用域、命名类型与原网名未独立核实", "结点由端点派生，标签与几何覆盖未独立核实"],
                sources={"target": "DMT_Project / DMT_Schematic / DMT_SelectControl",
                "parts": "Component.getState_*; value=OtherProperty.Value/值",
                "pins": "getAllPinsByPrimitiveId (pinNumber,pinName,x,y,noConnected,connected)",
                "nets": "SCH_Netlist.getNetlist(JLCEDA) components.pinInfoMap 或 pins，按位号和脚号匹配",
                "ports": "ComponentType netport/offPageConnector",
                "geometry": "Wire.Line/Net + Attribute + Component 坐标"})


def local_source(snapshot):
    """只投影当前页可唯一定位的器件与已确认端点，供读图和分组使用。"""
    parts, nets = {}, {}
    for p in snapshot["parts"]:
        ref = p["ref"]
        require(named(ref) and ref not in parts, "位号缺失或多单元，不能展平")
        description = {k: p[k] for k in ("device", "name", "value", "footprint", "unit")}
        description["pins"] = {num: pin.get("name") for num, pin in p["pins"].items()}
        parts[ref] = json.dumps(description, ensure_ascii=False, sort_keys=True)
        for num, pin in p["pins"].items():
            if pin["state"] == "connected":
                nets.setdefault(pin["net"], []).append(f"{ref}.{num}")
    require(nets, "没有可确认的逐脚网络")
    return dict(project=snapshot["project"], parts=parts, nets=nets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["list", "identify", "read"])
    for key in ("session", "project", "schematic", "page", "out", "source"):
        parser.add_argument("--" + key)
    args = parser.parse_args()
    try:
        preflight()
        if args.action == "list":
            print(json.dumps(eda.sessions(), ensure_ascii=False))
            return
        if args.action == "identify":
            read_target(args.session)
            return
        expected = {k: getattr(args, k) for k in ("project", "schematic", "page")}
        require(args.session and all(expected.values()) and args.out, "请指定会话、工程、原理图、页 UUID 和 --out")
        data = read_target(args.session, expected)
        with Path(args.out).open("x", encoding="utf8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(json.dumps(dict(parts=len(data["parts"]), nets=len(data["nets"]),
                              missing=data["missing"], limitations=data["limitations"]), ensure_ascii=False))
        if args.source:
            source = local_source(data)
            with Path(args.source).open("x", encoding="utf8") as f:
                json.dump(source, f, ensure_ascii=False, indent=2)
    except (OSError, ValueError, KeyError, AttributeError, TypeError, subprocess.TimeoutExpired) as e:
        parser.error(f"未验证：{e}")


if __name__ == "__main__":
    main()
