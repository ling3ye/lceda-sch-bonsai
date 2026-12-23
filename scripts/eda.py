"""嘉立创 EDA 命令行适配层。

本项目唯一调用 EDA 的地方。其他脚本只调用这里的函数，不直接拼命令行。

用法：
    python3 scripts/eda.py --check    # 技能启动检查
    python3 scripts/eda.py            # 冒烟测试：打印几个关键接口是否存在
"""

from __future__ import annotations

import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

DOWNLOAD = "https://lceda.cn/page/download"
BASELINE = (4, 1, 128)  # 本技能已验证的最低本地版本
MAC_APP = "/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro"
CLI = os.environ.get("LCEDA_CLI") or (
    MAC_APP if Path(MAC_APP).is_file() else shutil.which("lceda-pro") or MAC_APP
)


def version_text(version):
    return ".".join(map(str, version))


def _execute(args, timeout):
    """执行一条 CLI 命令，保留原始标准输出供解析。

    必须清掉 ELECTRON_RUN_AS_NODE，否则客户端会被当成 node 解释器。
    """
    if args and args[0] == "invoke" and list(args) != ["invoke", "--help"]:
        raise ValueError("禁止通用 invoke，请通过 schematic.py build 或 emit.py 执行排版")
    return _launch(args, timeout)


def _launch(args, timeout):
    env = {k: v for k, v in os.environ.items() if k != "ELECTRON_RUN_AS_NODE"}
    proc = subprocess.run(
        [CLI, *args], capture_output=True, text=True, env=env, timeout=timeout
    )
    if proc.returncode:
        raise ValueError(f"CLI 退出 {proc.returncode}: {(proc.stderr or proc.stdout)[-400:]}")
    return proc.stdout


def check_version(actual, minimum):
    if actual < minimum:
        raise ValueError(f"嘉立创 EDA 专业版 {version_text(actual)} 低于技能最低版本 {version_text(minimum)}，请升级")


@lru_cache(maxsize=1)
def preflight():
    from guard import check_runtime

    check_runtime()
    executable = shutil.which(CLI)
    if not executable:
        raise ValueError("未找到可执行的嘉立创 CLI")
    binary = Path(executable).resolve()
    app = None
    if binary.parent.name == "MacOS" and binary.parent.parent.name == "Contents":
        with (binary.parent.parent / "Info.plist").open("rb") as stream:
            app = plistlib.load(stream).get("CFBundleShortVersionString", "")
        if not isinstance(app, str) or not re.fullmatch(r"\d+\.\d+\.\d+", app):
            raise ValueError("无法核实嘉立创 App 版本")
        check_version(tuple(map(int, app.split("."))), BASELINE)
    help_text = _execute(["--help"], 12)
    match = re.search(r"^JLCEDA Pro (\d+\.\d+\.\d+)(?:\.[a-zA-Z0-9]+)?\s*$", help_text, re.M)
    if not match:
        raise ValueError("无法识别嘉立创专业版 CLI 或版本")
    version = match[1]
    if app and app != version:
        raise ValueError(f"App 版本 {app} 与 CLI 版本 {version} 不一致")
    actual = tuple(map(int, version.split(".")))
    check_version(actual, BASELINE)
    if (not all(cmd in help_text for cmd in ("invoke", "session", "open"))
            or "--headless" not in _execute(["open", "--help"], 12)):
        raise ValueError("CLI 缺少必要命令或不支持无头模式")
    return actual


def check_ready():
    """只校验本地安装与 CLI 能力，保留调用方使用的版本二元组。"""
    return preflight(), BASELINE


def _run(args: list[str], timeout: int = 120) -> str:
    if not args or args[0] == "activate" or (args[0].startswith("-") and args != ["--help"]):
        raise ValueError("禁止启动或激活可见窗口")
    if args[0] == "invoke" and list(args) != ["invoke", "--help"]:
        raise ValueError("禁止通用 invoke，请通过 schematic.py build 或 emit.py 执行排版")
    if args[0] not in {"--help", "doctor", "doc", "session", "open", "format", "mode", "invoke"}:
        raise ValueError("未支持的 CLI 命令")
    if args[0] == "open" and args != ["open", "--help"]:
        if args != ["open", "--headless", "true"] and not (
            len(args) == 5 and args[1] == "--path" and Path(args[2]).is_absolute()
            and args[3:] == ["--headless", "true"]
        ):
            raise ValueError("只允许显式 --headless true 打开工程")
        check_ready()
    else:
        preflight()
    return _execute(args, timeout)


def require_hidden(session):
    check_ready()
    rows = [r for r in query(["session", "list"]) if r.get("sessionId") == session]
    if (not session or len(rows) != 1 or rows[0].get("status") != "alive"
            or rows[0].get("origin") != "cli" or rows[0].get("headless") is not True):
        raise ValueError("拒绝写入，无法确认 CLI 无头会话")


def _first_json(text: str):
    """只接受一个顶层 CLI 信封，忽略前后日志，不能用嵌套 ok 掩盖失败。"""
    decoder = json.JSONDecoder()
    found = []
    pos = 0
    while (pos := text.find("{", pos)) >= 0:
        try:
            data, pos = decoder.raw_decode(text, pos)
        except ValueError:
            pos += 1
            continue
        if isinstance(data, dict) and isinstance(data.get("ok"), bool):
            found.append(data)
    if len(found) != 1:
        raise ValueError(f"CLI 信封数量异常 {len(found)}")
    return found[0]


def query(args, timeout=20):
    return _value(_run(args, timeout))


def _value(output):
    data = _first_json(output)
    if not data["ok"] or data.get("value") is None:
        raise ValueError(f"CLI 未返回有效结果 {str(data.get('error'))[:300]}")
    return data["value"]


def doc_api(class_name: str | None = None,
            method_name: str | None = None,
            search: str | None = None) -> dict:
    """查询接口文档。返回解析后的 JSON。"""
    args = ["doc", "api"]
    if class_name:
        args += ["--class-name", class_name]
    if method_name:
        args += ["--method-name", method_name]
    if search:
        args += ["--search", search]
    return _first_json(_run(args))


def has_api(class_name: str, method_name: str) -> bool:
    """确认接口在当前客户端版本里真的存在。调任何接口前先问这个。"""
    try:
        result = doc_api(class_name, method_name)
    except (ValueError, json.JSONDecodeError):
        return False
    return bool(result.get("ok")) and bool(result.get("value"))


def sessions():
    rows = query(["session", "list"])
    if not isinstance(rows, list):
        raise ValueError("会话响应格式错误")
    return [{"session": r["sessionId"], "path": r.get("path")} for r in rows
            if isinstance(r, dict) and r.get("status") == "alive"]


def _bundled(session, scripts, args, seconds, *, source=None, binding=None):
    """Only adapter-owned programs. JSON arguments never become JavaScript."""
    if (Path(__file__).resolve().parents[1] / "runtime-manifest.json").exists():
        if scripts == ("ports",) or scripts == ("migrate",) and args.get("op") not in ("focus", "image", "vectors"):
            raise ValueError("发布包只允许跨页只读操作")
    if scripts == ("provision",) and args.get("op") in ("roots", "create"):
        raise ValueError("禁止绕过项目目录创建工程")
    if scripts == ("new_sheets",):
        from guard import require_phase
        from acceptance import regenerate
        require_hidden(session)
        expected = regenerate(args["plan"], source)
        verified = authorize_build(*source)
        active = require_phase("build")
        if (verified.get("session") != session or verified.get("initial") != args["target"]
                or expected.get("schema") != 5 or "targets" in active):
            raise ValueError("分页未绑定本次新建工程")
        args = dict(target=args["target"], names=[p["sheet"]["name"] for p in expected["pages"]])
    if scripts == ("layout", "draw"):
        from acceptance import regenerate
        from measure import FIELDS

        require_hidden(session)
        expected = regenerate(args["action"]["plan"], source)
        if args.get("fields") != FIELDS:
            raise ValueError("新绘必须完整采集空白页基线")
        pages = {}
        if not expected.get("migrationFixture"):
            verified = authorize_build(*source)
        if expected.get("schema") == 5:
            from guard import require_phase
            targets = require_phase("build").get("targets", [])
            if session != verified.get("session") or args["target"] not in targets:
                raise ValueError("目标不属于本次新绘页集")
            expected = expected["pages"][targets.index(args["target"])]
            pages = dict(pages=[t["page"] for t in targets])
        if expected.get("schema") == 4:
            # Keep CLI arguments below the per-argument limit on long test boards.
            expected = {k: expected[k] for k in ("schema", "parts", "wires", "flags", "appearance", "legend", "ports") if k in expected}
            if len(expected["parts"]) > 50:
                seconds = 180
        # Preserve UTF-8 across the client's chunked CLI transport for large sheets.
        args = dict(target=args["target"], fields=FIELDS, baseline=args["baseline"],
                    action=dict(plan=json.dumps(expected, separators=(",", ":"), allow_nan=False), **pages))
    elif scripts == ("layout", "emit"):
        args = _local_request(session, args, source, binding)
    elif scripts == ("layout",) and args.get("action"):
        raise ValueError("只读采集禁止写入")
    preflight()
    if not isinstance(session, str) or not session or session.startswith("-"):
        raise ValueError("无效会话")
    command = ["invoke", "--session", session]
    if scripts == ("svg",):
        command += ["--code", "return await (await eda.sch_ManufactureData.getSvgFile('audit')).text();"]
    elif scripts in (("library",), ("capture",), ("provision",), ("new_sheets",), ("ports",), ("migrate",)):
        command += ["--code-file", str(Path(__file__).with_name(scripts[0] + ".js"))]
    elif scripts in (("layout",), ("layout", "emit"), ("layout", "draw")):
        command += ["--code", "".join(Path(__file__).with_name(s + ".js").read_text() for s in scripts)]
    else:
        raise ValueError("未知内置脚本")
    if args is not None:
        command += ["--args", json.dumps(args, separators=(",", ":"), allow_nan=False)]
    command += ["--timeout", str(seconds * 1000)]
    return _value(_launch(command, seconds + 10))


def library(ids):
    """Read single-unit symbol geometry in our own project-free headless session."""
    if not ids or not all(isinstance(k, str) and re.fullmatch(r"C[0-9]+(?:@[0-9a-f]{32})?", k) for k in ids) or len(
            {k.split("@")[0] for k in ids}) != len(ids):
        raise ValueError("仅接受明确的立创料号，如 C12345")
    known = {r["sessionId"] for r in query(["session", "list"])}
    opened = query(["open", "--headless", "true"])
    sid = opened["sessionId"]
    if not sid or sid in known or opened.get("path") or opened.get("headless") is not True:
        raise ValueError("未取得独立后台查库会话")

    def check():
        require_hidden(sid)
        row, = [r for r in query(["session", "list"]) if r.get("sessionId") == sid]
        if row.get("path"):
            raise ValueError("查库会话已有工程，禁止继续")

    check()
    try:
        return _bundled(sid, ("library",), {"ids": sorted(set(ids))}, 100)
    finally:
        check()
        query(["session", "close", "--session", sid, "--destroy"])


def invoke(session: str, args: dict):
    """仅运行随技能发布的只读脚本，不接受外部代码。"""
    return _bundled(session, ("capture",), args, 45)


def layout(session, args, *, binding=None, source=None):
    """局部写入必须可由原始快照、分组和设计重新预演。"""
    if not args.get("action"):
        result = _bundled(session, ("layout",), dict(args, asciiResult=True), 100)
        return json.loads(result) if isinstance(result, str) else result
    return _bundled(session, ("layout", "emit"), args, 100, source=source, binding=binding)


def _local_request(session, args, source, binding):
    if binding is None:
        require_hidden(session)
    else:
        binding.verify(session, args["target"])
    from emit import preview, verified
    from measure import FIELDS

    if source is None or source[1] is None:
        raise ValueError("缺局部排版预演输入，请使用 emit.py")
    raw, plan, design = source
    action = args["action"]
    if action["op"] == "move" and plan.get("mode", "auto") == "auto":
        from guard import check_move
        check_move(raw, plan, design, action)
    expected = preview(raw, plan, action["group"], action["op"], delta=action.get("delta"),
                       net=action.get("net"), view=verified(raw, design))
    request = dict(target=raw["target"], fields=FIELDS, baseline=raw["objects"], action=expected)
    if args != request:
        raise ValueError("局部操作与排版预演不符")
    return request


def authorize_build(spec, library, record):
    """Protect real project creation even for callers importing build.py."""
    from guard import require_build

    return require_build(spec, library, record)


def draw(session, args, *, source=None):
    """Only dispatch geometry regenerated from the original design and library."""
    return _bundled(session, ("layout", "draw"), args, 100, source=source)


def new_sheets(session, target, plan, source):
    return _bundled(session, ("new_sheets",), dict(target=target, plan=plan), 90, source=source)


def rendered(session, raw):
    """只读单页 SVG，与画布网络组关联，保留同网不同功能段的线宽。"""
    from io import StringIO
    from widths import rendered as segments

    require_hidden(session)
    if invoke(session, {}) != raw["target"]:
        raise ValueError("导出前页面变化")
    svg = _bundled(session, ("svg",), None, 60)
    if invoke(session, {}) != raw["target"]:
        raise ValueError("导出后页面变化")
    canvas = dict(w=[dict(primitiveId=w["PrimitiveId"],net=w["Net"],line=w["Line"])
                     for w in raw["objects"].values() if w["kind"]=="Wire"],r=[],t=[])
    return segments(canvas, StringIO(svg))["segments"]


def provision(session, args):
    require_hidden(session)
    return _bundled(session, ("provision",), args, 60)


def ports_probe(session, args):
    """Dedicated new-project two-page port semantics probe, not a migration API."""
    require_hidden(session)
    return _bundled(session, ("ports",), args, 100)


if __name__ == "__main__":
    try:
        installed, minimum = check_ready()
    except (OSError, ValueError, subprocess.SubprocessError, plistlib.InvalidFileException) as exc:
        sys.exit(f"任务已停止，嘉立创 CLI 检查失败（{CLI}）{exc}。请检查 LCEDA_CLI 或安装/升级专业版 {DOWNLOAD}")
    print(f"本地检查通过，CLI {CLI}，版本 {version_text(installed)}，最低要求 {version_text(minimum)}，支持无头模式")
    if sys.argv[1:] == ["--check"]:
        sys.exit(0)
    for cls, method in [
        ("SCH_PrimitiveRectangle", "create"),
        ("SCH_PrimitiveText", "create"),
        ("SCH_PrimitiveComponent", "create"),
        ("SCH_PrimitiveWire", "create"),
    ]:
        ok = has_api(cls, method)
        print(f"{'有' if ok else '无'}  {cls}.{method}")


def migration(session, args):
    require_hidden(session)
    return _bundled(session, ("migrate",), args, 90)


def validate_sheet(path):
    result = query(["format", "validate", "--file", str(path)])
    if result.get("ok") is not True:
        raise ValueError(str(result.get("problems"))[:600])
    return result["summary"]


def source_page(reg):
    return (Path(reg['path']).parent/'sch/Schematic1/P1.esch2').read_bytes()


def transfer_records(reg, targets, selected, folder, initial):
    """Relocate unchanged records only in the closed, newly seeded two-page fixture."""
    from groups import require
    from measure import dump

    def split(data, uuid):
        libs, page = {}, []
        dest = None
        for line in data.splitlines(keepends=True):
            if not line.strip():
                continue
            header, body = line.decode().rstrip().split('||', 1)
            h = json.loads(header)
            if h['type']=='DOCHEAD':
                meta = json.loads(body[:-1])
                require(not page,'页后出现额外文档')
                if meta['docType']=='SCH_PAGE':
                    require(meta['uuid']==uuid,'图页身份不符')
                    dest = page
                else:
                    key = (meta['docType'],meta['uuid'])
                    require(key not in libs,'重复库文档')
                    dest = libs[key] = []
            dest.append(line.rstrip().removesuffix(b'|') + b'|\n')
        require(page,'缺图页记录')
        return libs,page

    path = Path(reg['path'])
    files = [path.parent/'sch'/'Schematic1'/(t['name']+'.esch2') for t in targets]
    require([t['name'] for t in targets]==['P1','P2'] and reg['created_for_test'] is True
            and reg['target']==targets[0] and path.stem.startswith('SchBeauty-Stage4-')
            and all(f.resolve()==f for f in files) and set(path.parent.rglob('*.esch2'))==set(files),
            '非独立双页测试工程')
    originals = [f.read_bytes() for f in files]
    require(originals[0]==initial,'源页已变化')
    (libs,src),(other,dst) = [split(data,t['page']) for data,t in zip(originals,targets)]
    remain, moved, found = [],[],set()
    for line in src:
        header,body = line.decode().rstrip().split('||',1)
        h = json.loads(header)
        kind = h['type']
        require(kind in ('DOCHEAD','META','WIRE','LINE','ATTR','COMPONENT'),'未知记录 '+kind)
        v = json.loads(body[:-1])
        key = h.get('id')
        owner = v.get('parentId',v.get('lineGroup',key))
        if owner in selected:
            require(not v.get('locked') and not v.get('groupId'),'锁定或共享图元')
            moved.append(line)
            if kind in ('WIRE','COMPONENT'):
                found.add(key)
        else:
            remain.append(line)
    require(found==set(selected),'迁移归属与磁盘不符')
    def pack(lib,rows):
        return b''.join(line for doc in [*lib.values(),rows] for line in doc)
    changes = [pack(libs,remain),pack({**libs,**other},dst+moved)]
    checks = []
    for f,data,old in zip(files,changes,originals):
        (folder/('original-'+f.name)).write_bytes(old)
        candidate = folder/f.name
        candidate.write_bytes(data)
        checks.append(validate_sheet(candidate))
    dump(dict(records=len(moved),checks=checks),folder/'validation.json')
    require(not any(r['path'] and Path(r['path']).resolve()==path for r in sessions())
            and originals==[f.read_bytes() for f in files], '会话或基线变化')
    for f,data in zip(files,changes):
        tmp = f.with_suffix('.pending')
        with tmp.open('xb') as stream:
            stream.write(data)
        tmp.replace(f)
