"""离线比较逐脚分区。局部快照可以报告已知差异，但不能通过验收。"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

from groups import named, read, require

REQUIRED = ("pages", "parts", "pins", "units", "hidden", "nc", "ports", "nets")


def endpoint(ref, unit, number):
    return f"{ref}[{unit}].{number}"


def inspect(data, missing):
    pages, parts, nets = data["pages"], data["parts"], data["nets"]
    require(named(data.get("project")), "工程身份未知")
    require(isinstance(pages, list) and pages and all(map(named, pages))
            and len(set(pages)) == len(pages), "页范围为空或重复")
    require(isinstance(parts, list) and parts and isinstance(nets, dict), "空快照或网表格式错误")
    if data.get("missing"):
        missing.append(f"输入声明缺项 {data['missing']}")
    for flag in REQUIRED:
        if data.get("coverage", {}).get(flag) is not True:
            missing.append(f"{flag} 覆盖未确认")
    if set(data.get("schematic_pages", pages)) != set(pages):
        missing.append("原理图页覆盖不全")
    devices, states, groups = {}, {}, defaultdict(list)
    for part in parts:
        ref, unit = part["ref"], part.get("unit")
        require(named(ref) and named(unit), f"{ref} 位号或单元未知")
        identity = (ref, unit)
        require(identity not in devices, f"{ref}[{unit}] 身份重复")
        devices[identity] = part
        if part.get("page") not in pages:
            missing.append(f"{ref} 页面 {part.get('page')} 未覆盖")
        for field in ("device", "value", "footprint"):
            value = part.get(field)
            if value is None or (not value and value != 0) or (isinstance(value, str) and not named(value)):
                missing.append(f"{ref}[{unit}] 缺 {field}")
        require(isinstance(part["pins"], dict) and part["pins"], f"{ref} 无引脚")
        for num, pin in part["pins"].items():
            require(named(num), f"{ref} 脚号未知")
            key = endpoint(ref, unit, num)
            require(key not in states, f"重复端点 {key}")
            if pin.get("state") == "connected" and not named(pin.get("name")):
                missing.append(f"{key} 缺引脚名")
            state, net = pin.get("state"), pin.get("net")
            states[key] = state
            if state == "connected" and net in nets and named(net) and pin.get("nc") is not True:
                groups[net].append(key)
            elif state not in ("open", "nc") or net is not None or (
                    "nc" in pin and pin["nc"] is not (state == "nc")):
                missing.append(f"{key} 连接未知或矛盾")
    require(isinstance(data.get("ports"), list), "端口覆盖未知")
    for port in data["ports"]:
        require(named(port.get("name")) and port.get("page") in pages and port.get("net") in nets,
                "端口身份或网络未知")
        key = f"port:{port['page']}:{port['name']}"
        require(key not in states, f"端口重名 {key}")
        states[key] = "connected"
        groups[port["net"]].append(key)
    links = {}
    names = set()
    for net, item in nets.items():
        members = tuple(sorted(groups[net]))
        scope, kind = item.get("scope"), item.get("kind")
        name = item.get("name") if kind == "named" else None
        if not members or not named(scope) or kind not in ("named", "auto"):
            missing.append(f"网络 {net} 端点、作用域或命名类型未知")
        if kind == "named":
            if not named(name) or (scope, name) in names:
                missing.append(f"网络 {net} 名称缺失或同域重名")
            names.add((scope, name))
        # 每网只保存一份成员元组，内部网 ID 不参与判断。
        for key in members:
            links[key] = (scope, kind, name, members)
    return devices, states, links


def compare(left, right):
    missing, changes, views = [], [], []
    for label, data in (("前", left), ("后", right)):
        issues = []
        try:
            views.append(inspect(data, issues))
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            issues.append(f"数据不完整 {exc}")
        missing.extend(label + " " + issue for issue in issues)
    if len(views) == 2:
        if left["project"] != right["project"]:
            missing.append("工程身份不同，未提供映射")
        if set(left["pages"]) != set(right["pages"]):
            missing.append(f"页范围变化 {left['pages']} → {right['pages']}")
        (a, sa, la), (b, sb, lb) = views
        for key in sorted(a.keys() ^ b.keys()):
            changes.append(f"器件/单元 {key} " + ("删除" if key in a else "新增"))
        for key in sorted(a.keys() & b.keys()):
            for num in sorted(a[key]["pins"].keys() & b[key]["pins"].keys()):
                x, y = (part["pins"][num].get("name") for part in (a[key], b[key]))
                if x != y:
                    changes.append(f"{endpoint(*key, num)} 引脚名 {x} → {y}")
            for field in ("device", "value", "footprint"):
                x, y = a[key].get(field), b[key].get(field)
                if x != y:
                    changes.append(f"{key} {field} {x} → {y}")
        for pin in sorted(sa.keys() ^ sb.keys()):
            changes.append(f"端点 {pin} " + ("删除" if pin in sa else "新增"))
        reported = set()
        for pin in sorted(sa.keys() & sb.keys()):
            if sa[pin] != sb[pin]:
                changes.append(f"{pin} {sa[pin]} → {sb[pin]}")
            pair = la.get(pin), lb.get(pin)
            if pair[0] != pair[1] and pair not in reported:
                changes.append(f"{pin} 网络(域,类型,原名,端点) {pair[0]} → {pair[1]}")
                reported.add(pair)
    status = "未验证" if missing else "有差异" if changes else "一致"
    return dict(status=status, accept=status == "一致", changes=changes, missing=missing,
                scope=[d.get("pages") if isinstance(d, dict) else None for d in (left, right)],
                note="仅核对给定范围的连接与器件属性，不能证明设计正确")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    args = parser.parse_args()
    try:
        result = compare(read(args.before), read(args.after))
    except (ValueError, OSError) as exc:
        parser.error(f"未验证 {exc}")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    raise SystemExit({"一致": 0, "有差异": 1, "未验证": 2}[result["status"]])


if __name__ == "__main__":
    main()
