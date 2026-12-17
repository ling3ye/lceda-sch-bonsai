"""离线分组校验。语义由宿主判断，网络边界由连接表推导。"""

import argparse
import json
from copy import deepcopy
from pathlib import Path


def require(condition, message):
    if not condition:
        raise ValueError(message)


def named(value):
    return isinstance(value, str) and bool(value.strip())


def strings(value, path):
    require(isinstance(value, list) and all(map(named, value)), f"{path} 应为字符串列表")
    return value


def index_source(source):
    require(isinstance(source, dict) and named(source.get("project")), "缺少 project")
    parts, nets = source.get("parts"), source.get("nets")
    require(isinstance(parts, dict) and parts and all(
        named(k) and "." not in k and named(v) for k, v in parts.items()
    ), "parts 需要位号和器件描述")
    require(isinstance(nets, dict) and nets, "缺少 nets")
    pins = {}
    for net, ends in nets.items():
        require(named(net) and strings(ends, str(net)), f"空网络 {net}")
        for pin in ends:
            ref, _, number = pin.partition(".")
            require(ref in parts and named(number) and "." not in number,
                    f"{net} 未知端点 {pin}")
            require(pin not in pins, f"{pin} 重复出现在 {pins.get(pin)} 和 {net}")
            pins[pin] = net
    return pins


def validate(source, draft):
    """返回含 cross_nets 的副本。无效草案一次列出所有成员和引脚错误。"""
    pins = index_source(source)
    result = deepcopy(draft)
    require(isinstance(result, dict) and result.get("project") == source["project"],
            "草案 project 与输入不符")
    groups = result.get("groups")
    require(isinstance(groups, list), "缺少 groups")
    pending = strings(result.get("pending"), "pending")
    reasons = result.get("pending_reasons", {})
    require(isinstance(reasons, dict), "pending_reasons 应为位号到待定原因的对象")
    owners, ids, errors = {}, set(), []
    for ref, reason in reasons.items():
        if ref not in pending or not named(reason):
            errors.append(f"pending_reasons 无效待定项 {ref}")

    def place(ref, owner):
        if ref not in source["parts"]:
            errors.append(f"{owner} 未知器件 {ref}")
        if ref in owners:
            errors.append(f"{ref} 重复放置于 {owners[ref]} 和 {owner}")
        owners[ref] = owner

    for ref in pending:
        place(ref, "pending")
    for i, group in enumerate(groups):
        require(isinstance(group, dict), f"groups[{i}] 格式错误")
        gid = group.get("id")
        require(named(gid) and gid != "pending" and gid not in ids,
                f"groups[{i}] 无效或重复 ID {gid}")
        ids.add(gid)
        for field in ("function", "evidence"):
            require(named(group.get(field)), f"{gid} 缺少 {field}")
        strings(group.get("doubts"), f"{gid}.doubts")
        for ref in strings(group.get("members"), f"{gid}.members"):
            place(ref, gid)
        keys = strings(group.get("pins"), f"{gid}.pins")
        require(group["members"] or keys, f"{gid} 空组")
        for pin in keys:
            if pin not in pins:
                errors.append(f"{gid} 无效引脚 {pin}")
    for ref in sorted(source["parts"].keys() - owners.keys()):
        errors.append(f"遗漏 {ref}，请分组或列入 pending")
    require(not errors, "\n".join(errors))

    # 实体和功能引用均参与边界计算，待定视为组外。
    touches = {net: set() for net in source["nets"]}
    for pin, net in pins.items():
        touches[net].add(owners[pin.split(".")[0]])
    for group in groups:
        for pin in group["pins"]:
            touches[pins[pin]].add(group["id"])
    for group in groups:
        group["cross_nets"] = sorted(net for net, seen in touches.items()
                                     if group["id"] in seen and len(seen) > 1)
    return result


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("draft", type=Path)
    args = parser.parse_args()
    try:
        result = validate(read(args.source), read(args.draft))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
