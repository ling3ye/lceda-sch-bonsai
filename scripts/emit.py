"""单页局部编辑，按目标路径自动选择会话。默认仅生成一次操作的预演。"""

import argparse
import json
import subprocess
from pathlib import Path

import eda
from edit_session import edit_session
from project import check_journal
from route import route, check_route
from translate import check_move, movement, shift
from compare import compare
from evidence import verified
from groups import read, require, named
from lint import fits, overlap, box
from measure import FIELDS, bounds, collect, dump, measure, parent, visible


def clear(raw, plan, keys, frame):
    require(
        fits(frame, box(plan["area"]))
        and not any(overlap(frame, box(b), True) for b in plan["reserved"]),
        "越界或压标题栏",
    )
    for k, r in raw["objects"].items():
        host = raw["objects"][parent(r)] if r["kind"] == "Attribute" else r
        if host.get("ComponentType") == "sheet" or k in keys or not visible(r):
            continue
        require(not overlap(frame, bounds(r), True), f"碰撞或未归属 {k}")


def preview(raw, plan, group, op, **opts):
    measured = measure(raw, plan)
    matches = [g for g in measured["groups"] if g["id"] == group]
    require(len(matches) == 1, f"未找到唯一分组 {group}")
    g = matches[0]
    m = g["measured"]
    keys = m["objects"]
    require(
        not g.get("locked")
        and not set(keys).intersection(plan["locks"])
        and not any(raw["objects"][k].get("locked") for k in keys),
        f"{group} 含锁定对象",
    )
    if op == "route":
        return route(raw, plan, group, keys, opts["net"], opts["view"])
    if op == "move":
        move = movement(raw["objects"], keys, opts["delta"])
        clear(raw, plan, keys, m["occupied"])
        clear(raw, plan, keys, shift(m["occupied"], move["delta"]))
        return dict(op=op, group=group, **move)
    if op == "frame":
        require(
            not any(raw["objects"][k]["kind"] == "Rectangle" for k in keys),
            "组内已有框，核对原操作记录，禁止叠加",
        )
        frame = m["frame"]
        clear(raw, plan, keys, frame)
        title = g["title"]
        require(
            named(title) and len(title.splitlines()) == 1 and title == title.strip(), "需要单行标题"
        )
        at = [m["content"][0], m["content"][3] + plan["titleHeight"]]
        return dict(op=op, group=group, frame=frame, title=title, at=at)
    raise ValueError("未知操作")


def drawing(objects):
    """仅分离图纸保存时间，保留其可见性、位置和其余属性。"""
    result, stamps = {}, {}
    for k, r in objects.items():
        row = dict(r)
        if r.get("ComponentType") == "sheet":
            props = row["OtherProperty"] = dict(r["OtherProperty"])
            stamps[k] = props.pop("@Update Time", None)
        elif r.get("Key") == "@Update Time" and objects[parent(r)].get("ComponentType") == "sheet":
            stamps[k] = row.pop("Value")
        result[k] = row
    return result, stamps


def unchanged(before, after, excluded):
    for k in (before.keys() | after.keys()) - set(excluded):
        if before.get(k) != after.get(k):
            a, b = before.get(k, {}), after.get(k, {})
            diff = {f: [a.get(f), b.get(f)] for f in a.keys() | b.keys() if a.get(f) != b.get(f)}
            raise ValueError(f"范围外变化 {k} {diff}")


def audit(before, after, design, action, receipt):
    require(before["target"] == after["target"] and before["path"] == after["path"], "回读身份变化")
    left, right = verified(before, design), verified(after, design)
    diff = compare(left, right)
    require(diff["accept"], str(diff))
    a, old_time = drawing(before["objects"])
    b, new_time = drawing(after["objects"])
    ids = receipt["created"]
    defaults = []
    islands = None
    if action["op"] == "route":
        islands = check_route(a, b, action, ids, right, unchanged)
    elif action["op"] == "move":
        require(not ids, "意外新增图元")
        defaults = check_move(a, b, action, unchanged)
    elif action["op"] == "frame":
        require(
            len(ids) == 2 and len(set(ids)) == 2 and not set(ids).intersection(a), "创建数量异常"
        )
        unchanged(a, b, ids)
        rect, text = [b[k] for k in ids]
        l, y, r, top = action["frame"]
        require(
            rect["kind"] == "Rectangle"
            and rect["LineType"] == rect["LineWidth"] == 1
            and [rect["TopLeftX"], rect["TopLeftY"], rect["Width"], rect["Height"]]
            == [l, top, r - l, top - y],
            "框位置或线型异常",
        )
        require(
            text["kind"] == "Text"
            and text["Content"] == action["title"]
            and [text["X"], text["Y"]] == action["at"]
            and fits(bounds(text), [l, action["at"][1], r, top]),
            "标题内容或边界异常",
        )
    else:
        raise ValueError("未知操作")
    return dict(
        comparison=diff,
        outside_changes=0,
        flag_defaults=defaults,
        islands=islands,
        save_times=[old_time, new_time],
    )


def isolated(session, raw, registration):
    path = Path(raw["path"])
    require(
        path.is_file()
        and path.suffix == ".eprj3"
        and str(path.resolve()) == str(path)
        and registration["path"] == str(path)
        and registration["target"] == raw["target"]
        and registration["created_for_test"] is True
        and registration["original_project"]
        and registration["original_project"] != raw["target"]["project"],
        "没有独立测试身份",
    )
    rows = [
        r
        for r in eda.query(["session", "list"])
        if r["status"] == "alive"
        and (r["sessionId"] == session or (r.get("path") and Path(r["path"]).resolve() == path))
    ]
    require(
        len(rows) == 1
        and rows[0]["sessionId"] == session
        and rows[0]["path"] == str(path)
        and rows[0]["origin"] == "cli"
        and rows[0]["headless"] is True,
        "需要独占的测试后台会话",
    )


def execute(session, raw, registration, design, action, folder, *, binding=None, plan=None):
    def validate(snapshot):
        if binding is None:
            isolated(session, snapshot, registration)
        else:
            require(binding.path == Path(snapshot["path"]).resolve(), "工程路径不符")
            binding.verify(session, snapshot["target"])

    validate(raw)
    now = collect(session, raw["target"])
    if folder.exists():
        result = read(folder / "result.json") if (folder / "result.json").exists() else {}
        require(
            result.get("action") == action
            and result.get("target") == raw["target"]
            and result.get("complete"),
            "记录不符或未完成，隔离副本",
        )
        audit(raw, now, design, action, result["receipt"])
        require(now["objects"] == read(folder / "after.json")["objects"], "归属或基线已变化")
        return {"status": "已完成，无写入"}
    require(
        all(now[k] == raw[k] for k in ("objects", "target", "path", "pages", "library", "netlist")),
        "基线过期",
    )
    require(compare(verified(raw, design), verified(now, design))["accept"], "网表已变化")
    validate(now)
    check_journal(Path(raw["path"]).resolve().parent, folder, editing=True)
    folder.mkdir(parents=True)
    dump(dict(action=action, target=raw["target"], session=session,
              mode=binding.mode if binding else "isolated"), folder / "intent.json")
    dump(now, folder / "before.json")
    try:
        receipt = eda.layout(
            session,
            dict(fields=FIELDS, target=raw["target"], action=action, baseline=raw["objects"]),
            source=(raw, plan, design),
            **({"binding": binding} if binding else {}),
        )
        dump(receipt, folder / "receipt.json")
        after = collect(session, raw["target"])
        dump(after, folder / "after.json")
        result = audit(raw, after, design, action, receipt)
        result.update(complete=True, action=action, receipt=receipt, target=raw["target"])
        dump(result, folder / "result.json")
        return result
    except Exception as exc:
        dump(dict(complete=False, error=str(exc), path=raw["path"]), folder / "incomplete.json")
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("raw", "plan", "design"):
        p.add_argument("--" + k, required=True, type=Path)
    p.add_argument("--group", required=True)
    p.add_argument("--op", required=True, choices=["frame", "move", "route"])
    p.add_argument("--net")
    p.add_argument("--delta", type=int, nargs=2)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--apply", nargs="?", const="auto", metavar="SESSION")
    mode.add_argument("--after", type=Path)
    p.add_argument("--registration", type=Path)
    p.add_argument("--journal", type=Path)
    args = p.parse_args()
    raw, plan, design = map(read, (args.raw, args.plan, args.design))
    view = verified(raw, design)
    action = preview(raw, plan, args.group, args.op, delta=args.delta, net=args.net, view=view)
    print(json.dumps(action, ensure_ascii=False), flush=True)
    if args.after:
        after = read(args.after)
        new = after["objects"].keys() - raw["objects"].keys()
        kinds = {"frame": ["Rectangle", "Text"], "move": [], "route": ["Wire"]}[args.op]
        created = [k for kind in kinds for k in new if after["objects"][k]["kind"] == kind]
        print(
            json.dumps(audit(raw, after, design, action, dict(created=created)), ensure_ascii=False)
        )
    if args.apply:
        require(args.journal, "缺操作目录")
        if args.registration:
            require(args.apply != "auto", "独立测试登记需要指定会话")
            result = execute(args.apply, raw, read(args.registration), design, action, args.journal, plan=plan)
        else:
            require(args.apply == "auto", "自动选择请使用 --apply，指定测试会话需登记")
            with edit_session(raw["path"], raw["target"]) as binding:
                print(binding.mode, binding.session, flush=True)
                result = execute(binding.session, raw, None, design, action, args.journal,
                                 binding=binding, plan=plan)
        print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired) as exc:
        raise SystemExit(f"未通过，停止操作：{exc}") from None
