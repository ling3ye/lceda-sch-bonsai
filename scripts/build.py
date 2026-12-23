"""Create a new isolated test project, draw a reviewed template plan, audit it.
Never resumes an incomplete journal. Does not open existing user projects.
"""

import base64
import re
import sys
import time
from pathlib import Path
import eda
import project
from edit_session import inventory, open_hidden, close_hidden
import acceptance
import widths
from draw import plan, audit, svg
from groups import require
from measure import collect, dump, FIELDS
from emit import isolated


def build(spec, mappings, name, folder, *, review=None, project_dir=Path(".")):
    planned = plan(spec, mappings)
    acceptance.ready(planned)
    return _build(planned, name, folder, audit, project_dir=project_dir, source=(spec, mappings, review))


def _build(planned, name, folder, verify, *, project_dir, source=None):
    planned = acceptance.regenerate(planned, source)
    if not planned.get("migrationFixture"):
        verified = eda.authorize_build(*source)
        if planned.get("schema") == 5:
            for method in ("createSchematicPage", "modifySchematicPageName"):
                require(eda.has_api("DMT_Schematic", method), "缺分页 API " + method)
            require(eda.has_api("SCH_PrimitiveComponent", "createNetPort"), "缺跨页端口 API")
        if any(item.get("dnp") for page in planned.get("pages", [planned]) for item in page["parts"]):
            require(eda.has_api("ISCH_PrimitiveComponent", "setState_AddIntoBom"), "缺空贴件 BOM 设置 API")
        exports = ["getPngFile"]
        if planned.get("schema") in (4, 5):
            exports.append("getSvgFile")
        for method in exports:
            require(eda.has_api("SCH_ManufactureData", method), "缺导出 API " + method)
        for kind in ("Text", "Rectangle", "Wire"):
            require(eda.has_api("SCH_Primitive" + kind, "create"), "缺图例或导线 API")
        for method in ("getAll", "modify"):
            require(eda.has_api("SCH_PrimitiveAttribute", method), "缺网名显示 API")
    eda.check_ready()
    if planned.get("migrationFixture"):
        require(re.fullmatch(r"SchBeauty-Stage4-[A-Za-z0-9-]+", name), "测试名称不符")
    path = project.destination(project_dir, name, folder)
    require(not folder.exists(), "记录已存在，禁止重试现场")
    folder.mkdir(parents=True)
    dump(planned, folder / "plan.json")
    if source:
        dump(source[2], folder / "review.json")
        dump(verified["report"], folder / "electrical.json")
    (folder / "preview.svg").write_text(svg(planned))
    if planned.get("schema") == 5:
        from sheets import artifacts
        artifacts(planned, folder)
    elif planned.get("widthPlan"):
        (folder / "net-class.md").write_text(widths.report(planned["widthPlan"]))
    binding = None
    try:
        row, known = inventory(path)
        require(row is None, "目标工程已有会话")
        project.initialize(path)
        binding = open_hidden(path, known)
        sid = binding.session
        deadline = time.monotonic() + 30
        while True:
            probe = eda.provision(sid, dict(op="probe"))
            if probe.get("project") and probe.get("pages"):
                break
            require(time.monotonic() < deadline, "工程初始化超时，仅等待未写图")
            time.sleep(0.5)
        require(len(probe["pages"]) == 1, "需要唯一默认图页")
        target = eda.provision(sid, dict(op="setup", project=probe["project"], fresh=True))
        require(target["project"] == probe["project"] and target["page"] == probe["pages"][0]["uuid"],
                "初始化图页身份变化")
        project.verify_index(path, target)
        dump(dict(path=str(path), project=target["project"]), folder / "created.json")
        registration = dict(
            created_for_test=True,
            path=str(path),
            target=target,
            original_project="new-from-explicit-design",
        )
        if planned.get("schema") == 5:
            from sheet_build import create, finish
            verified.update(session=sid, initial=target)
            create(sid, registration, planned, folder, source)
            closed = close_hidden(binding)
            binding = None
            dump(closed, folder / "closed.json")
            require(closed["status"] == "closed", "工程未关闭")
            return finish(registration, planned, folder)
        dump(registration, folder / "registration.json")
        raw = collect(sid, target)
        dump(raw, folder / "before.json")
        isolated(sid, raw, registration)
        receipt = eda.draw(
            sid, dict(target=target, fields=FIELDS, baseline=raw["objects"], action=dict(plan=planned)),
            source=source,
        )
        dump(receipt, folder / "receipt.json")
        after = collect(sid, target)
        if planned.get("schema") == 4:
            after["rendered"] = eda.rendered(sid, after)
        dump(after, folder / "after.json")
        result = verify(after, planned)
        if not planned.get("migrationFixture"):
            from reopen import opened, operation

            closed = close_hidden(binding)
            binding = None
            require(closed["status"] == "closed", "测试工程未关闭")
            project.verify_index(path, target)
            dump(closed, folder / "closed.json")
            with opened(registration, 1) as fresh:
                operation(fresh, target, [target["page"]], "focus")
                reopened = collect(fresh, target)
                if planned.get("schema") == 4:
                    reopened["rendered"] = eda.rendered(fresh, reopened)
                dump(reopened, folder / "reopened.json")
                image = operation(fresh, target, [target["page"]], "image")
                data = base64.b64decode(image, validate=True)
                require(data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xae\x42\x60\x82"),
                        "实际 PNG 导出失败或不完整")
                (folder / "final.png").write_bytes(data)
                result = verify(reopened, planned)
                result.update(reopened=True, programReview="passed", visualReview="待检查实际导出图 final.png")
        dump(result, folder / "result.json")
        return dict(path=str(path), target=target, result=result)
    except Exception as e:
        dump(dict(complete=False, path=str(path), error=str(e)), folder / "incomplete.json")
        raise
    finally:
        if binding:
            dump(close_hidden(binding), folder / "closed.json")


if __name__ == "__main__":
    from schematic import main

    main(["build", *sys.argv[1:]])
