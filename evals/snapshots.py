"""按需生成脱敏输入。python3 evals/snapshots.py 新目录"""
import json
import sys
from copy import deepcopy
from pathlib import Path


def part(ref, page, value, left, right, x):
    return dict(ref=ref, page=page, unit="A", device=ref[0], footprint="test-" + ref[0],
                value=value, pins={str(i + 1): dict(state="connected", net=net,
                name=str(i + 1), xy=[x + i * 10, 0]) for i, net in enumerate((left, right))})


def base():
    return dict(project="demo", pages=["P1", "P2"],
                coverage=dict.fromkeys("pages parts pins units hidden nc ports nets".split(), True),
                ports=[], parts=[part("J1", "P1", "header", "VCC", "GND", -30),
                                 part("R7", "P1", "1k", "VCC", "N17", 0),
                                 part("D2", "P1", "LED", "N17", "GND", 40),
                                 part("R8", "P2", "1k", "VCC", "N18", 0),
                                 part("D3", "P2", "LED", "N18", "GND", 40)],
                nets={n: dict(name=n, scope="board", kind="named",
                              role="power" if n in ("VCC", "GND") else "signal")
                      for n in ("VCC", "GND", "N17", "N18")},
                geometry=dict(complete=True, pages=["P1","P2"], labels=[], junctions=[],
                              wires=[dict(net=n, page=p, points=[[10, 0], [40, 0]]) for n,p in (("N17","P1"),("N18","P2"))]))


def cases():
    original = base()
    yield "base", original
    moved = deepcopy(original)
    moved["parts"].reverse()
    moved["parts"][0]["pins"]["1"]["xy"][0] += 60
    moved["parts"][0]["primitiveId"] = "changed"
    yield "a", moved
    swap = deepcopy(original)
    swap["parts"][1]["pins"]["2"]["net"] = "N18"
    swap["parts"][3]["pins"]["2"]["net"] = "N17"
    yield "b", swap
    merge = deepcopy(original)
    del merge["nets"]["N18"]
    for p in merge["parts"]:
        for pin in p["pins"].values():
            if pin["net"] == "N18":
                pin["net"] = "N17"
    yield "c", merge
    split = deepcopy(original)
    split["nets"]["extra"] = dict(split["nets"]["N17"], name="extra")
    split["parts"][2]["pins"]["1"]["net"] = "extra"
    yield "d", split
    renamed = deepcopy(original)
    renamed["nets"]["N17"]["name"] = "LIGHT"
    yield "e", renamed
    partial = deepcopy(original)
    partial["pages"].remove("P2")
    partial["parts"] = partial["parts"][:3]
    del partial["nets"]["N18"]
    yield "f", partial
    labels = deepcopy(original)
    labels["geometry"].update(
        wires=labels["geometry"]["wires"][1:] + [dict(page="P1", net="N17", points=[[x, 0], [y, 0]]) for x, y in ((10, 11), (40, 39))],
        labels=[dict(page="P1", net="N17", xy=[x, 0], name="N17") for x in (11, 39)])
    yield "labels", labels


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    directory.mkdir(parents=True, exist_ok=False)
    for name, data in cases():
        (directory / (name + ".json")).write_text(json.dumps(data, indent=2))
    (directory / "groups.json").write_text(json.dumps(dict(project="demo", pending=[], groups=[
        dict(id="interface", members=["J1"]), dict(id="led", members=["R7", "D2", "R8", "D3"])
    ])))
