"""从逐脚连接与真实库名提取可绘制的子图，不推断器件值或改变连接。"""

import re
from collections import defaultdict

import acceptance
from groups import index_source, named, require, validate


def natural(s):
    return tuple(int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s))


def recognize(spec, library):
    require(spec.get("schema") == "topology-v1", "需要 topology-v1 输入")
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
    require(
        names.keys() == edges.keys(),
        "连接表与库引脚覆盖不符 " + str(sorted(names.keys() ^ edges.keys())),
    )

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
        if kind[r] in ("resistor", "capacitor", "inductor", "led"):
            require(len(by_ref[r]) == 2 and len(pair(r)) == 2, "需要两脚异网 " + r)
    cores = of("ic")
    corepins = {p: names[p] for r in cores for p in by_ref[r]}
    hints = spec.get("decoupling", {})
    caps = defaultdict(list)
    reasons = {}
    for r, p in hints.items():
        require(
            r in of("capacitor")
            and p in corepins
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
    # Only unambiguous numbered triples are automatic. Multiplexed or unnumbered
    # pins need a confirmed channel binding, still subject to the circuit checks.
    channels = []
    for r in cores:
        named_pins = defaultdict(list)
        for p in by_ref[r]:
            named_pins[names[p]].append(p)
        for name in named_pins:
            m = re.fullmatch(r"(LX|SW)([1-9]\d*)", name)
            if not m:
                continue
            num = m[2]
            triple = [named_pins.get(k, []) for k in (name, "VIN" + num, "FB" + num)]
            if all(len(v) == 1 for v in triple):
                sw, vin, fb = [v[0] for v in triple]
                channels.append(
                    dict(index=int(num), switch=sw, input=vin, feedback=fb, label=names[fb])
                )
    channels += spec.get("channels", [])
    seen = set()
    rows = []
    for ch in sorted(channels, key=lambda c: c["index"]):
        i = ch["index"]
        sw, vin, fb = [ch[k] for k in ("switch", "input", "feedback")]
        require(
            type(i) is int
            and i > 0
            and not seen.intersection([i, sw, fb])
            and {sw, vin, fb} <= corepins.keys()
            and len({p.split(".")[0] for p in (sw, vin, fb)}) == 1
            and ch["label"] in names[fb].split("/")
            and re.fullmatch(r"FB\d*", ch["label"])
            and re.fullmatch(r"(LX|SW)\d*", names[sw])
            and edges[vin] in supplies,
            "通道引脚冲突或不明 " + str(i),
        )
        for label in (names[sw], names[vin], ch["label"]):
            suffix = re.search(r"(\d+)$", label)
            require(not suffix or int(suffix[1]) == i, "通道编号与库脚不符 " + label)
        seen.update([i, sw, fb])
        phase, sense = edges[sw], edges[fb]
        coils = across("inductor", phase)
        # An optional RC leg must terminate at ground and own its private midpoint.
        rc = []
        legs = across("resistor", phase)
        if len(legs) == 1 and len(nets[phase]) == 3:
            mid = other(legs[0], phase)
            shunts = across("capacitor", mid)
            if len(nets[mid]) == 2 and len(shunts) == 1 and ground in pair(shunts[0]) and mid != ground:
                rc = [legs[0], shunts[0]]
        if len(coils) != 1 or len(nets[phase]) != (3 if rc else 2):
            for l in coils:
                reasons[l] = "开关节点并非唯一电感 " + sw
            continue
        coil = coils[0]
        output = other(coil, phase)
        require(
            len({phase, output, ground, edges[vin]}) == 4 and sense not in {ground, phase, edges[vin]},
            "开关或反馈短接 " + sw,
        )
        loads = [c for c in across("capacitor", output) if ground in pair(c)]
        ladder = []
        link = []
        peer = pin(coil, output)
        if output != sense:
            resistors = across("resistor", sense)
            high = [a for a in resistors if output in pair(a)]
            low = [a for a in resistors if ground in pair(a)]
            if len(high) == 1 and len(low) == 1 and len(nets[sense]) == 3:
                ladder = [high[0], low[0]]
            elif len(high) == 1 and len(nets[sense]) == 2:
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
    banks = defaultdict(list)
    for p, items in caps.items():
        key = "ldo" if "LDO" in names[p] or re.search(r"DC\d+SW", names[p]) else "aux"
        for c in items:
            if c not in assigned and not re.search(r"^(FB|VIN)\d+$", names[p]):
                banks[key].append(dict(ref=c, pin=p, rail=edges[p], label=names[p]))
    for key, items in sorted(banks.items()):
        items.sort(key=lambda a: (a["rail"] not in supplies, natural(a["label"]), natural(a["ref"])))
        group(
            key,
            "稳压与负载开关" if key == "ldo" else "辅助电源",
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
            and len(nets[mid]) == 2
            and other(rs[0], mid) in supplies
            and poles["C"] not in supplies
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
    ports = of("connector")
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
