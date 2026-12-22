"""原理图统一入口。仅 build 新建独立测试工程，其他子命令均为离线操作。"""

import argparse
import json
import subprocess
from pathlib import Path

import acceptance
import build
import draw
import groups
import lint
import widths
from groups import read
from measure import dump


def run(args):
    if args.command == "analyze":
        return groups.validate(read(args.source), read(args.draft))
    if args.command == "layout":
        result = lint.preflight(
            read(args.raw), read(args.plan), read(args.design) if args.design else None
        )
        args.out.mkdir(parents=True, exist_ok=False)
        dump(result, args.out / "moves.json")
        (args.out / "preview.svg").write_text(lint.svg(result), encoding="utf-8")
        return result
    spec, library = read(args.spec), read(args.mapping)
    if args.command == "recognize":
        from topology import recognize

        return recognize(spec, library)
    if args.command == "build":
        return build.build(spec, library, args.name, args.journal)
    plan = draw.plan(spec, library, read(args.occupied) if args.occupied else None)
    if args.command == "verify":
        return draw.audit(read(args.after), plan)
    if plan["widthPlan"]:
        acceptance.ready(plan)
    args.out.mkdir(parents=True, exist_ok=False)
    dump(plan, args.out / "plan.json")
    (args.out / "preview.svg").write_text(draw.svg(plan), encoding="utf-8")
    if plan["widthPlan"]:
        (args.out / "net-class.md").write_text(widths.report(plan["widthPlan"]), encoding="utf-8")
    return dict(
        status="计划预检通过，未写入" if plan["widthPlan"] else "仅预览，线宽未齐，禁止新绘",
        preview=str(args.out / "preview.svg"),
        pending=plan["pending"],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    analyze = sub.add_parser("analyze", help="检查功能分组的成员与端点")
    analyze.add_argument("source", type=Path)
    analyze.add_argument("draft", type=Path)
    layout = sub.add_parser("layout", help="预览已有图的外框，带 --design 时模拟逐组移动")
    layout.add_argument("raw", type=Path)
    layout.add_argument("plan", type=Path)
    layout.add_argument("--design", type=Path)
    layout.add_argument("--out", required=True, type=Path)
    recognition = sub.add_parser("recognize", help="从逐脚连接与库引脚识别可组合拓扑")
    recognition.add_argument("spec", type=Path)
    recognition.add_argument("mapping", type=Path)
    for name, help_text in [
        ("preview", "新绘预览"),
        ("build", "新建独立模板电路并回读"),
        ("verify", "离线复核新绘回读包"),
    ]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("spec", type=Path)
        p.add_argument("mapping", type=Path)
        if name == "build":
            p.add_argument("--name", required=True)
            p.add_argument("--journal", type=Path, required=True)
        else:
            p.add_argument("--occupied", type=Path)
            p.add_argument("--out" if name == "preview" else "--after", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = run(args)
    except (ValueError, KeyError, TypeError, OSError, subprocess.TimeoutExpired) as e:
        parser.error(f"未通过，停止操作 {e}")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.command == "layout" and result["issues"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
