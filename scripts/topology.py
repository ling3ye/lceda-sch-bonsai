"""从逐脚连接与真实库名提取可绘制的子图，不推断器件值或改变连接。"""

import re
from collections import defaultdict

import acceptance
from groups import index_source, named, require, validate


def natural(s):
    return tuple(int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s))


def usb_c(lib):
    footprint = lib["device"]["footprint"]["name"].upper()
    pins = {p["pinName"].upper() for p in lib["geometry"]["pins"]}
    return footprint.startswith("USB-C") and {"VBUS", "GND", "CC1", "CC2"} <= pins


def layout_role(part, lib):
    """Older input used IC as the only way to attach bias or shunt branches."""
    role = part["kind"]
    pins = lib["geometry"]["pins"]
    if role != "ic" or not all(p.get("side") in ("left", "right") for p in pins):
        return role
    if usb_c(lib):
        return "connector"
    footprint = lib["device"]["footprint"]["name"].upper()
    if (footprint.startswith("CRYSTAL-") and len(pins) in (2, 4)
            and sum(p["pinName"].upper() != "GND" for p in pins) == 2):
        return "crystal"
    return role


def recognize(spec, library):
    import guard
    guard.require_inputs(spec, library, "recognize", "preview", "build", "verify", "sheet-check")
    require(spec.get("schema") == "topology-v1", "需要 topology-v1 输入")
    require("profile" not in spec, "不再按型号选择电路，请改用 rails、channels 和 requirements 声明设计事实")
    parts = spec["parts"]
    refs = sorted(parts, key=natural)
    require(
        isinstance(spec["nets"], dict)
        and all(isinstance(ps, list) and all(named(p) for p in ps) for ps in spec["nets"].values()),
        "需要逐脚网络表",
    )
    nets = {n: sorted(ps, key=natural) for n, ps in sorted(spec["nets"].items())}
    source = dict(project=spec["project"], parts={r: parts[r]["kind"] for r in refs}, nets=nets)
    edges = index_source(source)
    ground, supplies = spec["ground"], set(spec["power"])
    require(ground in nets and ground not in supplies and supplies <= nets.keys(), "供电或地网络不符")
    require(
        all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", n) and len(ps) >= 2 for n, ps in nets.items()),
        "网名无效或单端网",
    )
    rails = supplies | set(spec.get("rails", []))
    require(ground not in rails and rails <= nets.keys(), "rails 只能包含实际非地电源网")
    owners = spec.get("owners", dict(nets=nets, interfaces=spec.get("interfaces", [])))
    acceptance.names(owners, source)
    names, by_ref, kind = {}, defaultdict(list), source["parts"]
    for r in refs:
        item = parts[r]
        require(re.fullmatch(r"[A-Za-z]+[0-9]+", r) and named(item["value"]), "位号或参数缺失 " + r)
        lib = library[item["library"]]
        d, g = lib["device"], lib["geometry"]
        require(d["symbol"]["uuid"] == g["uuid"] and d["footprint"]["name"], "库映射不符 " + r)
        require(
            d["name"]
            and d["symbol"]["name"]
            and d["uuid"]
            and d["libraryUuid"]
            and d["footprint"]["uuid"],
            "缺来源库身份 " + r,
        )
        if kind[r] in ("resistor", "capacitor"):
            require(d["otherProperty"].get("Value") == item["value"], "标称值不符 " + r)
        for pin in g["pins"]:
            p = r + "." + pin["pinNumber"]
            require(p not in names and named(pin["pinName"]), "重复或未知库脚 " + p)
            names[p] = pin["pinName"]
            by_ref[r].append(p)
    nc = spec.get("noConnect", [])
    require(isinstance(nc, list) and all(named(p) for p in nc) and len(set(nc)) == len(nc)
            and not set(nc).intersection(edges), "noConnect 重复或与连线冲突")
    require(
        names.keys() == edges.keys() | set(nc),
        "连接表与库引脚覆盖不符 " + str(sorted(names.keys() ^ (edges.keys() | set(nc)))),
    )

    for p in nc:
        ref = p.split(".")[0]
        require(kind[ref] in ("ic", "connector"), "只允许芯片或接口显式不接 " + p)
        by_ref[ref].remove(p)
        require(by_ref[ref], "不能整件悬空 " + ref)

    if spec.get("layout") != "columns-v1":
        kind = {r: layout_role(parts[r], library[parts[r]["library"]]) for r in refs}

    def of(k):
        return [r for r in refs if kind[r] == k]

    def pin(r, n):
        return next(p for p in by_ref[r] if edges[p] == n)

    def pair(r):
        a, b = by_ref[r]
        return {edges[a], edges[b]}

    def across(k, n):
        return [r for r in of(k) if n in pair(r)]

    def other(r, n):
        return next(iter(pair(r) - {n}))

    for r in refs:
        if kind[r] in ("resistor", "capacitor", "inductor", "led", "switch"):
            require(len(by_ref[r]) == 2 and len(pair(r)) == 2, "需要两脚异网 " + r)
        if kind[r] == "testpoint":
            require(len(by_ref[r]) == 1, "测试点必须是单脚 " + r)
        require(type(parts[r].get("dnp", False)) is bool, "dnp 必须是布尔值 " + r)
    cores = of("ic")
    corepins = {p: names[p] for r in cores for p in by_ref[r]}
    hints = spec.get("decoupling", {})
    caps = defaultdict(list)
    reasons = {}
    for r, p in hints.items():
        require(
            r in of("capacitor")
            and p in edges and kind[p.split(".")[0]] in ("ic", "connector")
            and edges[p] != ground
            and pair(r) == {edges[p], ground},
            "去耦归属不符 " + r,
        )
    for r in of("capacitor"):
        if ground not in pair(r):
            continue
        n = other(r, ground)
        choices = [p for p in nets[n] if p in corepins]
        if r in hints or len(choices) == 1:
            caps[hints[r] if r in hints else choices[0]].append(r)
        elif len(choices) > 1:
            reasons[r] = "多脚共网 " + n + "，需 decoupling 指明 " + "/".join(choices)
    groups = []
    assigned = set()

    def group(gid, title, templates, members, pins, why, **extra):
        members = sorted(members, key=natural)
        pins = sorted(set(pins), key=natural)
        evidence = why + " · " + "，".join(p + "=" + edges[p] for p in pins)
        groups.append(
            dict(
                id=gid,
                function=title,
                templates=templates,
                members=members,
                pins=pins,
                evidence=evidence,
                doubts=[],
                **extra,
            )
        )
        assigned.update(members)

    for r in cores:
        group("core-" + r, "芯片引脚", ["fanout"], [r], by_ref[r], "采用库脚名及原方向")

    # A probe never provides circuit evidence or changes a branch's degree.
    def active(net):
        return [p for p in nets[net] if kind[p.split(".")[0]] != "testpoint"]

    for net in nets:
        require(any(not parts[p.split(".")[0]].get("dnp") for p in active(net)),
                "测试点未接入已装配的功能端点 " + net)
    channels = list(spec.get("channels", []))
    bound = {ch["switch"] for ch in channels}
    for r in cores:
        named_pins = defaultdict(list)
        for p in by_ref[r]:
            named_pins[names[p]].append(p)
        for name in list(named_pins):
            m = re.fullmatch(r"(LX|SW)([1-9]\d*|)", name)
            if not m:
                continue
            num = m[2]
            triple = [named_pins.get(k, []) for k in (name, "VIN" + num, "FB" + num)]
            if all(len(v) == 1 for v in triple):
                sw, vin, fb = [v[0] for v in triple]
                if sw not in bound and across("inductor", edges[sw]):
                    channels.append(dict(index=int(num or 1), switch=sw, input=vin,
                                         feedback=fb, label=names[fb]))
    seen = set()
    reserved = set()
    rows = []
    for ch in sorted(channels, key=lambda c: c["index"]):
        i = ch["index"]
        sw, vin, fb = [ch[k] for k in ("switch", "input", "feedback")]
        require(
            type(i) is int
            and i > 0
            and not seen.intersection([(sw.split(".")[0], i), sw, fb])
            and len({sw, vin, fb}) == 3
            and {sw, vin, fb} <= corepins.keys()
            and len({p.split(".")[0] for p in (sw, vin, fb)}) == 1
            and ch["label"] in names[fb].split("/")
            and named(ch["label"])
            and edges[vin] in supplies,
            "通道引脚冲突或不明 " + str(i),
        )
        for label, allowed in ((names[sw], ("LX", "SW")), (names[vin], ("VIN",)), (ch["label"], ("FB",))):
            standard = re.fullmatch(r"(LX|SW|VIN|FB)(\d*)", label)
            if standard:
                require(standard[1] in allowed and (not standard[2] or int(standard[2]) == i),
                        "通道编号与库脚不符 " + label)
        seen.update([(sw.split(".")[0], i), sw, fb])
        reserved.update([edges[sw], edges[fb]])
        phase, sense = edges[sw], edges[fb]
        coils = across("inductor", phase)
        # An optional RC leg must terminate at ground and own its private midpoint.
        rc = []
        legs = across("resistor", phase)
        if len(legs) == 1 and len(active(phase)) == 3:
            mid = other(legs[0], phase)
            shunts = across("capacitor", mid)
            if len(active(mid)) == 2 and len(shunts) == 1 and ground in pair(shunts[0]) and mid != ground:
                rc = [legs[0], shunts[0]]
        if len(coils) != 1 or len(active(phase)) != (3 if rc else 2):
            for l in coils:
                reasons[l] = "开关节点并非唯一电感 " + sw
            continue
        coil = coils[0]
        output = other(coil, phase)
        require(
            len({phase, output, ground, edges[vin]}) == 4 and sense not in {ground, phase, edges[vin]},
            "开关或反馈短接 " + sw,
        )
        # A capacitor explicitly owned by a consumer is not part of the converter.
        loads = [c for c in across("capacitor", output) if ground in pair(c)
                 and (c not in hints or hints[c] == fb)]
        ladder = []
        link = []
        peer = pin(coil, output)
        if output != sense:
            resistors = across("resistor", sense)
            high = [a for a in resistors if output in pair(a)]
            low = [a for a in resistors if ground in pair(a)]
            if len(high) == 1 and len(low) == 1 and len(active(sense)) == 3:
                ladder = [high[0], low[0]]
            elif len(high) == 1 and len(active(sense)) == 2:
                link = [high[0]]
            else:
                reasons[coil] = "未证实输出到反馈的路径 " + fb
                continue
            peer = pin(high[0], sense)
        if not loads or len(caps[vin]) != 1:
            reasons[coil] = "缺输出对地电容或输入去耦不唯一 " + vin
            continue
        dec = caps[vin][0]
        rows.append(
            dict(
                index=i,
                switch=sw,
                coil=coil,
                loads=loads,
                divider=ladder,
                link=link,
                snubber=rc,
                decoupling=dec,
                output=output,
                input=dict(pin=vin, label=names[vin], net=edges[vin], peer=pin(dec, edges[vin])),
                feedback=dict(pin=fb, label=ch["label"], net=sense, peer=peer),
            )
        )
    for coil in of("inductor"):
        reasons.setdefault(coil, "请按资料用 channels 指明开关、输入和反馈脚，并核对电感两端")
    if rows:
        members = [
            r
            for row in rows
            for r in [
                row["coil"],
                row["decoupling"],
                *row["loads"],
                *row["divider"],
                *row["link"],
                *row["snubber"],
            ]
        ]
        pins = [p for row in rows for p in [row["switch"], row["input"]["pin"], row["feedback"]["pin"]]]
        group(
            "regulators",
            "开关稳压与反馈",
            ["array", "series", "rail"] + (["divider"] if any(c["divider"] for c in rows) else []),
            members,
            pins,
            "开关脚经电感到输出电容，核对直采、串阻或分压中点",
            rows=rows,
        )
    rails.update(row["output"] for row in rows)
    # Identify a button by its path, independent of the IC's signal vocabulary.
    buttons = []
    for sw in of("switch"):
        require(ground in pair(sw), "按键必须一端接地 " + sw)
        mid = other(sw, ground)
        rs = across("resistor", mid)
        if any(p in corepins for p in active(mid)):
            signal, branch = mid, [sw]
            mid = None
        else:
            require(len(rs) == 1 and len(active(mid)) == 2, "按键需要独立串阻中点 " + sw)
            signal = other(rs[0], mid)
            shunts = [c for c in across("capacitor", signal) if ground in pair(c)]
            require(len(shunts) == 1, "串阻按键需唯一芯片侧对地电容 " + sw)
            branch = [rs[0], sw, shunts[0]]
        controls = [p for p in nets[signal] if p in corepins]
        require(len(controls) == 1 and signal not in rails | reserved | {ground},
                "按键需要唯一独立控制脚 " + sw)
        buttons.append(dict(parts=branch, signal=signal, mid=mid, pin=controls[0]))
    if buttons:
        require(len({b["pin"] for b in buttons}) == len(buttons), "按键控制脚重复")
        group("buttons", "按键输入", ["switch", "series"], [r for b in buttons for r in b["parts"]],
              [b["pin"] for b in buttons], "信号直接或经独立 RC 支路接按键到地", rows=buttons)

    bias, bridges = [], []
    for r in of("resistor"):
        if r in assigned:
            continue
        ends = pair(r)
        if ends <= rails:
            system, peer = sorted(ends, key=lambda n: (n not in supplies, natural(n)))
            bridges.append(dict(ref=r, system=system, peer=peer, dnp=parts[r].get("dnp", False)))
        elif len(ends & (rails | {ground})) == 1:
            rail, = ends & (rails | {ground})
            signal = other(r, rail)
            pins = [p for p in nets[signal] if p in corepins]
            if not pins:
                pins = [p for p in nets[signal] if kind[p.split(".")[0]] == "connector"]
            if pins and signal not in reserved:
                bias.append(dict(ref=r, signal=signal, rail=rail, pins=pins))
        reasons[r] = "需核对两端网络和电源声明 rails，或补充反馈路径证据"
    if bias:
        group("bias", "信号偏置", ["bias"], [b["ref"] for b in bias],
              [p for b in bias for p in b["pins"]], "信号经电阻连接到电源或地", rows=bias)
    if bridges:
        group("bridges", "电源间电阻", ["bridge"], [b["ref"] for b in bridges],
              [p for b in bridges for p in by_ref[b["ref"]]], "两侧为独立电源网，装配状态取自输入", rows=bridges)
    require({r for r in refs if parts[r].get("dnp")} == {b["ref"] for b in bridges if b["dnp"]},
            "仅电源间电阻支持空贴")
    # A two-terminal signal link needs a real functional endpoint on each side.
    # Do not absorb an unresolved converter, LED or private RC midpoint.
    links = []
    for r in of("resistor") + of("capacitor"):
        ends = pair(r)
        if r in assigned or ends & (rails | reserved | {ground}):
            continue
        if all(any(kind[p.split(".")[0]] in ("ic", "connector") for p in active(n)) for n in ends):
            links.append(dict(ref=r, nets=sorted(ends, key=natural)))
    if links:
        group("links", "信号间阻容", ["series"], [b["ref"] for b in links],
              [p for b in links for p in by_ref[b["ref"]]], "两侧独立信号各有芯片或接口端点", rows=links)
    probes = of("testpoint")
    check_requirements(spec.get("requirements", {}), parts, edges, {edges[by_ref[r][0]] for r in probes})
    if probes:
        group("probes", "测试点", ["testpoint"], probes, [by_ref[r][0] for r in probes],
              "单脚焊盘接入设计中已有网络")
    banks = defaultdict(list)
    for p, items in caps.items():
        key = "bypass" if edges[p] in rails else "shunts"
        if spec.get("layout") == "columns-v1":
            key = "ldo" if "LDO" in names[p] else "aux"
        for c in items:
            if c not in assigned and (edges[p] not in reserved or (c in hints and edges[p] in rails)):
                banks[key].append(dict(ref=c, pin=p, rail=edges[p], label=names[p]))
    for key, items in sorted(banks.items()):
        items.sort(key=lambda a: (a["rail"] not in supplies, natural(a["label"]), natural(a["ref"])))
        group(
            key,
            {"ldo": "稳压与负载开关", "aux": "辅助电源", "bypass": "电源去耦", "shunts": "对地电容"}[key],
            ["array", "rail"],
            [a["ref"] for a in items],
            [a["pin"] for a in items],
            "对地支路与唯一引脚或明确归属",
            rows=items,
        )
    chains = []
    for led in of("led"):
        poles = {names[p]: edges[p] for p in by_ref[led]}
        require(set(poles) == {"A", "C"}, "LED 极性不明 " + led)
        mid = poles["A"]
        rs = across("resistor", mid)
        if (
            len(rs) == 1
            and len(active(mid)) == 2
            and other(rs[0], mid) in rails
            and poles["C"] not in rails
        ):
            chains.append(dict(parts=[rs[0], led], nets=[other(rs[0], mid), mid, poles["C"]]))
    if chains:
        group(
            "indicators",
            "状态指示",
            ["series"] + (["array"] if len(chains) > 1 else []),
            [a for c in chains for a in c["parts"]],
            [p for c in chains for p in nets[c["nets"][-1]] if p in corepins],
            "独立中间网与 LED 阳极串联",
            rows=chains,
        )
    ports = of("connector") + of("crystal")
    if ports:
        group(
            "ports",
            "外部接口",
            ["connector"] + (["array"] if len(ports) > 1 else []),
            ports,
            [p for r in ports for p in by_ref[r]],
            "接口端点按真实脚序引出",
        )
    pending = [r for r in refs if r not in assigned]
    return validate(
        source,
        dict(
            project=source["project"],
            groups=groups,
            pending=pending,
            pending_reasons={r: reasons.get(r, "没有足够的独立路径证据") for r in pending},
        ),
    )


def check_requirements(expected, parts, edges, measured):
    """Independent constraints supplied by the project, never inferred from a model name."""
    require(isinstance(expected, dict) and expected.keys() <= {
        "testpoints", "parts", "dnp", "connections", "values"}, "未知 requirements 条件")
    for field, actual in (("parts", parts.keys()), ("testpoints", measured)):
        missing = set(expected.get(field, [])) - actual
        require(not missing, "缺少 " + field + " " + ", ".join(sorted(missing)))
    if "dnp" in expected:
        require({r for r, item in parts.items() if item.get("dnp")} == set(expected["dnp"]),
                "dnp 空贴清单不符")
    for pin, net in expected.get("connections", {}).items():
        require(pin in edges and edges[pin] == net, "必要连接不符 " + pin)
    for ref, value in expected.get("values", {}).items():
        require(ref in parts and parts[ref]["value"] == value, "要求参数不符 " + ref)
