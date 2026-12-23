"""原理图统一入口。build 和 auto 新建独立测试工程，library 按明确料号只读查库，其余操作离线执行。"""

import argparse
import json
import sys
from pathlib import Path

import guard
import electrical
import independent

if __name__ == "__main__":
    try:
        guard.check_runtime()
    except (ValueError, OSError) as exc:
        print(json.dumps(dict(status="blocked", code="integrity", retryable=False,
                              message=str(exc)), ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2) from None

import build
import draw
import groups
import lint
import widths
from groups import read
from measure import dump


def capabilities(spec, library):
    """Reject unsupported features together, before any layout or project operation."""
    issues = []
    if spec.get("schema") == "topology-v1":
        if "layout" in spec:
            issues.append("旧版固定布局仅用于 verify 回读，不能作为新绘输入")
        for field in ("auxiliaries", "supplyLinks", "senseLinks", "channelInputLinks"):
            if spec.get(field):
                issues.append("未支持的支路定义 " + field)
        if any(spec.get("page", {}).get(k) for k in ("extraHeight", "extraWidth")):
            issues.append("未支持扩展图幅")
        for ref, part in spec["parts"].items():
            kind = part["kind"]
            if kind not in ("ic", "connector", "crystal", "resistor", "capacitor", "inductor", "led", "switch", "testpoint"):
                issues.append(f"{ref} 未支持的器件类型 {kind}")
            if kind in ("switch", "testpoint"):
                count = len(library.get(part.get("library"), {}).get("geometry", {}).get("pins", []))
                if count != (2 if kind == "switch" else 1):
                    issues.append(f"{ref} 需两脚开关或单脚测试点的真实库映射，当前 {count} 脚")
            if kind == "led":
                pins = library[part["library"]]["geometry"]["pins"]
                if {pin["pinName"] for pin in pins} != {"A", "C"}:
                    issues.append(f"{ref} LED 极性命名不符合 A/C")
    elif len(spec.get("channels", [])) > 8:
        issues.append("指示模板最多八路")
    if issues:
        raise guard.Blocked("unsupported", "超出当前模板能力，保留全部器件并停止", issues)


def prepare(data, mappings, folder):
    """Expand a compact per-component pin table without assuming an IC or approving it."""
    guard.check_output(folder)
    groups.require("nets" not in data and "schema" not in data, "prepare 只接收逐件 pins 表，已有 topology-v1 直接 recognize")
    spec = dict(data, schema="topology-v1", confirmed=False, parts={}, nets={})
    groups.require("noConnect" not in data, "pins 表请用 null 标识有意不接的引脚")
    nc = []
    library = {}
    for ref, source in data["parts"].items():
        item = dict(source)
        key = item["library"]
        groups.require(key in mappings, f"{ref} 缺库映射 {key}")
        lib = library[key] = mappings[key]
        pins = item.pop("pins")
        expected = {pin["pinNumber"] for pin in lib["geometry"]["pins"]}
        groups.require(isinstance(pins, dict) and pins.keys() == expected,
                       f"{ref} 请按真实脚号填写 {sorted(expected)}")
        for number, net in pins.items():
            if net is None:
                nc.append(ref + "." + number)
                continue
            groups.require(groups.named(net), f"{ref}.{number} 缺网名")
            spec["nets"].setdefault(net, []).append(ref + "." + number)
        d = lib["device"]
        default = d["otherProperty"].get("Value") if item["kind"] in ("resistor", "capacitor") else d["name"]
        item.setdefault("value", default)
        spec["parts"][ref] = item
    if nc:
        spec["noConnect"] = sorted(nc)
    capabilities(spec, library)
    groups.index_source(dict(project=spec["project"], parts={r: v["kind"] for r, v in spec["parts"].items()},
                             nets=spec["nets"]))
    folder.mkdir(parents=True, exist_ok=False)
    dump(spec, folder / "design.json")
    dump(library, folder / "library.json")
    return dict(spec=str(folder / "design.json"), library=str(folder / "library.json"),
                parts=len(spec["parts"]), nets=len(spec["nets"]), confirmed=False,
                next="按资料核对 .bonsai/requirements.json，已授权新绘可直接 auto，仅预览用 preview。")


def run(args):
    if args.command == "library":
        import eda
        guard.check_output(args.out)
        groups.require(not args.out.exists(), "库输出已存在")
        records = eda.library(args.ids)
        if "choices" in records:
            return dict(status="selection_required", choices=records["choices"],
                        next="未写文件。核对符号和封装，用选定的 key 替换歧义料号，再查完整清单。")
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8") as file:
            json.dump(records, file, ensure_ascii=False, indent=2)
        return {k: dict(name=v["device"]["name"], footprint=v["device"]["footprint"]["name"],
                        value=v["device"]["otherProperty"].get("Value"),
                        pins={p["pinNumber"]: p["pinName"] for p in v["geometry"]["pins"]})
                for k, v in records.items()}
    if args.command == "prepare":
        return prepare(read(args.connections), read(args.mapping), args.out)
    if args.command == "auto":
        # Use the same two reservations as the split workflow. Reload all inputs
        # between stages so that a mid-run change cannot slip into the drawing.
        root = guard.workspace(args.spec)
        folder = getattr(args, "project_dir", None) or root
        out = getattr(args, "out", None) or root / ".bonsai/preview"
        journal = getattr(args, "journal", None) or root / ".bonsai/build"
        common = dict(spec=args.spec, mapping=args.mapping, name=args.name, project_dir=folder)
        import project
        status = guard.status(args.spec, args.mapping)
        action = status.get("nextAction")
        upgrade = getattr(args, "upgrade", None)
        # A prior recognize may already have opened the next run. Keep all
        # old artifacts; never pick a fresh path for a failed build.
        number = status["run"] + int(action == "new-design")
        if number > 1 and (action == "new-design" or status["state"] == "open"):
            run_dir = root / ".bonsai/runs" / str(number)
            if out.exists() and not getattr(args, "out", None):
                out = run_dir / "preview"
            if journal.exists() and not getattr(args, "journal", None):
                journal = run_dir / "build"
        groups.require(folder.resolve() == root, "工程目录须与输入所属项目一致")
        project.destination(folder, args.name, journal)
        groups.require(not journal.exists(), "写入日志已存在，保留现场")
        if action == "build" and upgrade is None:
            review = Path(status["review"])
            preview = dict(buildable=True, review=str(review), electrical=str(review.with_name("electrical.json")))
        else:
            guard.check_output(out)
            groups.require(not out.exists(), "预览目录已存在，保留现场")
            spec, lib = read(args.spec), read(args.mapping)
            if spec.get("schema") == "topology-v1" and upgrade is None:
                # No reservation, filesystem output or write approval at this stage.
                try:
                    capabilities(spec, lib)
                    baseline = root / ".bonsai/requirements.json"
                    checks = guard.sheet_check(spec, lib, read(baseline) if baseline.is_file() else None)
                    if checks["blockers"] and number > 1:
                        raise guard.Blocked("review", "新设计预检未通过", checks["blockers"])
                except ValueError as exc:
                    exc.before_reservation = True
                    raise
            preview = run(argparse.Namespace(command="preview", out=out, occupied=None,
                                             upgrade=upgrade, **common))
        if not preview["buildable"]:
            return dict(preview, created=False, code="review", retryable=False)
        built = run(argparse.Namespace(command="build", journal=journal, review=None, **common))
        return dict(built, created=True, review=preview["review"], electrical=preview["electrical"],
                    journal=str(journal), run=number)
    if args.command == "status":
        return guard.status(args.source, getattr(args, "mapping", None))
    if args.command == "analyze":
        return groups.validate(read(args.source), read(args.draft))
    if args.command == "layout":
        inputs = (read(args.raw), read(args.plan), read(args.design) if args.design else None)
        return guard.execute(args.raw, "layout", inputs, lambda: layout(args, inputs))
    spec, library = read(args.spec), read(args.mapping)
    if args.command == "verify":
        raw = read(args.after)
        result = guard.readback(raw, spec, library, read(args.occupied) if args.occupied else None)
        result["scope"] = "仅核对回读包和指定设计的一致性，不证明电气正确或执行次数合规"
        return result
    baseline_file = guard.workspace(args.spec) / ".bonsai/requirements.json"
    baseline = read(baseline_file) if baseline_file.exists() else None
    if args.command == "sheet-check":
        capabilities(spec, library)
        return guard.sheet_check(spec, library, baseline)
    if args.command == "electrical":
        return electrical.assess(spec, library, baseline)
    upgrade = getattr(args, "upgrade", None)
    if upgrade is not None:
        capabilities(spec, library)
        groups.require(not args.occupied and not args.out.exists(), "升级预览需要空闲的新绘目标")
        check = guard.sheet_check(spec, library, baseline)
        groups.require(check["pageCount"] >= 2 and not check["blockers"],
                       "升级前分页审查未通过 " + str(check["blockers"]))
    return guard.execute(args.spec, args.command, (spec, library), lambda: drawing(args, spec, library),
                         baseline=baseline, upgrade=upgrade)


def layout(args, inputs):
    guard.check_output(args.out)
    result = lint.preflight(*inputs)
    args.out.mkdir(parents=True, exist_ok=False)
    dump(result, args.out / "moves.json")
    (args.out / "preview.svg").write_text(lint.svg(result), encoding="utf-8")
    return result


def project_target(args):
    root = guard.workspace(args.spec)
    folder = (getattr(args, "project_dir", None) or root).resolve()
    name = getattr(args, "name", None) or folder.name
    groups.require(folder == root and Path(name).name == name, "工程目录须与输入所属项目一致")
    return folder / (name + ".eprj3")


def drawing(args, spec, library):
    capabilities(spec, library)
    if args.command == "recognize":
        from topology import recognize

        result = recognize(spec, library)
        if getattr(args, "summary", False):
            return dict(project=result["project"], parts=len(spec["parts"]), nets=len(spec["nets"]),
                        groups={g["id"]: len(g["members"]) for g in result["groups"]},
                        pending=result["pending"], pending_reasons=result["pending_reasons"])
        return result
    if args.command == "build":
        guard.check_output(args.journal)
        target = project_target(args)
        record = independent.authorize(spec, library, draw.plan(spec, library), args.review, target,
                                       sources=(args.spec, args.mapping))
        return build.build(spec, library, args.name, args.journal, review=record, project_dir=args.project_dir)
    guard.check_output(args.out)
    plan = draw.plan(spec, library, read(args.occupied) if args.occupied else None)
    args.out.mkdir(parents=True, exist_ok=False)
    dump(plan, args.out / "plan.json")
    (args.out / "preview.svg").write_text(draw.svg(plan), encoding="utf-8")
    record, report = independent.prepare(args.out, spec, library, plan, project_target(args))
    if plan.get("schema") == 5:
        from sheets import artifacts
        artifacts(plan, args.out)
    elif plan["widthPlan"]:
        (args.out / "net-class.md").write_text(widths.report(plan["widthPlan"]), encoding="utf-8")
    return dict(
        status="程序审查通过" if record["status"] == "passed" else "仅预览，程序审查未通过",
        buildable=record["status"] == "passed", review=str(args.out / "review.json"),
        electrical=str(args.out / "electrical.json"), issueCount=len(record["blockers"]),
        issues=report["issues"][:20], testpointCoverage=report["testpointCoverage"],
        blockers=record["blockers"][:20],
        preview=str(args.out / "preview.svg"),
        pending=plan["pending"],
        **(dict(sheets=[p["sheet"] for p in plan["pages"]]) if "pages" in plan else {}),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    library = sub.add_parser("library", help="仅按明确立创料号读库，返回脚号、脚名和封装")
    library.add_argument("ids", nargs="+")
    library.add_argument("--out", type=Path, required=True)
    prepare_cmd = sub.add_parser("prepare", help="逐件 pins 表转未确认的逐脚网络表，不建工程")
    prepare_cmd.add_argument("connections", type=Path)
    prepare_cmd.add_argument("mapping", type=Path)
    prepare_cmd.add_argument("--out", type=Path, required=True)
    auto = sub.add_parser("auto", help="自动预览、程序复核，通过后新建并重开验收")
    auto.add_argument("spec", type=Path)
    auto.add_argument("mapping", type=Path)
    auto.add_argument("--project-dir", type=Path, help="默认取输入所属项目目录")
    auto.add_argument("--name", help="文件名，不含扩展名")
    auto.add_argument("--out", type=Path, help="默认 .bonsai/preview")
    auto.add_argument("--journal", type=Path, help="默认 .bonsai/build")
    upgrade_help = "仅 v1.8.0 首次分页压线失败，传 status 的 revision 使用剩余一次预览"
    auto.add_argument("--upgrade-preview", dest="upgrade", metavar="REVISION", help=upgrade_help)
    status = sub.add_parser("status", help="读取任务累计次数和停止原因")
    status.add_argument("source", type=Path, help="原 SPEC 或 RAW 路径")
    status.add_argument("mapping", nargs="?", type=Path, help="检查新设计，默认同目录 library.json")
    analyze = sub.add_parser("analyze", help="检查功能分组的成员与端点")
    analyze.add_argument("source", type=Path)
    analyze.add_argument("draft", type=Path)
    layout = sub.add_parser("layout", help="预览已有图的外框，带 --design 时模拟逐组移动")
    layout.add_argument("raw", type=Path)
    layout.add_argument("plan", type=Path)
    layout.add_argument("--design", type=Path)
    layout.add_argument("--out", required=True, type=Path)
    check = sub.add_parser("sheet-check", help="只读检查分页容量、功能归属和跨页网，不登记评审")
    check.add_argument("spec", type=Path)
    check.add_argument("mapping", type=Path)
    audit = sub.add_parser("electrical", help="只查输入与独立电气依据，不排版、不批准")
    audit.add_argument("spec", type=Path)
    audit.add_argument("mapping", type=Path)
    recognition = sub.add_parser("recognize", help="从逐脚连接与库引脚识别可组合拓扑")
    recognition.add_argument("spec", type=Path)
    recognition.add_argument("mapping", type=Path)
    recognition.add_argument("--summary", action="store_true", help="只显示覆盖数量与待定项")
    for name, help_text in [
        ("preview", "新绘预览"),
        ("build", "新建独立原理图并回读"),
        ("verify", "离线复核新绘回读包"),
    ]:
        p = sub.add_parser(name, help=help_text)
        p.add_argument("spec", type=Path)
        p.add_argument("mapping", type=Path)
        if name == "build":
            p.add_argument("--review", type=Path, help="可省略，仅核对已登记的程序报告路径")
            p.add_argument("--project-dir", type=Path, default=Path.cwd(),
                           help="工程所在目录，默认当前工作目录，可已有 docs/，禁止覆盖已有工程")
            p.add_argument("--name", help="工程文件名，不含扩展名，默认取工程目录名")
            p.add_argument("--journal", type=Path, required=True)
        else:
            if name == "preview":
                p.add_argument("--upgrade-preview", dest="upgrade", metavar="REVISION", help=upgrade_help)
                p.add_argument("--name", help="预先绑定建图文件名，不含扩展名")
            p.add_argument("--occupied", type=Path)
            p.add_argument("--out" if name == "preview" else "--after", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = run(args)
    except Exception as exc:
        issues = getattr(exc, "issues", [])
        error = dict(status="blocked", command=args.command, retryable=False,
                     code=getattr(exc, "code", "preflight" if isinstance(exc, ValueError) else "error"),
                     message=str(exc)[:500], issueCount=len(issues), issues=issues[:20],
                     action="停止本任务，报告已完成结果与阻塞项。禁止修改技能、换目录重试或切换工具。")
        if args.command == "sheet-check" or getattr(exc, "before_reservation", False):
            error.update(status="infeasible", retryable=True,
                         action="核对输入与设计依据。未消耗本次预览或建图次数，禁止重复提交相同错误输入。")
        print(json.dumps(error, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(2) from None
    if args.command == "auto" and result.get("created") is False:
        print(json.dumps(result, ensure_ascii=False, indent=2), file=sys.stderr)
        raise SystemExit(2)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
