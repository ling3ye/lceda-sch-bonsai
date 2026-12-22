"""按独立的端点归属表核对设计连接或 JLCEDA v2 网表。只读，不改名。"""
import argparse
import re
from pathlib import Path

from groups import named, read, require


def endpoints(data):
    pins = {}
    def add(pin, net):
        require(named(pin) and named(net) and pin not in pins, f"空名或重复端点 {pin}")
        pins[pin] = net

    if "design" in data:
        data = data["design"]
    if "netlist" in data:
        data = data["netlist"]
    if "components" in data:
        for part in data["components"].values():
            ref = part["props"]["Designator"]
            for number, pin in part["pinInfoMap"].items():
                if pin.get("net"):
                    add(f"{ref}.{number}", pin["net"])
    else:
        for net, members in data["nets"].items():
            if isinstance(members, dict):
                members = members.get("pins")
            require(isinstance(members, list) and members, f"空网络或端点格式错误 {net}")
            for pin in members:
                add(pin, net)
    require(pins, "没有可核对的连接")
    return pins


BARE_INTERFACE = re.compile(
    r"(?:(?:I2C|SPI|UART|USART|I2S|CAN|RS485)\d*_)?"
    r"(?:SDA|SCL|SCK|SCLK|MOSI|MISO|CS|NSS|TXD?|RXD?|CTS|RTS|BCLK|WS|SDI|SDO|CANH|CANL)",
    re.I,
)


def interface_issues(expected):
    """独立检查归属声明，避免计划与预期同时误用通用名。"""
    declared, issues = set(), []
    for group in expected.get("interfaces", []):
        signals = group["signals"]
        require(isinstance(signals, list) and signals and all(named(s) for s in signals),
                "接口信号列表无效")
        if group["scope"] == "private":
            prefix = group.get("prefix", "")
            require(named(prefix) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", prefix)
                    and not re.fullmatch(r"(I2C|SPI|UART|USART|I2S|CAN|RS485)\d*", prefix, re.I),
                    "私有接口需要模块或实例前缀")
            names = [prefix + "_" + s for s in signals]
        else:
            require(group["scope"] == "shared" and named(group.get("reason")),
                    "共享总线缺少明确设计依据")
            names = signals
        for name in names:
            require(name not in declared, f"重复声明接口 {name}")
            declared.add(name)
            if name not in expected["nets"]:
                issues.append(f"归属表缺少接口 {name}")
    for name in expected["nets"]:
        if BARE_INTERFACE.fullmatch(name) and name not in declared:
            issues.append(f"{name} 缺模块前缀或明确共享声明")
    return issues


def check(expected, data, *, complete=False):
    wanted, actual = endpoints(expected), endpoints(data)
    issues = interface_issues(expected)
    for pin, name in wanted.items():
        if actual.get(pin) != name:
            issues.append(f"{pin} 应为 {name}，实际为 {actual.get(pin, '未连接或缺失')}")
    for pin, name in actual.items():
        if (complete or name in expected["nets"]) and pin not in wanted:
            issues.append(f"{name} 多出端点 {pin}")
    return issues


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected", type=Path, help="按来源独立编制的完整网络端点表")
    parser.add_argument("actual", type=Path, help="设计 nets 或 JLCEDA v2 JSON")
    parser.add_argument("--complete", action="store_true", help="新绘中额外的网络和端点也报错")
    args = parser.parse_args()
    expected = read(args.expected)
    issues = check(expected, read(args.actual), complete=args.complete)
    print(f"核对归属表内 {len(expected['nets'])} 条网络，差异 {len(issues)} 项")
    for issue in issues:
        print(issue)
    raise SystemExit(int(bool(issues)))
