"""Read-only replay of the four-page 4.1.128 AXP2101 Linear MinTest V1 failure."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from draw import line_union, wired
from groups import read, require

FIXTURE = ROOT / "evals/drawing/axp-linear-v1.json"
# Reviewed local endpoints on the saved drawing, independent of wire labels.
LOCAL = {
    "01_PMIC_Power": {"VREF": {"U1": [485, 490], "C1": [295, 520]}},
    "03_Measurement": {
        "DCDC1": {"L1": [270, 180], "C10": [380, 200]},
        "DCDC2": {"L2": [620, 180], "C13": [730, 200]},
        "DCDC3": {"L3": [270, 450], "C16": [380, 470]},
        "DCDC4": {"L4": [620, 450], "C19": [730, 470]},
        "DCDC5": {"L5": [270, 710], "C36": [380, 730]},
    },
}


def page(path):
    live = {}
    active = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        header, body = line.split("||", 1)
        meta = json.loads(header)
        data = body.removesuffix("|")
        if meta["type"] == "DOCHEAD":
            require(not active, "预期最后一个文档是唯一图页")
            active = json.loads(data)["docType"] == "SCH_PAGE"
        elif active:
            key = meta["type"], meta["id"]
            if data:
                live[key] = json.loads(data)
            else:
                live.pop(key, None)
    require(active, "缺图页")
    parts, wires = {}, {k: dict(labels=[], lines=[]) for t, k in live if t == "WIRE"}
    for (kind, key), obj in live.items():
        if kind == "ATTR" and obj["key"] == "Designator":
            component = live["COMPONENT", obj["parentId"]]
            parts[obj["value"]] = [component["x"], component["y"], component["rotation"]]
        if kind == "ATTR" and obj["key"] == "NET" and obj["valueVisible"]:
            wires[obj["parentId"]]["labels"].append([obj["value"], obj["x"], obj["y"]])
        if kind == "LINE":
            wires[obj["lineGroup"]]["lines"].append(
                [obj[k] for k in ("startX", "startY", "endX", "endY", "strokeWidth")]
            )
    return dict(parts=parts, wires=list(wires.values()))


def extract(project):
    files = sorted((project / "sch/AXP2101_MinTest").glob("*.esch2"))
    require(len(files) == 4, "仅用于四页 Linear MinTest V1")
    return {f.stem: page(f) for f in files}


def diagnose(pages):
    require(LOCAL.keys() <= pages.keys(), "缺少受检页")
    counts = dict(pages=len(pages), parts=0, wires=0, labels=0, segments=0, defaultWidths=0)
    duplicates, islands = [], []
    for name, data in pages.items():
        counts["parts"] += len(data["parts"])
        counts["wires"] += len(data["wires"])
        paths = []
        for wire in data["wires"]:
            labels = wire["labels"]
            require(len(labels) == 1 and wire["lines"], "夹具需要每组唯一可见标签和线段")
            counts["labels"] += len(labels)
            net = labels[0][0]
            for x, y, u, v, width in wire["lines"]:
                counts["segments"] += 1
                counts["defaultWidths"] += width is None
                paths.append((net, [x, y], [u, v]))
        for net in sorted({n for n, _, _ in paths}):
            seen = []
            for n, a, b in paths:
                if n != net:
                    continue
                segment = dict(net=n, line=a + b)
                line_union([segment])
                try:
                    line_union(seen + [segment])
                except ValueError:
                    duplicates.append([name, net, a, b])
                else:
                    seen.append(segment)
        for net, pins in LOCAL.get(name, {}).items():
            require(pins.keys() <= data["parts"].keys(), "缺受检器件")
            ends = [xy for n, a, b in paths if n == net for xy in (a, b)]
            require(all(xy in ends for xy in pins.values()), "原图受检锚点已变化 " + net)
            if not wired(paths, net, pins.values()):
                islands.append([name, net, *pins])
    return dict(counts=counts, overlaps=duplicates, localGaps=islands)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, help="核对原工程和仓库内的脱敏投影")
    args = parser.parse_args()
    pages = read(FIXTURE)
    if args.project:
        require(extract(args.project) == pages, "实际工程与回归投影不同")
    print(json.dumps(diagnose(pages), ensure_ascii=False, indent=2))
