"""Functional partitions for one flat schematic. Never recognize a truncated local netlist."""
from collections import Counter, defaultdict
from math import ceil
import re

import widths

from check_net_names import endpoints
from composite_audit import text_width
from groups import named, require
from templates import INK, SLATE
from topology import natural, layout_role, usb_c


def ref(pin):
    return pin.split(".")[0]


def members(row):
    if "coil" in row:
        return [row["coil"], row["decoupling"], *row["loads"], *row["divider"],
                *row["link"], *row["snubber"]]
    return row["parts"] if "parts" in row else [row["ref"]]


def units(spec, topo, roles=None):
    """Keep a complete branch and its unambiguous functional owner together."""
    blocks = {r: {r} for r in spec["parts"]}
    for group in topo["groups"]:
        for row in group.get("rows", []):
            branch = list(members(row))
            if group["id"] == "regulators":
                branch.append(ref(row["switch"]))
            elif group["id"] in ("buttons", "bypass", "shunts"):
                branch = [*branch, ref(row["pin"])]
            elif group["id"] == "bias":
                owners = {ref(p) for p in row["pins"]}
                if len(owners) == 1:
                    branch.extend(owners)
            block = set().union(*(blocks[r] for r in branch))
            for r in block:
                blocks[r] = block
    # Keep a crystal with the unique chip that uses both oscillator legs.
    # The shunt lock above already includes that chip's load capacitors.
    roles = roles or {r: p["kind"] for r, p in spec["parts"].items()}
    for r, role in roles.items():
        if role != "crystal":
            continue
        signals = [{ref(p) for p in ps if roles[ref(p)] == "ic"}
                   for net, ps in spec["nets"].items()
                   if net != spec["ground"] and any(ref(p) == r for p in ps)]
        if len(signals) == 2 and len(signals[0]) == 1 and signals[0] == signals[1]:
            owner, = signals[0]
            block = blocks[r] | blocks[owner]
            for member in block:
                blocks[member] = block
    return sorted({tuple(sorted(v, key=natural)) for v in blocks.values()},
                  key=lambda v: natural(v[0]))


def subgraph(topo, refs):
    groups = []
    for group in topo["groups"]:
        local = [r for r in group["members"] if r in refs]
        if not local:
            continue
        g = dict(group, members=local, pins=[p for p in group["pins"] if ref(p) in refs])
        if "rows" in group:
            g["rows"] = [row for row in group["rows"] if members(row)[0] in refs]
            require({r for row in g["rows"] for r in members(row)} == set(local), "支路拆散 " + g["id"])
        groups.append(g)
    return dict(topo, groups=groups)


def partition(spec, topo, rails, library=None):
    parts = spec["parts"]
    roles = {r: layout_role(p, library[p["library"]]) if library else p["kind"]
             for r, p in parts.items()}
    blocks = units(spec, topo, roles)
    converters = {ref(row["switch"]) for g in topo["groups"] if g["id"] == "regulators"
                  for row in g["rows"]}
    config = spec.get("sheets", "auto")
    if config == "auto":
        # A controller with its own loop is one power function. Keep unrelated ICs distinct.
        cores = sorted((r for r in parts if roles[r] == "ic"),
                       key=lambda r: (r not in converters, natural(r)))
        config = [dict(title=("电源转换 " if r in converters else "核心电路 ") + r, members=[r])
                  for r in cores]
        # Prefer the power input for a supply connector with local bias and bypass
        # when it has no direct signal link to a controller.
        for block in blocks:
            ports = [r for r in block if roles[r] == "connector"]
            if not ports or len(block) == 1:
                continue
            attached = {n for n, pins in spec["nets"].items() if any(ref(p) in ports for p in pins)}
            owners = {ref(p) for n in attached - rails - {spec["ground"]} for p in spec["nets"][n]}
            if owners.intersection(cores):
                continue
            drivers = {ref(row["switch"]) for g in topo["groups"] if g["id"] == "regulators"
                       for row in g["rows"] if row["input"]["net"] in attached}
            if len(drivers) == 1 and len(config) > 1:
                page = config[cores.index(drivers.pop())]
                page["members"].extend(ports)
                page["title"] = "输入与电源转换 " + page["members"][0]
        if len(config) < 2:
            ports = sorted((r for r in parts if roles[r] == "connector"), key=natural)
            if ports:
                config.append(dict(title="外部接口", members=ports))
    require(isinstance(config, list) and len(config) >= 2, "需要至少两个独立功能，请用 sheets 声明功能页和锚点器件")
    pages, assigned = [], {}
    for i, entry in enumerate(config):
        require(isinstance(entry, dict) and entry.keys() == {"title", "members"}, "功能页需 title、members")
        title, refs = entry["title"], entry["members"]
        require(named(title) and re.fullmatch(r"[\w -]{1,24}", title) and title == title.strip()
                and title not in [p["title"] for p in pages], "功能页标题无效或重复")
        require(isinstance(refs, list) and refs, "功能页缺锚点 " + title)
        pages.append(dict(number=i+1, title=title, name=f"P{i+1:02} {title}", members=[]))
        for r in refs:
            require(r in parts and r not in assigned, "未知或重复的分页器件 " + str(r))
            assigned[r] = i

    pending = []
    for block in blocks:
        fixed = {assigned[r] for r in block if r in assigned}
        require(len(fixed) <= 1, "不允许跨页拆散功能支路 " + ", ".join(block))
        if fixed:
            assigned.update(dict.fromkeys(block, fixed.pop()))
        else:
            pending.append(block)
    # Propagate the strongest shared signals first. Ground has zero affinity.
    nets = {n: {ref(p) for p in ps} for n, ps in spec["nets"].items() if n != spec["ground"]}
    while pending:
        candidates = []
        for block in pending:
            scores = Counter()
            for n, refs in nets.items():
                if refs.intersection(block):
                    for i in {assigned[r] for r in refs if r in assigned}:
                        scores[i] += 1 if n in rails else 100
            if scores:
                i = max(scores, key=lambda j: (scores[j], -j))
                candidates.append((scores[i], i, block))
        require(candidates, "没有可归属的非地网络，请显式指定功能页 " + str(pending))
        _, i, block = max(candidates, key=lambda candidate: candidate[0])
        assigned.update(dict.fromkeys(block, i))
        pending.remove(block)
    for r in sorted(assigned, key=natural):
        pages[assigned[r]]["members"].append(r)
    return pages


def crossings(spec, pages):
    locations = {r: s["number"] for s in pages for r in s["members"]}
    rails = {n for page in pages for n in page["rails"]}
    sources = spec.get("portSources", {})
    require(isinstance(sources, dict) and sources.keys() <= spec["nets"].keys(), "portSources 网络无效")
    result = {}
    for net in sorted(spec["nets"], key=natural):
        pins = spec["nets"][net]
        numbers = sorted({locations[ref(pin)] for pin in pins})
        if len(numbers) < 2:
            continue
        role = "ground" if net == spec["ground"] else "power" if net in rails else "signal"
        source = sources.get(net)
        require(net not in sources or (role == "signal" and (source == "BI" or source in pins)),
                "跨页驱动脚不在网络 " + net)
        result[net] = dict(role=role, pages=numbers, source=source)
    require(not sources.keys() - result.keys(), "portSources 含未跨页网络 " + str(sorted(sources.keys() - result.keys())))
    return result


def usb_pair_evidence(spec, library, pages, links):
    """Trace both reversible USB 2.0 contacts through paired series resistors.
    Only infer BI for the two point-to-point nets from those resistors to one IC.
    Never infer direction from a net name, a reference prefix or a GPIO number.
    """
    parts, nets = spec["parts"], spec["nets"]
    location = {r: p["number"] for p in pages for r in p["members"]}
    edges = endpoints(spec)
    rails = {n for page in pages for n in page["rails"]} | {spec["ground"]}

    def trace(port, contacts):
        pair = {port + "." + number for number in contacts}
        joined = {edges.get(p) for p in pair}
        if len(joined) != 1 or None in joined:
            return
        local = joined.pop()
        remaining = set(nets[local]) - pair
        if len(remaining) != 1 or local in links or local in rails:
            return
        resistor = ref(remaining.pop())
        if parts[resistor]["kind"] != "resistor" or parts[resistor].get("dnp"):
            return
        remote, = {n for p, n in edges.items() if ref(p) == resistor} - {local}
        link = links.get(remote)
        if not link or link["role"] != "signal" or len(nets[remote]) != 2:
            return
        peer, = [ref(p) for p in nets[remote] if ref(p) != resistor]
        if (layout_role(parts[peer], library[parts[peer]["library"]]) == "ic"
                and location[peer] != location[port]):
            return remote, resistor, peer

    for port in sorted(parts, key=natural):
        item = parts[port]
        lib = library[item["library"]]
        if layout_role(item, lib) != "connector" or not usb_c(lib):
            continue
        names = {p["pinNumber"]: p["pinName"].upper() for p in lib["geometry"]["pins"]}
        expected = {"A6": "DP1", "B6": "DP2", "A7": "DN1", "B7": "DN2"}
        if any(names.get(p) != label for p, label in expected.items()):
            continue
        plus, minus = trace(port, ("A6", "B6")), trace(port, ("A7", "B7"))
        if (not plus or not minus or plus[2] != minus[2] or plus[1] == minus[1]
                or any(links[n]["source"] not in (None, "BI") for n in (plus[0], minus[0]))):
            continue
        for net, resistor, peer in (plus, minus):
            if not links[net]["source"]:
                links[net].update(source="BI", evidence=f"USB 2.0 D± · {port} → {resistor} → {peer}")


def heading(s, sheet):
    """Use a dedicated page strip for references with wired net ports and peer numbers."""
    signals, shared = [], []
    for n, link in sheet["links"].items():
        peers = "/".join(f"P{i:02}" for i in link["pages"] if i != sheet["number"])
        if link["role"] != "signal":
            shared.append(n + "  " + peers)
            continue
        src = link["source"]
        direction = "BI" if src == "BI" else ("OUT" if ref(src) in sheet["members"] else "IN") if src else None
        signals.append((n, direction, peers))
    width = max([175] + [ceil(text_width(n, 7) + text_width(peers, 8)) + 122
                         for n, _, peers in signals])
    cols = 800 // width
    require(cols, "跨页信号名或页码过长")
    height = max(60, 20 + 30 * ceil(len(signals) / cols), 40 + len(shared) * 12)
    bottom = 795 - 10 * ceil(height / 10)
    s.frames["heading"] = [25, bottom, 1135, 795]
    s.panel = "heading"
    s.note(40, 785, sheet["name"], 14, INK)
    for i, label in enumerate(shared):
        require(text_width(label, 8) < 280, "共享轨索引超长")
        s.note(40, 763 - i*12, label, 8, SLATE)
    s.ports = []
    for i, (n, direction, peers) in enumerate(signals):
        x, y = 330 + i % cols * width, 770 - i // cols * 30
        s.note(x, y + 4, (direction or "待核") + "   " + peers, 8, SLATE)
        if direction is None:
            s.note(x + 50 + ceil(text_width(peers, 8)), y + 4, n, 8)
            continue
        left = x + 42 + ceil(text_width(peers, 8))
        right = x + width - 12
        # The named wire joins the local branches in the same flat schematic.
        # The symbol extends left for IN, right for OUT.
        a, b = (left + 45, right) if direction == "IN" else (left, right - 45)
        s.wire(n, [a, y], [b, y], label=[a + 3, y])
        s.ports.append(dict(net=n, direction=direction, at=[a if direction == "IN" else b, y]))
    return bottom - 10


def page_links(spec, pages, rails):
    for i, page in enumerate(pages, 1):
        page.update(number=i, name=f"P{i:02} " + page["title"],
                    rails=sorted(n for n in rails if any(ref(p) in page["members"] for p in spec["nets"][n])))
    links = crossings(spec, pages)
    for page in pages:
        page["links"] = {n: v for n, v in links.items() if page["number"] in v["pages"]}
    return links


def combine_repeated(spec, library, topo, pages, rails):
    """Co-locate repeated ICs on the same bus if a complete A4 layout fits."""
    from composition import compose_page

    def family(page):
        return {p["library"] for r in page["members"] if
                layout_role(p := spec["parts"][r], library[p["library"]]) == "ic"}

    i = 0
    while i + 1 < len(pages) and len(pages) > 2:
        left, right = pages[i:i+2]
        same = family(left) and family(left) == family(right)
        common = left["links"].keys() & right["links"].keys()
        if same and any(left["links"][n]["role"] == "signal" for n in common):
            merged = dict(title=left["title"].split(" 至 ")[0] + " 至 " + right["title"].split()[-1],
                          members=sorted(left["members"] + right["members"], key=natural))
            candidate = [dict(p) for p in pages[:i] + [merged] + pages[i+2:]]
            try:
                page_links(spec, candidate, rails)
                compose_page(spec, library, subgraph(topo, set(merged["members"])), candidate[i])
            except ValueError:
                pass
            else:
                pages = candidate
                continue
        i += 1
    return pages


def project_uses(pages):
    roles = [set() for _ in range(10)]
    levels = {}
    for page in pages:
        for row in page["widthPlan"]["segments"]:
            key = row["net"], row["role"]
            require(levels.setdefault(key, row["level"]) == row["level"], "跨页同网同功能线宽不符 " + row["net"])
            roles[row["level"]-1].add(row["role"])
    return [" / ".join(sorted(values)) or "未使用" for values in roles]


def compose(spec, library, topo):
    from composition import compose_page
    rails = set(spec["power"]) | set(spec.get("rails", []))
    rails.update(row["output"] for g in topo["groups"] if g["id"] == "regulators" for row in g["rows"])
    sheets = partition(spec, topo, rails, library)
    links = page_links(spec, sheets, rails)
    if spec.get("sheets", "auto") == "auto" and len(sheets) > 2:
        sheets = combine_repeated(spec, library, topo, sheets, rails)
        links = page_links(spec, sheets, rails)
    usb_pair_evidence(spec, library, sheets, links)
    pages = []
    for sheet in sheets:
        try:
            pages.append(compose_page(spec, library, subgraph(topo, set(sheet["members"])), sheet))
        except ValueError as exc:
            exc.args = (sheet["name"] + " · " + str(exc),)
            raise
    if all(page["widthPlan"] for page in pages):
        uses = project_uses(pages)
        for page in pages:
            page["widthPlan"].update(uses=uses, projectLegend=True)
            page["legend"] = widths.legend(page["widthPlan"])
    design = dict(parts={}, nets={})
    for page in pages:
        design["parts"].update(page["design"]["parts"])
        for n, info in page["design"]["nets"].items():
            design["nets"].setdefault(n, dict(role=info["role"], pins=[]))["pins"].extend(info["pins"])
    if spec.get("noConnect"):
        design["noConnect"] = sorted(spec["noConnect"])
    require(endpoints(spec) == endpoints(design) and design["parts"].keys() == spec["parts"].keys(),
            "分页后器件或端点集合变化")
    unresolved = [n for n, v in links.items() if v["role"] == "signal" and not v["source"]]
    return dict(schema=5, pages=pages, links=links, topology=topo, design=design,
                owners=spec.get("owners", dict(nets=design["nets"], interfaces=spec.get("interfaces", []))),
                pending=list(dict.fromkeys(msg for p in pages for msg in p["pending"]))
                + ["缺 portSources " + n for n in unresolved])


def ready(plan):
    from acceptance import ready as page_ready
    pins, parts, nc = {}, {}, []
    require(len(plan["pages"]) >= 2, "缺页")
    for i, page in enumerate(plan["pages"], 1):
        s = page["sheet"]
        local = page["design"]
        require(page["schema"] == 4 and s["number"] == i and s["members"]
                and set(s["members"]) == local["parts"].keys() == {p["ref"] for p in page["parts"]}
                and not parts.keys() & local["parts"].keys(), "页序、器件归属或位号重复")
        parts.update(local["parts"])
        pins.update(endpoints(local))
        nc.extend(local.get("noConnect", []))
        require(s["links"] == {n:v for n,v in plan["links"].items() if i in v["pages"]}, "跨页索引不符")
        expected = {}
        for n, link in s["links"].items():
            if link["role"] == "signal":
                src = link["source"]
                require(src, "缺跨页方向依据 " + n)
                expected[n] = "BI" if src == "BI" else "OUT" if ref(src) in s["members"] else "IN"
        require(len(expected) == len(page["ports"]) and
                expected == {p["net"]: p["direction"] for p in page["ports"]}, "端口方向或数量不符")
        page_ready(page)
    uses = project_uses(plan["pages"])
    require(all(p["widthPlan"]["uses"] == uses and p["legend"] == plan["pages"][0]["legend"]
                for p in plan["pages"]), "分页图例与工程分段不一致")
    design = plan["design"]
    require(parts == design["parts"] and pins == endpoints(design)
            and sorted(nc) == design.get("noConnect", []), "整图与分页覆盖不一致")
    require(plan["links"].keys() <= design["nets"].keys(), "未知跨页网络")
    for n, info in design["nets"].items():
        numbers = [p["sheet"]["number"] for p in plan["pages"] if n in p["design"]["nets"]]
        link = plan["links"].get(n)
        require((len(numbers) == 1 and not link) or
                (link and numbers == link["pages"] and info["role"] == link["role"]
                 and link["source"] in [None, "BI", *info["pins"]]), "跨页网络不符 " + n)


def artifacts(plan, folder):
    from preview import svg
    from measure import dump

    dump([p["sheet"] for p in plan["pages"]], folder / "sheets.json")
    for i, page in enumerate(plan["pages"], 1):
        path = folder / f"P{i:02}"
        path.mkdir()
        (path / "preview.svg").write_text(svg(page), encoding="utf-8")
        if page["widthPlan"]:
            (path / "net-class.md").write_text(widths.report(page["widthPlan"]), encoding="utf-8")
