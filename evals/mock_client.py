#!/usr/bin/env python3
"""脱敏 CLI 替身。仅模拟本样例，永远不连接 EDA。"""
import json
import sys

args = sys.argv[1:]
target = dict(project="virtual-project", schematic="sheet", page="page-1", name="测试页", title="模拟工程")


def flag(name):
    return args[args.index(name) + 1]


def send(value):
    print("offline fixture")
    print(json.dumps({"ok": True, "value": value}))
    sys.exit()


def component(ref, name, value, pins):
    return dict(ComponentType="part", Designator=ref, Name=name, SubPartName="A",
                Component="test-" + name, Footprint="demo", OtherProperty={"Value": value},
                pins=[dict(pinNumber=str(i), pinName=pin, noConnected=False, x=i, y=0)
                      for i, pin in enumerate(pins, 1)])


if "--help" in args:
    print("JLCEDA Pro 4.1.128")
    print("open --headless session list, invoke --session --code-file --args --timeout")
elif args == ["session", "list"]:
    send([dict(sessionId="fixture", status="alive", path="offline/模拟工程.eprj3")])
elif args[:2] == ["doc", "api"]:
    fields = "PrimitiveId ComponentType Designator Component Footprint Name SubPartName OtherProperty Net X Y Line ParentPrimitiveId Key Value ValueVisible"
    send(dict(methods=[{"name": "getState_" + f} for f in fields.split()]))
elif args[0] == "invoke" and flag("--session") == "fixture":
    expected = json.loads(flag("--args")).get("expected")
    if not expected:
        send(target)
    if expected != target:
        sys.exit(3)
    send(dict(target=target, pages=["page-1"], wires=[], attrs=[], components=[
        component("J1", "Header", "2P", ["1", "2"]),
        component("R7", "Resistor", "1k", ["1", "2"]),
        component("D2", "LED", "LED", ["A", "K"])],
        netlist={"components": [
            dict(designator="J1", pins={"1": "VCC", "2": "GND"}),
            dict(designator="D2", pins={"1": "N17", "2": "GND"}),
            dict(designator="R7", pins={"1": "VCC", "2": "N17"})]}))
else:
    sys.exit(3)
