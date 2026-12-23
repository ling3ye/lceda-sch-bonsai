"""Tie the automatic review to one reservation, one preview and one project."""
from pathlib import Path

import guard
import review
from groups import read, require
from measure import dump


def receipt(active, record, target):
    return review.digest(dict(project=str(target), runtime=active["runtime"],
                              challenge=active["challenge"], review=record,
                              path=active["reviewPath"], baseline=guard.digest(active["baseline"])))


def prepare(folder, spec, library, plan, target):
    active = guard.require_phase("preview")
    record, report = review.evaluate(spec, library, plan, active["baseline"])
    path = folder / "review.json"
    dump(report, folder / "electrical.json")
    dump(record, path)
    if record["status"] == "passed":
        active["reviewPath"] = str(path.resolve())
        active["receipt"] = receipt(active, record, target)
    return record, report


def authorize(spec, library, plan, path, target, *, sources):
    active = guard.require_phase("build")
    guard.require_inputs(spec, library, "build")
    record, report = review.evaluate(spec, library, plan, active["baseline"])
    review.check(spec, library, plan, record)
    require(active.get("reviewPath") and (path is None or str(path.resolve()) == active["reviewPath"]),
            "须使用本次已登记的程序评审目录")
    require(receipt(active, record, target) == active["receipt"], "工程目标或评审与登记记录不符")
    review.verify_files(Path(active["reviewPath"]), record, report)
    active["sources"] = sources
    active["verified"] = dict(report=report, record=record, target=str(target))
    return record


def verify_reservation(active, target=None):
    """Recheck the reservation immediately before creation and dispatch."""
    result = active.get("verified")
    if not result:
        raise guard.Blocked("review", "缺程序复核，禁止创建工程或写入")
    record, report = result["record"], result["report"]
    if (target is not None and str(target) != result["target"]
            or guard.check_runtime() != active["runtime"]
            or receipt(active, record, result["target"]) != active["receipt"]
            or record["electrical"] != review.digest(report)
            or record["status"] != "passed" or report["issues"]):
        raise guard.Blocked("review", "程序复核与工程路径、任务或报告不符")
    spec, mapping = active["sources"]
    baseline = active["root"] / ".bonsai/requirements.json"
    if (guard.workspace(spec) != active["root"]
            or guard.digest([read(spec), read(mapping)]) != active["inputs"]
            or guard.digest(read(baseline)) != report["baseline"]):
        raise guard.Blocked("review", "写入前发现设计、库或需求已变化")
    review.verify_files(Path(active["reviewPath"]), record, report)
    return result
