"""读当前页图元边界，按明确归属聚合。"""

import argparse
import json
from copy import deepcopy
from pathlib import Path

import eda
from capture import select
from groups import named, read, require
from islands import point

FIELDS = {
    "Component": "ComponentType Designator Component Footprint Name SubPartName OtherProperty Net X Y Rotation Mirror Symbol UniqueId AddIntoBom AddIntoPcb",
    "Wire": "Net Line LineWidth LineType Color",
    "Attribute": "ParentPrimitiveId Key Value ValueVisible KeyVisible X Y Rotation FontSize FontName AlignMode Color Bold Italic UnderLine FillColor",
    "Text": "Content X Y Rotation FontSize FontName AlignMode TextColor Bold Italic UnderLine",
    "Rectangle": "TopLeftX TopLeftY Width Height Rotation CornerRadius LineWidth LineType Color FillColor FillStyle BindSchematicPageUuid",
}
FIELDS = {k: ["PrimitiveId", *v.split()] for k, v in FIELDS.items()}


def collect(session, target):
    row = select(eda.sessions(), session)
    require(eda.invoke(session, {}) == target, "身份不符")
    raw = eda.layout(session, dict(target=target, fields=FIELDS))
    require(raw["target"] == target and select(eda.sessions(), session) == row, "会话变化")
    return dict(raw, path=row["path"], unit="10mil")


def bounds(row):
    b = row.get("box")
    require(
        isinstance(b, list)
        and len(b) == 4
        and point(b[:2])
        and point(b[2:])
        and b[0] < b[2]
        and b[1] < b[3],
        f"缺有效边界 {row['PrimitiveId']} {row.get('Key', '')}",
    )
    return b


def parent(row):
    return (row.get("ParentPrimitiveId") or "").split("-")[0]


def visible(row):
    return row["kind"] != "Attribute" or row["KeyVisible"] or row["ValueVisible"]


def envelope(boxes):
    return [fn(v[i] for v in boxes) for i, fn in enumerate((min, min, max, max))]


def measure(raw, plan):
    plan = deepcopy(plan)
    require(
        raw["unit"] == "10mil"
        and plan["project"] == raw["target"]["project"]
        and plan["page"] == raw["target"]["page"],
        "工程、页或单位不符",
    )
    objects = raw["objects"]
    refs = {}
    for k, r in objects.items():
        require(r["PrimitiveId"] == k, "图元 ID 不符")
        if r["kind"] == "Attribute":
            require(parent(r) in objects, f"属性宿主不明 {k}")
        if r.get("ComponentType") == "part":
            ref = r["Designator"]
            require(named(ref) and ref not in refs, f"位号缺失或多单元 {ref}")
            refs[ref] = k
    pad, title = plan["padding"], plan["titleHeight"]
    point([pad, title])
    require(pad > 0 and title > 0 and plan["groups"], "缺边距、标题区或分组")
    assigned, ids = set(), set()
    for g in plan["groups"]:
        gid = g["id"]
        require(named(gid) and gid not in ids and g["members"], f"空组或重复 {gid}")
        ids.add(gid)
        keys = [refs[r] for r in g["members"]] + g["include"]
        require(len(keys) == len(set(keys)) and not assigned.intersection(keys), f"{gid} 共享实体")
        for k in g["include"]:
            r = objects[k]
            require(
                r["kind"] in ("Text", "Wire", "Rectangle") or r.get("ComponentType") == "netflag",
                f"不能额外指定 {k}",
            )
        assigned.update(keys)
        children = [k for k, r in objects.items() if r["kind"] == "Attribute" and parent(r) in keys]
        for ref in g["members"]:
            attrs = {
                objects[k]["Key"]
                for k in children
                if parent(objects[k]) == refs[ref] and objects[k]["ValueVisible"]
            }
            require("Designator" in attrs and attrs & {"Name", "Value"}, f"{ref} 缺可见位号或数值")
        boxes = {k: bounds(objects[k]) for k in keys + children if visible(objects[k])}
        occupied = envelope(boxes.values())
        # Only a single enclosing, unfilled rectangle can represent the existing frame.
        frames = [
            k
            for k in g["include"]
            if objects[k]["kind"] == "Rectangle"
            and boxes[k] == occupied
            and objects[k].get("FillColor") in (None, "", "none")
        ]
        require(len(frames) <= 1, f"{gid} 外框归属不唯一")
        if frames:
            del boxes[frames[0]]
            for k in g["include"]:
                r = objects[k]
                if r["kind"] == "Text" and r.get("Content") == g.get("title"):
                    del boxes[k]
        b = envelope(boxes.values())
        edges = {
            side: [k for k, v in boxes.items() if v[i] == b[i]]
            for i, side in enumerate(("left", "bottom", "right", "top"))
        }
        l, y, r, t = b
        frame = occupied if frames else [l - pad, y - pad, r + pad, t + pad + title]
        if any(k in plan.get("locks", []) or objects[k].get("locked") for k in keys + children):
            g["locked"] = True
        g["measured"] = dict(
            content=b,
            occupied=occupied,
            existingFrame=frames[0] if frames else None,
            frame=frame,
            edges=edges,
            objects=keys + children,
            w=frame[2] - frame[0],
            h=frame[3] - frame[1],
        )
    outside = plan["outside"]
    require(len(outside) == len(set(outside)), "outside 重复")
    require(set(plan.get("locks", [])) <= objects.keys(), "锁定对象已失效")
    require(
        not assigned.intersection(outside)
        and set(outside) | assigned
        == {
            k
            for k, r in objects.items()
            if r["kind"] != "Attribute" and r.get("ComponentType") != "sheet"
        },
        "存在未归属或重复对象，跨块线请显式列入 outside",
    )
    return plan


def dump(data, path):
    with path.open("x") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--session")
    p.add_argument("--target", type=Path)
    p.add_argument("--raw", required=True, type=Path)
    p.add_argument("--plan", type=Path)
    p.add_argument("--out", type=Path)
    args = p.parse_args()
    if args.session:
        dump(collect(args.session, read(args.target)), args.raw)
    if args.plan:
        try:
            dump(measure(read(args.raw), read(args.plan)), args.out)
        except (KeyError, TypeError, ValueError) as exc:
            p.error(f"边界未验证 {exc}")
