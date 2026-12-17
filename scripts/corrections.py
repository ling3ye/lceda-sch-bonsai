"""项目内一次分组纠正。保留原草案，重新计算时单独应用覆盖。"""

import argparse
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from groups import index_source, named, read, require, strings, validate


def signatures(source):
    """绑定器件描述和可见逐脚连接，忽略输入顺序。"""
    by_ref = {ref: {} for ref in source["parts"]}
    for pin, net in index_source(source).items():
        by_ref[pin.split(".")[0]][pin] = net
    return {
        ref: hashlib.sha256(json.dumps([desc, by_ref[ref]], sort_keys=True).encode()).hexdigest()
        for ref, desc in source["parts"].items()
    }


def group_by_id(draft, gid):
    for group in draft["groups"]:
        if group["id"] == gid:
            return group
    raise ValueError(f"覆盖失效，找不到目标组 {gid}")


def correction(source, draft, ref, gid, lock):
    base = validate(source, draft)
    require(ref in source["parts"], f"未知器件 {ref}")
    target = group_by_id(base, gid)
    before = next((g["id"] for g in base["groups"] if ref in g["members"]), "pending")
    members = list(target["members"])
    if ref not in members:
        members.append(ref)
    return {
        "project": source["project"], "active": True, "ref": ref,
        "from": before, "to": gid, "locked_members": members if lock else [],
        "signatures": signatures(source),
    }


def apply(source, draft, state):
    require(isinstance(source, dict), "输入应为对象")
    require(isinstance(state, dict) and state.get("project") == source["project"],
            "覆盖不属于当前 project，已拒绝")
    require(isinstance(state.get("active"), bool), "无效覆盖状态")
    if not state["active"]:
        return validate(source, draft), []
    ref, old = state.get("ref"), state.get("signatures")
    locked = strings(state.get("locked_members"), "locked_members")
    require(named(ref) and isinstance(old, dict) and ref in old and
            (not locked or ref in locked) and len(locked) == len(set(locked)),
            "覆盖成员记录无效")
    affected = locked or [ref]
    parts = source.get("parts")
    require(isinstance(parts, dict), "缺少 parts")
    removed = [k for k in affected if k not in parts]
    require(not removed, f"覆盖失效，成员已删除 {', '.join(removed)}")
    current = signatures(source)
    changed = sorted(k for k in old.keys() | current.keys() if old.get(k) != current.get(k))
    stale = [k for k in affected if k in changed]
    require(not stale, f"覆盖失效，成员变化 {', '.join(stale)}，请重新确认")
    warnings = [f"其他输入已变化 {', '.join(changed)}，请复核依据"] if changed else []
    result = validate(source, draft)
    target = group_by_id(result, state.get("to"))
    if locked:
        for extra in sorted(set(target["members"]) - set(locked)):
            result["pending"].append(extra)
            reason = f"不在 {target['id']} 的锁定成员中"
            result.setdefault("pending_reasons", {})[extra] = reason
            warnings.append(f"{extra} {reason}，暂列待定")
        target["members"] = locked.copy()
    elif ref not in target["members"]:
        target["members"].append(ref)
    result["pending"] = [r for r in result["pending"] if r not in affected]
    for member in affected:
        result.get("pending_reasons", {}).pop(member, None)
    for group in result["groups"]:
        if group is target:
            continue
        group["members"] = [r for r in group["members"] if r not in affected]
    # 引脚引用与实体独立，保留跨组引用。移除完全空的组。
    result["groups"] = [g for g in result["groups"] if g["members"] or g["pins"]]
    target["evidence"] += f"（工程师指定 {ref} 归本组）"
    return validate(source, result), warnings


def save(path, state):
    """同目录原子替换，禁止覆盖其他类型的分析文件。"""
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as f:
        temp = Path(f.name)
        json.dump(state, f, ensure_ascii=False, indent=2)
        f.write("\n")
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def run(source, draft, path, move=None, lock=False, undo=False):
    require(isinstance(source, dict) and named(source.get("project")), "缺少 project")
    require(not lock or move, "--lock 需与 --move 一起使用")
    require(not path.is_symlink(), "覆盖文件不能为符号链接")
    state = None
    if path.exists():
        state = read(path)
        require(isinstance(state, dict) and state.get("project") == source.get("project")
                and isinstance(state.get("active"), bool) and "signatures" in state,
                "覆盖文件无效或属于其他 project")
    if move:
        require(not state or not state["active"], "已有纠正，请先撤销")
        state = correction(source, draft, *move, lock)
    elif undo:
        require(state and state["active"], "没有可撤销的纠正")
        state["active"] = False
    if state:
        result, warnings = apply(source, draft, state)
    else:
        result, warnings = validate(source, draft), []
    if move or undo:
        save(path, state)
    return {"analysis": result, "override": state, "warnings": warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "draft", "state"):
        parser.add_argument(name, type=Path)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--move", nargs=2, metavar=("REF", "GROUP"))
    actions.add_argument("--undo", action="store_true")
    parser.add_argument("--lock", action="store_true")
    args = parser.parse_args()
    try:
        require(args.state.resolve() not in (args.source.resolve(), args.draft.resolve()),
                "覆盖文件必须与输入分开")
        result = run(read(args.source), read(args.draft), args.state,
                     args.move, args.lock, args.undo)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
