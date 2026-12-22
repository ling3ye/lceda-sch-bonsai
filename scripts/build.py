"""Create a new isolated test project, draw a reviewed template plan, audit it.
Never resumes an incomplete journal. Does not open existing user projects.
"""

import argparse
import json
import re
import time
from pathlib import Path
import eda
import acceptance
import widths
from draw import plan, audit, svg
from groups import require, read
from measure import collect, dump, FIELDS
from emit import isolated


def build(spec, mappings, name, folder):
    planned = plan(spec, mappings)
    acceptance.ready(planned)
    return _build(planned, name, folder, audit)


def _build(planned, name, folder, verify):
    if not planned.get("migrationFixture"):
        if planned.get("schema") == 4:
            for method in ("getSvgFile", "getPngFile"):
                require(eda.has_api("SCH_ManufactureData", method), "缺导出 API " + method)
        for kind in ("Text", "Rectangle", "Wire"):
            require(eda.has_api("SCH_Primitive" + kind, "create"), "缺图例或导线 API")
        for method in ("getAll", "modify"):
            require(eda.has_api("SCH_PrimitiveAttribute", method), "缺网名显示 API")
    eda.check_ready()
    require(re.fullmatch(r"SchBeauty-Stage4-[A-Za-z0-9-]+", name), "测试名称不符")
    require(not folder.exists(), "记录已存在，禁止重试现场")
    folder.mkdir(parents=True)
    dump(planned, folder / "plan.json")
    (folder / "preview.svg").write_text(svg(planned))
    if planned.get("widthPlan"):
        (folder / "net-class.md").write_text(widths.report(planned["widthPlan"]))
    sid = None
    path = None
    try:
        s = eda.query(["open", "--headless", "true"])
        sid = s["sessionId"]
        require(s.get("headless") is True and not s.get("path"), "不是无工程后台会话")
        roots = eda.provision(sid, dict(op="roots"))
        require(
            roots and all(not (Path(root) / name).exists() for root in roots),
            "测试目标已存在，禁止复用",
        )
        r = eda.provision(sid, dict(op="create", name=name))
        dump(r, folder / "created.json")
        eda.query(["session", "close", "--session", sid, "--destroy"])
        sid = None
        candidates = [Path(root) / name / (name + ".eprj3") for root in r["roots"]]
        paths = [p for p in candidates if p.is_file()]
        require(len(paths) == 1, "无法定位实际落盘路径")
        path = paths[0].resolve()
        s = eda.query(["open", "--path", str(path), "--headless", "true"])
        sid = s["sessionId"]
        require(s.get("headless") is True and s.get("path") == str(path), "重开工程并非目标后台会话")
        deadline = time.monotonic() + 30
        while True:
            probe = eda.provision(sid, dict(op="probe"))
            if probe.get("project") == r["project"] and len(probe.get("pages") or []) == 1:
                break
            require(time.monotonic() < deadline, "工程初始化超时，仅等待未写图")
            time.sleep(0.5)
        target = eda.provision(sid, dict(op="setup", project=r["project"]))
        registration = dict(
            created_for_test=True,
            path=str(path),
            target=target,
            original_project="new-from-explicit-design",
        )
        dump(registration, folder / "registration.json")
        raw = collect(sid, target)
        dump(raw, folder / "before.json")
        isolated(sid, raw, registration)
        receipt = eda.draw(
            sid, dict(target=target, fields=FIELDS, baseline=raw["objects"], action=dict(plan=planned))
        )
        dump(receipt, folder / "receipt.json")
        after = collect(sid, target)
        if planned.get("schema") == 4:
            after["rendered"] = eda.rendered(sid, after)
        dump(after, folder / "after.json")
        result = verify(after, planned)
        if planned.get("schema") == 4:
            import base64
            from migrate import opened, operation

            closed = eda.query(["session", "close", "--session", sid, "--destroy"])
            require(closed["status"] == "closed", "测试工程未关闭")
            sid = None
            dump(closed, folder / "closed.json")
            with opened(registration, 1) as fresh:
                operation(fresh, target, [target["page"]], "focus")
                reopened = collect(fresh, target)
                reopened["rendered"] = eda.rendered(fresh, reopened)
                dump(reopened, folder / "reopened.json")
                image = operation(fresh, target, [target["page"]], "image")
                (folder / "final.png").write_bytes(base64.b64decode(image, validate=True))
                result = verify(reopened, planned)
                result["reopened"] = True
        dump(result, folder / "result.json")
        return dict(path=str(path), target=target, result=result)
    except Exception as e:
        dump(dict(complete=False, path=str(path), error=str(e)), folder / "incomplete.json")
        raise
    finally:
        if sid:
            dump(eda.query(["session", "close", "--session", sid, "--destroy"]), folder / "closed.json")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("spec", type=Path)
    p.add_argument("mapping", type=Path)
    p.add_argument("--name", required=True)
    p.add_argument("--journal", type=Path, required=True)
    a = p.parse_args()
    print(json.dumps(build(read(a.spec), read(a.mapping), a.name, a.journal), ensure_ascii=False))


if __name__ == "__main__":
    main()
