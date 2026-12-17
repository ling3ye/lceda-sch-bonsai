"""仅离线复核第三阶段的单页实测包。"""

from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from emit import audit, compare, preview, verified
from evidence import pads
from groups import read, require
from islands import check
from measure import visible
from translate import normalized


def visible_state(raw):
    """重开后派生的引脚属性 ID 会变，按宿主、内容、样式及几何逐项比较，保留重数。"""
    state = Counter()
    for r in raw["objects"].values():
        if not visible(r):
            continue
        row = normalized(r)
        if r["kind"] == "Attribute":
            del row["PrimitiveId"]
        if r.get("ComponentType") == "sheet":
            row["OtherProperty"] = {
                k: v
                for k, v in r["OtherProperty"].items()
                if k not in ("@Create Time", "@Update Time")
            }
        state[json.dumps(row, sort_keys=True, ensure_ascii=False)] += 1
    return state


def review(root):
    d = root / "Review"
    spec = read(root / "design.json")
    raw = read(d / "stable.json")
    plan = read(d / "plan.json")
    reports = {}
    for op in ("frame", "move", "route"):
        after = read(d / op / "after.json")
        result = read(d / op / "result.json")
        receipt = result["receipt"]
        require(
            result["complete"]
            and result["target"] == raw["target"]
            and receipt["ready"]["ok"]
            and receipt["disk"]["ok"]
            and receipt["disk"]["value"]["pendingDocs"] == [],
            "缺少一致性或落盘证据",
        )
        view = verified(raw, spec)
        action = preview(raw, plan, "indicator", op, delta=[20, 0], net="N17", view=view)
        reports[op] = audit(raw, after, spec, action, receipt)
        if op == "frame":
            repeat = read(d / "second.json")
            audit(raw, repeat, spec, action, receipt)
            require(repeat["objects"] == after["objects"], "第二次回读不同")
            plan = read(d / "framed-plan.json")
        if op == "route":
            before = check(view, plan)
            require(
                len(before["findings"]) == 1 and not reports[op]["islands"]["findings"],
                "孤岛数不符",
            )
            require(pads(raw["pads"]) == pads((d / "labels.net").read_text()), "标签版 PADS 不符")
        raw = after
    final = read(d / "reopened.json")
    require(visible_state(raw) == visible_state(final), "重开后可见对象变化")
    require(pads(final["pads"]) == pads((d / "final.net").read_text()), "最终 PADS 不符")
    reports["reopen"] = compare(verified(raw, spec), verified(final, spec))
    require(reports["reopen"]["accept"], "重开后网表变化")
    neg = root / "Negative"
    bad = read(neg / "negative.json")
    view = verified(bad, read(neg / "design.json"))
    for op, reason in (("move", "跨边界实线"), ("route", "3 个端点")):
        try:
            preview(
                bad, read(neg / "plan2.json"), "indicator", op, net="N17", delta=[20, 0], view=view
            )
        except ValueError as exc:
            require(reason in str(exc), str(exc))
            reports[op + "_blocked"] = str(exc)
        else:
            raise ValueError("反例未拦截 " + op)
    return reports


if __name__ == "__main__":
    print(json.dumps(review(Path(sys.argv[1])), ensure_ascii=False, indent=2))
