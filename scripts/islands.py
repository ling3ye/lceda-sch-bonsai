"""检查块内同页信号支路。几何连通只由实际线段和明确结点证明。"""
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

from groups import named, read, require


def point(xy):
    require(isinstance(xy, (list, tuple)) and len(xy) == 2 and all(
        type(v) in (int, float) and math.isfinite(v) for v in xy), "缺坐标")
    return tuple(xy)


def on_segment(p, a, b):
    x, y = p
    return ((x - a[0]) * (b[1] - a[1]) == (y - a[1]) * (b[0] - a[0])
            and min(a[0], b[0]) <= x <= max(a[0], b[0])
            and min(a[1], b[1]) <= y <= max(a[1], b[1]))


def connected(geometry, page, net, name, pins):
    """线段为图节点。折线内部连通，不把两线内部的交叉当作结点。"""
    def rows(key):
        for item in geometry[key]:
            if item["page"] == page and item["net"] == net:
                yield item

    lines, parent = [], {}

    def root(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        parent[root(x)] = root(y)

    for w in rows("wires"):
        points = list(map(point, w["points"]))
        require(len(points) > 1, "导线端点不足")
        for a, b in zip(points, points[1:]):
            require(a != b, "退化线段")
            lines.append((a, b))
            union(a, b)
    for j in rows("junctions"):
        xy = point(j["xy"])
        for a, b in lines:
            if on_segment(xy, a, b):
                union(xy, a)

    def anchor(xy):
        xy = point(xy)
        hits = {root(a) for a, b in lines if on_segment(xy, a, b)}
        require(len(hits) <= 1, f"交叉点 {xy} 锚点不明确")
        return next(iter(hits), root(xy))

    clusters = defaultdict(list)
    for key, xy in pins.items():
        clusters[anchor(xy)].append(key)
    if len(clusters) == 1:
        return None
    labels = {anchor(lab["xy"]) for lab in rows("labels") if lab["name"] == name}
    require(clusters.keys() <= labels, "缺少同名标签或导线证据")
    return list(clusters.values())


def check(data, draft):
    require(named(data.get("project")) and draft["project"] == data["project"], "分组工程不符")
    owners, ids = {}, set()
    for g in draft["groups"]:
        require(named(g["id"]) and g["id"] not in ids, "缺分组 ID 或重复分组")
        ids.add(g["id"])
        for ref in g["members"]:
            require(ref not in owners, f"重复实体 {ref}")
            owners[ref] = g["id"]
    pending = draft.get("pending", [])
    refs = {p["ref"] for p in data["parts"]}
    require(refs and not set(owners).intersection(pending) and set(owners).union(pending) == refs,
            "分组缺失、冲突或有虚构成员")
    geometry = data.get("geometry") or {}
    missing, skipped, findings = [], [], []
    if not geometry.get("complete"):
        missing.append("几何覆盖未确认")
    buckets = defaultdict(dict)
    for p in data["parts"]:
        ref = p["ref"]
        if ref in pending:
            missing.append(f"{ref} 归属待定")
            continue
        if not p["pins"]:
            missing.append(f"{ref} 无引脚")
        for num, pin in p["pins"].items():
            key = f"{ref}[{p.get('unit')}].{num}"
            if pin.get("state") in ("open", "nc"):
                continue
            net = pin.get("net")
            if pin.get("state") != "connected" or net not in data["nets"]:
                missing.append(f"{key} 连接未知")
                continue
            bucket = buckets[owners[ref], p["page"], net]
            require(key not in bucket, f"重复端点 {key}")
            bucket[key] = pin.get("xy")
    checked = 0
    for (gid, page, net), pins in buckets.items():
        item = data["nets"][net]
        name = item.get("name")
        desc = f"{gid}/{page}/{name or net} {', '.join(pins)}"
        if len(pins) < 2 or item.get("role") in ("power", "ground"):
            skipped.append(desc + " 无块内多端支路或为电源地")
            continue
        if any(port.get("net") == net and port.get("page") == page for port in data["ports"]):
            skipped.append(desc + " 端口边界")
            continue
        try:
            require(item.get("role") == "signal" and named(item.get("scope")) and
                    named(name), "网络用途、名称或域未知")
            require(geometry.get("complete") is True and page in geometry["pages"]
                    and page in data["pages"], "几何覆盖不足")
            require(all(isinstance(geometry.get(k), list) for k in
                        ("wires", "junctions", "labels")), "缺导线、结点或标签数据")
            groups = connected(geometry, page, net, name, pins)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            missing.append(f"{desc} 未验证 {exc}")
            continue
        checked += 1
        if groups:
            findings.append(dict(group=gid, page=page, net=name, scope=item["scope"],
                                 clusters=groups, advice="块内相邻摆放，以正交实线连接各支路，保留原网名"))
    return dict(status="未验证" if missing or not checked else "有提示" if findings else "无提示",
                checked=checked, findings=findings, missing=missing, skipped=skipped,
                unit="同一组、同一页、同一信号网计一项")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("groups", type=Path)
    args = parser.parse_args()
    try:
        result = check(read(args.snapshot), read(args.groups))
    except (ValueError, OSError, TypeError, KeyError, AttributeError) as exc:
        parser.error(f"未验证 {exc}")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit(2 if result["status"] == "未验证" else int(bool(result["findings"])))


if __name__ == "__main__":
    main()
