"""Create, draw, then independently collect all pages in one new folder project."""
import base64
from io import BytesIO
import re
from pathlib import Path
from zipfile import ZipFile

import acceptance
import eda
import guard
import project
import widths
from emit import isolated
from groups import require
from measure import FIELDS, collect, dump
from reopen import opened, operation


def audit_ports(raw, plan):
    actual = []
    for row in raw["objects"].values():
        if row.get("ComponentType") != "netport":
            continue
        pin, = row["pins"]
        n, direction, at = row["Net"], pin["pinType"], [pin["x"], pin["y"]]
        require(row["Name"] == n and row["Symbol"]["name"] == "Netport-" + direction
                and [row["X"], row["Y"]] == at and pin["noConnected"] is False,
                "跨页端口属性或锚点不符 " + n)
        require(any(w["kind"] == "Wire" and w["Net"] == n and
                    tuple(at) in zip(w["Line"][::2], w["Line"][1::2]) for w in raw["objects"].values()),
                "端口没有接到同名实线 " + n)
        actual.append(dict(net=n, direction=direction, at=at))
    require(sorted(actual, key=lambda p:p["net"]) == sorted(plan["ports"], key=lambda p:p["net"]),
            "实际端口清单与分页不符")


def audit(raw, plan):
    import draw

    acceptance.ready(plan)
    require(raw.get("schema") == "sheets-readback-v1" and len(raw["sheets"]) == len(plan["pages"]),
            "缺整图分页回读")
    views = raw["sheets"]
    first = views[0]
    ids = {v["target"]["page"] for v in views}
    require(len(ids) == len(views), "重复页")
    results = []
    for view, page in zip(views, plan["pages"]):
        target = view["target"]
        require(set(view["pages"]) == ids and len(view["pages"]) == len(ids)
                and all(target[k] == first["target"][k] for k in ("project", "schematic", "title"))
                and view["path"] == first["path"] and target["name"] == page["sheet"]["name"],
                "页清单、顺序、名称或工程身份不符")
        acceptance.names(plan["owners"], view["netlist"])
        audit_ports(view, page)
        result = draw.audit(view, page, book=plan["design"])
        results.append(dict(result, name=target["name"], ports=len(page["ports"])))
    return dict(status="一致", sheets=results, parts=len(plan["design"]["parts"]),
                nets=len(plan["design"]["nets"]), pins=sum(r["pins"] for r in results),
                noConnect=plan["design"].get("noConnect", []), links=plan["links"], pending=plan["pending"])


def focus(sid, reg, target):
    ids = [t["page"] for t in reg["targets"]]
    operation(sid, target, ids, "focus")
    view = collect(sid, target)
    require(len(view["pages"]) == len(ids) and set(view["pages"]) == set(ids), "采集页集变化")
    isolated(sid, view, dict(reg, target=target))
    return view


def unpack(data, targets, ext):
    """Match by both document number and exact title. Do not extract archive paths."""
    with ZipFile(BytesIO(data)) as archive:
        names = archive.namelist()
        require(len(names) == len(targets) == len(set(names)), "多页导出数量不符或重复")
        result = []
        for i, target in enumerate(targets, 1):
            suffix = rf"_{i}-{re.escape(target['name'])}_\d{{4}}-\d{{2}}-\d{{2}}\.{ext}$"
            hits = [name for name in names if re.search(suffix, name)]
            require(len(hits) == 1, "无法匹配导出页 " + target["name"])
            result.append(archive.read(hits[0]))
        return result


def rendered(view, svg):
    canvas = dict(w=[dict(primitiveId=w["PrimitiveId"], net=w["Net"], line=w["Line"])
                     for w in view["objects"].values() if w["kind"] == "Wire"], r=[], t=[])
    return widths.rendered(canvas, BytesIO(svg))["segments"]


def read_all(sid, reg, folder, *, reopened=False):
    targets = reg["targets"]
    views = [focus(sid, reg, target) for target in targets]
    ids = [t["page"] for t in targets]

    def export(op, ext):
        data = base64.b64decode(operation(sid, targets[-1], ids, op), validate=True)
        return unpack(data, targets, ext)

    for view, svg in zip(views, export("vectors", "svg")):
        view["rendered"] = rendered(view, svg)
    raw = dict(schema="sheets-readback-v1", sheets=views)
    dump(raw, folder / ("reopened.json" if reopened else "after.json"))
    if reopened:
        for i, data in enumerate(export("image", "png"), 1):
            require(data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xae\x42\x60\x82"),
                    "实际 PNG 导出失败或不完整")
            (folder / f"P{i:02}/final.png").write_bytes(data)
    return raw


def create(sid, reg, plan, folder, source):
    isolated(sid, reg, reg)
    targets = eda.new_sheets(sid, reg["target"], plan, source)
    require(len(targets) == len(plan["pages"]) == len({t["page"] for t in targets})
            and targets[0]["page"] == reg["target"]["page"]
            and all(t == dict(reg["target"], name=p["sheet"]["name"], page=t["page"])
                    for t, p in zip(targets, plan["pages"])), "分页登记不符")
    reg.update(targets=targets, target=targets[0])
    guard.require_phase("build")["targets"] = targets
    dump(reg, folder / "registration.json")
    project.verify_index(Path(reg["path"]), targets[0], targets)
    for i, target in enumerate(targets, 1):
        sub = folder / f"P{i:02}"
        view = focus(sid, reg, target)
        dump(view, sub / "before.json")
        receipt = eda.draw(sid, dict(target=target, fields=FIELDS, baseline=view["objects"],
                                     action=dict(plan=plan)), source=source)
        dump(receipt, sub / "receipt.json")
    audit(read_all(sid, reg, folder), plan)


def finish(reg, plan, folder):
    project.verify_index(Path(reg["path"]), reg["target"], reg["targets"])
    with opened(reg, len(reg["targets"])) as sid:
        result = audit(read_all(sid, reg, folder, reopened=True), plan)
    result.update(reopened=True, programReview="passed", visualReview="待逐页检查 P*/final.png")
    dump(result, folder / "result.json")
    return dict(path=reg["path"], targets=reg["targets"], result=result)
