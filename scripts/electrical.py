"""Evidence-based checks of the supplied circuit. No drawing, part substitutions or defaults."""
from collections import defaultdict
from decimal import Decimal
import math
import re

from check_net_names import endpoints
from groups import named, require
from guard import digest


def quantity(value, unit):
    """Compare engineering units without float rounding or ambiguous letter case."""
    match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*([pnuµμmkM]?)(Ω|F|H|Ohm)",
                         str(value).strip())
    if not match or match[3].replace("Ohm", "Ω") != unit:
        return None
    exp = {"p": -12, "n": -9, "u": -6, "µ": -6, "μ": -6, "m": -3, "": 0, "k": 3, "M": 6}
    return Decimal(match[1]).scaleb(exp[match[2]])


def positive(n):
    return type(n) in (float, int) and math.isfinite(n) and n > 0


def validate(b):
    fields = {"schema", "source", "parts", "connections", "testpoints", "values", "dnp",
              "bypass", "exempt", "outputs", "ports", "inductors", "ratings", "voltage_V", "devices", "noConnect"}
    require(isinstance(b, dict) and b.get("schema") == "electrical-v1" and named(b.get("source"))
            and not b.keys() - fields, "独立需求须为 electrical-v1，附依据且字段有效")
    for k in ("parts", "connections", "values", "devices", "exempt", "bypass", "inductors", "ratings", "voltage_V"):
        d = b.get(k, {})
        require(isinstance(d, dict) and all(named(x) for x in d), "需求字段无效 " + k)
        if k in ("parts", "connections", "values", "devices", "exempt"):
            require(all(named(v) for v in d.values()), "缺少需求值 " + k)
    require(b.get("parts") and b.get("connections"), "须单独列出必需器件类型与关键端点")
    for k in ("testpoints", "dnp", "ports", "outputs", "noConnect"):
        items = b.get(k, [] if k in ("ports", "outputs", "noConnect") else None)
        require(isinstance(items, list) and all(named(n) for n in items) and len(items) == len(set(items)),
                "须明确列出不重复的 " + k)
    require(all(positive(v) for v in b.get("voltage_V", {}).values()), "电源电压必须为正数")
    for pin, rule in b.get("bypass", {}).items():
        require(isinstance(rule, dict) and set(rule) == {"net", "min_uF"} and named(rule["net"])
                and positive(rule["min_uF"]) and pin not in b.get("exempt", {}), "去耦要求无效 " + pin)
    for ref, rule in b.get("inductors", {}).items():
        require(isinstance(rule, dict) and set(rule) == {"maxDcr_mOhm", "load_A", "margin_pct"}
                and all(positive(v) for v in rule.values()), "电感限值无效 " + ref)
    for part, row in b.get("ratings", {}).items():
        require(isinstance(row, dict) and named(row.get("source"))
                and row.keys() <= {"source", "dcrMax_mOhm", "isat_A", "irms_A", "rated_V", "nominal"}
                and all(positive(v) for k, v in row.items() if k not in ("source", "nominal")),
                "器件规格或出处无效 " + part)


def pin_checks(parts, library, pins, ground, rails, test):
    """Conservative checks using unambiguous single-function library names only."""
    power_pins = set()
    for ref, item in parts.items():
        if item["kind"] != "ic":
            continue
        for pin in library[item["library"]]["geometry"]["pins"]:
            endpoint = ref + "." + pin["pinNumber"]
            name = pin["pinName"].strip().upper()
            net = pins.get(endpoint)
            if re.fullmatch(r"(?:GND|DGND|AGND|PGND)\d*", name):
                test(net == ground, "ground-pin", endpoint, ground, net)
            elif re.fullmatch(r"(?:VCC|VDD|AVDD|DVDD|PVDD|VIN)\d*", name):
                power_pins.add(endpoint)
                test(net in rails and net != ground, "supply-pin", endpoint, sorted(rails), net)
    return power_pins


def check_jumpers(jumpers, rails, ground, test):
    """Trace fitted zero-ohm links even through intermediate nets."""
    graph = defaultdict(set)
    for a, b in jumpers:
        graph[a].add(b)
        graph[b].add(a)
    seen = set()
    pending = [ground]
    while pending:
        net = pending.pop()
        if net not in seen:
            seen.add(net)
            pending.extend(graph[net] - seen)
    for net in sorted(rails):
        test(net not in seen, "supply-short", net, "无零欧姆通路至地", ground if net in seen else None)


def assess(spec, library, baseline, plan=None):
    """Evaluate requirements from a separate document, never from spec.requirements."""
    pins = endpoints(spec)
    issues, checks = [], []
    if baseline is not None:
        validate(baseline)
    b = baseline or {}

    def test(ok, code, subject, expected, actual):
        row = dict(code=code, subject=subject, expected=expected, actual=actual)
        (checks if ok else issues).append(row)

    if not baseline:
        test(False, "independent-requirements", "项目", "独立电气需求和来源", "未提供")
    if spec.get("schema") == "topology-v1":
        parts = spec["parts"]
        devices = {r: library[v["library"]]["device"] for r, v in parts.items()}
        ground, supply = spec["ground"], set(spec["power"])
    else:
        parts = {spec["connector"]: dict(kind="connector", value="2P"),
                 spec["capacitor"]: dict(kind="capacitor", value="100nF")}
        for ch in spec["channels"]:
            parts[ch["led"]] = dict(kind="led", value="LED")
            parts[ch["resistor"]] = dict(kind="resistor", value=ch["value"], library=ch.get("resistor_library"))
        devices = {r: library[v.get("library") or spec["library"][v["kind"]]]["device"]
                   for r, v in parts.items()}
        ground, supply = spec["shared"]["ground"], {spec["shared"]["power"]}
    rails = supply | set(spec.get("rails", [])) | set(b.get("outputs", [])) | set(b.get("voltage_V", {}))
    rails.update(rule["net"] for rule in b.get("bypass", {}).values())
    if plan:
        rails.update(row["output"] for g in plan.get("topology", {}).get("groups", [])
                     if g["id"] == "regulators" for row in g["rows"])
    if spec.get("noConnect") or b.get("noConnect"):
        expected = sorted(b.get("noConnect", []))
        actual = sorted(spec.get("noConnect", []))
        test(expected == actual and not set(actual).intersection(pins), "no-connect", "NC", expected, actual)
    power_pins = pin_checks(parts, library, pins, ground, rails, test)
    jumpers = []
    kind = {r: v["kind"] for r, v in parts.items()}
    refs = defaultdict(set)
    cores = defaultdict(list)
    nets = defaultdict(set)
    for pin, n in pins.items():
        ref = pin.split(".")[0]
        nets[ref].add(n)
        if parts[ref].get("dnp"):
            continue
        refs[kind[ref]].add(n)
        if kind[ref] == "ic":
            cores[n].append(pin)
    if baseline:
        for ref, k in kind.items():
            if ref not in b["parts"]:
                test(False, "unreviewed-part", ref, "独立器件清单", k)
            if k == "ic":
                for pin in sorted(p for p in pins if p.split(".")[0] == ref and p not in b["connections"]):
                    test(False, "unreviewed-pin", pin, "芯片逐脚依据", pins[pin])
    for ref, expected in b.get("parts", {}).items():
        test(kind.get(ref) == expected, "part", ref, expected, kind.get(ref))
    for pin, net in b.get("connections", {}).items():
        test(pins.get(pin) == net, "connection", pin, net, pins.get(pin))
    for field, k in (("testpoints", "testpoint"), ("ports", "connector")):
        for net in b.get(field, []):
            test(net in refs[k], field, net, k, net in refs[k])
    dnp = sorted(r for r, v in parts.items() if v.get("dnp"))
    test(dnp == sorted(b.get("dnp", [])), "dnp", "装配", sorted(b.get("dnp", [])), dnp)
    if plan is not None:
        outputs = set()
        for group in plan.get("topology", {}).get("groups", []):
            if group["id"] != "regulators":
                continue
            for row in group["rows"]:
                required = [row["coil"], row["decoupling"], *row["link"], *row["divider"],
                            row["switch"].split(".")[0]]
                if (not set(required).intersection(dnp) and set(row["loads"]) - set(dnp)):
                    outputs.add(row["output"])
        if baseline:
            for n in sorted(outputs - set(b.get("outputs", []))):
                test(False, "unreviewed-output", n, "独立输出通道列表", n)
        for n in b.get("outputs", []):
            test(n in outputs, "closed-loop-output", n, "电感、滤波与反馈通路", n in outputs)
    elif b.get("outputs"):
        test(False, "path-unverified", "outputs", b["outputs"], "请在预览阶段核实完整通道")
    bypass = defaultdict(list)
    for r, item in parts.items():
        k, value = kind[r], item["value"]
        props = devices[r].get("otherProperty") or {}
        supplier = props.get("Supplier Part")
        rated = b.get("ratings", {}).get(supplier, {})
        if r in b.get("devices", {}):
            test(supplier == b["devices"][r], "supplier", r, b["devices"][r], supplier)
        if k in ("capacitor", "resistor", "inductor"):
            unit = {"resistor": "Ω", "capacitor": "F", "inductor": "H"}[k]
            actual = quantity(value, unit)
            if k == "resistor" and actual == 0 and not item.get("dnp") and len(nets[r]) == 2:
                jumpers.append(tuple(nets[r]))
            if k in ("capacitor", "inductor"):
                test(actual is not None and actual > 0, "positive-value", r, "正数", value)
            nominal = props.get("Value") or rated.get("nominal")
            test(actual is not None and actual == quantity(nominal, unit), "library-value", r, nominal, value)
            if baseline:
                expected = b.get("values", {}).get(r)
                test(actual is not None and actual == quantity(expected, unit),
                     "nominal", r, expected or "缺独立标称值", value)
        if k == "capacitor" and ground in nets[r] and len(nets[r]) == 2:
            n, = nets[r] - {ground}
            choices = cores[n]
            owner = spec.get("decoupling", {}).get(r, choices[0] if len(choices) == 1 else None)
            if (owner and pins.get(owner) == n and kind[owner.split(".")[0]] in ("ic", "connector")
                    and not item.get("dnp") and actual is not None):
                bypass[owner].append((r, actual))
            voltage = b.get("voltage_V", {}).get(n)
            if voltage is not None:
                test(rated.get("rated_V", 0) >= voltage, "rated_V", r, voltage, rated.get("rated_V"))
        if k == "inductor" and not item.get("dnp"):
            rule = b.get("inductors", {}).get(r)
            if not rule:
                test(False, "inductor-limit", r, "负载、饱和裕量、最大直流电阻", None)
                continue
            for metric, limit in (("dcrMax_mOhm", rule["maxDcr_mOhm"]),
                                  ("isat_A", float(Decimal(str(rule["load_A"])) * (1 + Decimal(str(rule["margin_pct"])) / 100))),
                                  ("irms_A", rule["load_A"])):
                observed = rated.get(metric)
                ok = observed is not None and (observed <= limit if metric == "dcrMax_mOhm" else observed >= limit)
                test(ok, metric, r, limit, observed)
    for field in ("devices", "values", "inductors"):
        for ref in b.get(field, {}):
            if ref not in kind or (field == "inductors" and kind[ref] != "inductor"):
                test(False, field, ref, "对应器件", kind.get(ref))
            elif field == "values" and kind[ref] not in ("capacitor", "resistor", "inductor"):
                test(parts[ref]["value"] == b[field][ref], "value", ref, b[field][ref], parts[ref]["value"])
    for net in b.get("voltage_V", {}):
        test(net in spec["nets"], "voltage-net", net, "有效网络", net in spec["nets"])
    check_jumpers(jumpers, rails, ground, test)
    # Shared supplies require a physical, uniquely attributed local capacitor per pin.
    targets = {pin for net in supply for pin in cores[net]} | set(b.get("bypass", {})) | power_pins
    for pin in sorted(set(b.get("exempt", {})) - targets):
        test(False, "invalid-exemption", pin, "已声明供电脚", pins.get(pin))
    for pin in sorted(targets):
        if pin in b.get("exempt", {}):
            # Text is evidence for investigation, never a waiver of a failed check.
            test(False, "unverified-exemption", pin, "去耦依据，不能用文字豁免", b["exempt"][pin])
        rule = b.get("bypass", {}).get(pin, {})
        if baseline and not rule:
            test(False, "bypass-limit", pin, "最低去耦容量或豁免理由", None)
        total = sum(c for _, c in bypass[pin]) * 1000000
        test(bool(bypass[pin]) and pins.get(pin) == rule.get("net", pins.get(pin))
             and total >= Decimal(str(rule.get("min_uF", 0))), "local-bypass", pin,
             rule or "独立归属的对地电容", dict(net=pins.get(pin), uF=float(total), refs=[r for r,_ in bypass[pin]]))
    return dict(schema="electrical-report-v1", source=b.get("source"), baseline=digest(baseline),
                status="blocked" if issues else "checks-passed", issues=issues, checks=checks,
                testpointCoverage=dict(required=sorted(b.get("testpoints", [])), actual=sorted(refs["testpoint"]),
                                       missing=sorted(set(b.get("testpoints", [])) - refs["testpoint"])),
                review="程序按原始输入、库引脚和冻结的需求核对",
                scope="仅核对声明的电气条件与供电脚归属。未验证实际布局距离、温升、偏压降额及实物功能")
