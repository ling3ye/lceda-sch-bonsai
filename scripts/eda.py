"""嘉立创 EDA 命令行适配层。

本项目唯一调用 EDA 的地方。其他脚本只调用这里的函数，不直接拼命令行。

用法：
    python3 scripts/eda.py            # 冒烟测试：打印几个关键接口是否存在
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

# 别人机器上路径不同，用环境变量覆盖
CLI = os.environ.get(
    "LCEDA_CLI",
    "/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro",
)


def _run(args: list[str], timeout: int = 120) -> str:
    """执行一条 CLI 命令，保留原始标准输出供解析。

    必须清掉 ELECTRON_RUN_AS_NODE，否则客户端会被当成 node 解释器。
    """
    env = {k: v for k, v in os.environ.items() if k != "ELECTRON_RUN_AS_NODE"}
    proc = subprocess.run(
        [CLI, *args], capture_output=True, text=True, env=env, timeout=timeout
    )
    if proc.returncode:
        raise ValueError(f"CLI 退出 {proc.returncode}: {(proc.stderr or proc.stdout)[-400:]}")
    return proc.stdout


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
    data = _first_json(_run(args, timeout))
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


def invoke(session: str, args: dict):
    """仅运行随技能发布的只读脚本，不接受外部代码。"""
    script = Path(__file__).with_name("capture.js")
    return query(["invoke", "--session", session, "--code-file", str(script),
                  "--args", json.dumps(args), "--timeout", "45000"], 50)


def layout(session, args):
    """运行随技能发布的当前页几何读取或受限写入。"""
    code = Path(__file__).with_name("layout.js").read_text()
    if args.get("action"):
        code += Path(__file__).with_name("emit.js").read_text()
    return query(["invoke", "--session", session, "--code", code,
                  "--args", json.dumps(args, separators=(",", ":")), "--timeout", "100000"], 110)


def draw(session, args):
    """Bundled empty-page builder; caller must verify isolated registration."""
    code = Path(__file__).with_name("layout.js").read_text() + Path(__file__).with_name("draw.js").read_text()
    return query(["invoke", "--session", session, "--code", code,
                  "--args", json.dumps(args, separators=(",", ":")), "--timeout", "100000"], 110)


def provision(session, args):
    return query(["invoke", "--session", session, "--code-file",
                  str(Path(__file__).with_name("provision.js")), "--args", json.dumps(args),
                  "--timeout", "60000"], 65)


def ports_probe(session, args):
    """Dedicated new-project two-page port semantics probe, not a migration API."""
    return query(["invoke", "--session", session, "--code-file",
                  str(Path(__file__).with_name("ports.js")), "--args", json.dumps(args),
                  "--timeout", "100000"], 110)


if __name__ == "__main__":
    print(f"CLI: {CLI}")
    for cls, method in [
        ("SCH_PrimitiveRectangle", "create"),
        ("SCH_PrimitiveText", "create"),
        ("SCH_PrimitiveComponent", "create"),
        ("SCH_PrimitiveWire", "create"),
    ]:
        ok = has_api(cls, method)
        print(f"{'有' if ok else '无'}  {cls}.{method}")


def migration(session, args):
    return query(["invoke", "--session", session, "--code-file",
                  str(Path(__file__).with_name("migrate.js")), "--args", json.dumps(args),
                  "--timeout", "90000"], 100)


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
