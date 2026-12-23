"""Deterministic review. Files are output evidence, never permission to build."""
import hashlib
import json

import acceptance
import electrical
from check_net_names import endpoints
from groups import read, require
from preview import svg


def digest(data):
    return hashlib.sha256(json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()).hexdigest()


def identity(spec, library, plan):
    return dict(schema="program-review-v1", inputs=digest([spec, library]),
                plan=digest(plan), preview=digest(svg(plan)),
                parts=len(plan["design"]["parts"]), nets=len(plan["design"]["nets"]),
                template="sheets" if plan["schema"] == 5 else "topology" if plan["schema"] == 4 else "indicator")


def evaluate(spec, library, plan, baseline):
    """Reconstruct the decision from the original inputs and computed geometry."""
    complete = all(p.get("widthPlan") for p in plan.get("pages", [plan]))
    unknown = [n for n,v in plan.get("links", {}).items() if v["role"] == "signal" and not v["source"]]
    if complete and not unknown:
        acceptance.ready(plan)
    pins = endpoints(spec)
    require(pins == endpoints(plan["design"]), "评审发现计划与原始逐脚连接不符")
    report = electrical.assess(spec, library, baseline, plan)
    blockers = [{"code": issue["code"], "subject": issue["subject"]} for issue in report["issues"]]
    blockers.extend(dict(code="port-source", subject=n) for n in unknown)
    if not complete:
        blockers.append(dict(code="width-plan", subject="分段线宽与图例"))
    record = dict(identity(spec, library, plan), electrical=digest(report),
                  checks=dict(pins=len(pins), electrical=len(report["checks"]),
                              layout=complete, widths=complete),
                  status="blocked" if blockers else "passed", blockers=blockers)
    return record, report


def check(spec, library, plan, record):
    require(isinstance(record, dict), "缺程序评审记录，请先预览")
    expected = identity(spec, library, plan)
    require(record.keys() == expected.keys() | {"electrical", "checks", "status", "blockers"}
            and all(record[k] == value for k, value in expected.items())
            and record["status"] == "passed" and record["blockers"] == [],
            "程序评审未通过或已改变，禁止手填评审结论")


def verify_files(path, record, report):
    """Compare with freshly computed results, including the actual SVG and plan."""
    files = [path, path.with_name("electrical.json"), path.with_name("plan.json"),
             path.with_name("preview.svg")]
    require(all(f.is_file() and not f.is_symlink() for f in files), "程序评审文件不完整或路径被替换")
    require(digest(read(path)) == digest(record), "程序评审报告已改变，禁止手填评审结论")
    require(digest(read(files[1])) == digest(report), "电气报告已改变")
    plan = read(files[2])
    require(digest(plan) == record["plan"]
            and digest(files[3].read_text(encoding="utf-8")) == record["preview"],
            "程序评审目录中的计划或预览已改变")
    if plan.get("schema") == 5:
        index = path.with_name("sheets.json")
        require(not index.is_symlink() and read(index) == [page["sheet"] for page in plan["pages"]],
                "分页索引已改变")
        for i, page in enumerate(plan["pages"], 1):
            folder = path.with_name(f"P{i:02}")
            preview = folder / "preview.svg"
            require(not folder.is_symlink() and not preview.is_symlink()
                    and preview.read_text(encoding="utf-8") == svg(page), "分页预览已改变")
