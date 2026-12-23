"""Persistent project limits. The drawing process cannot reset the ledger."""
import hashlib
import json
import os
import sqlite3
import secrets
from contextlib import closing
import time
from contextvars import ContextVar
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMITS = {"recognize": 2, "preview": 2, "layout": 2, "build": 1}
WINDOW = 600
_active = ContextVar("active_task", default=None)


class Blocked(ValueError):
    def __init__(self, code, message, issues=()):
        super().__init__(message)
        self.code = code
        self.issues = list(issues)


def digest(value):
    payload = json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def inventory(root):
    paths = [root / "SKILL.md"]
    for directory, extensions in (("scripts", {".py", ".js"}), ("references", {".md", ".json", ".pem"})):
        paths.extend(p for p in (root / directory).iterdir() if p.suffix in extensions)
    if any(p.is_symlink() or p.parent.is_symlink() for p in paths):
        raise Blocked("integrity", "技能文件不能指向外部源码")
    return {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def check_runtime(root=ROOT):
    """Release packages carry an inventory. Also pin the working tree during a task."""
    actual = inventory(root)
    manifest = root / "runtime-manifest.json"
    if manifest.exists() or manifest.is_symlink():
        if manifest.is_symlink() or json.loads(manifest.read_text(encoding="utf-8")) != actual:
            raise Blocked("integrity", "技能程序或规则与发布清单不符，停止使用")
    elif not root.stat().st_mode & 0o200 or not (root / "tools/package_release.py").is_file():
        raise Blocked("integrity", "安装缺少发布清单，停止使用")
    return digest(actual)


def check_output(path):
    target = path.resolve()
    if target.is_relative_to(ROOT):
        # Keep development demos under out/ working. Installed skills are read-only.
        if (ROOT / "runtime-manifest.json").exists() or not target.is_relative_to(ROOT / "out"):
            raise Blocked("output", "输出目录必须在技能目录之外")


def workspace(source):
    path = source.resolve()
    return next((p.parent for p in path.parents if p.name == ".bonsai"), path.parent)


def home():
    # Environment variables are supplied by the caller, not an identity provider.
    if os.name == "posix":
        import pwd
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    return Path.home()


def task_key(source):
    return digest(["workspace", str(workspace(source))])


def database():
    folder = home() / ".local" / "state" / "lceda-sch-bonsai"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = folder / "tasks.sqlite3"
    if path.is_symlink() or folder.is_symlink():
        raise Blocked("integrity", "任务库路径不能重定向")
    return sqlite3.connect(path, timeout=3)


def identify(db, source, *, claim=False):
    """Persist project and input aliases in the same transaction as the reservation."""
    primary = task_key(source)
    keys = [primary, digest(["source", str(source.resolve())])]
    host = os.environ.get("BONSAI_TASK_ID", "").strip()
    if host:
        keys.append(digest(["host", host]))
    db.execute("CREATE TABLE IF NOT EXISTS aliases (alias TEXT PRIMARY KEY, job TEXT NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    jobs = set()
    for key in keys:
        jobs.update(row[0] for row in db.execute(
            "SELECT job FROM aliases WHERE alias=? UNION SELECT id FROM tasks WHERE id=?", (key, key)))
    if len(jobs) > 1:
        raise Blocked("identity", "任务与工程已有不同记录，禁止合并重试")
    job = next(iter(jobs), primary)
    if claim:
        db.executemany("INSERT OR IGNORE INTO aliases VALUES (?,?)", [(key, job) for key in keys])
    return job


def initial():
    return dict(start=time.time(), state="new", attempts={}, versions=[], ready=None)


# Frozen manifests of the 1.8.0 release and its development tree. Only that
# release's first, failed flag placement qualifies for the 1.8.1 correction.
FLAG_FIX_RUNTIMES = {
    "cf7f95fda466f3bc4984e8bd397a2a60e7e92eb1e2035e698d9ef74e09744239",
    "465cb6a72f3e8737b216dccd4df1d048dc516ffd4f892ff8cda7783791776420",
}


def flag_fix_available(state):
    return (state["state"] == "blocked" and state.get("runtime") in FLAG_FIX_RUNTIMES
            and state.get("error", "").endswith(" · 预计文字压线")
            and state.get("baseline") and state["baseline"] != digest(None)
            and not any(state.get(k) for k in ("ready", "receipt", "reviewPath", "previousFailure"))
            and len(state["versions"]) == 1
            and state["attempts"] == {"preview": state["versions"]})


def design_key(spec):
    """Ignore confirmation flags, project labels, unused library entries and JSON ordering."""
    return digest([spec.get("parts"), {n: sorted(pins) for n, pins in spec.get("nets", {}).items()},
                   sorted(spec.get("noConnect", [])), spec.get("sheets")])


def next_run(state, root, spec, fingerprint, baseline):
    """Determine eligibility without changing the task or minting a build receipt."""
    import project
    if state["state"] != "finished" or state.get("workspace") != str(root):
        return None
    if not baseline or spec.get("schema") != "topology-v1":
        return None
    if fingerprint in state["versions"] or state.get("designKey") == design_key(spec):
        return "same-design"
    # Legacy records have no structured design key. Require an independent
    # change in the requirements too, so a library refresh cannot reopen them.
    if not state.get("designKey") and state.get("baseline") == digest(baseline):
        return "legacy-baseline-unchanged"
    try:
        project.check_directory(root)
    except ValueError as exc:
        return str(exc)
    return "new-design"


def status(source, mapping=None):
    with closing(database()) as db:
        state = load(db, identify(db, source))
    revision = digest(state) if state["state"] != "new" else None
    details = {"run": state.get("run", 1)}
    mapping = mapping or source.with_name("library.json")
    if state["state"] in ("finished", "open") and source.is_file() and mapping.is_file():
        from groups import read
        spec = read(source)
        if isinstance(spec, dict) and spec.get("schema") == "topology-v1":
            root = workspace(source)
            path = root / ".bonsai/requirements.json"
            baseline = read(path) if path.is_file() else None
            fingerprint = digest((spec, read(mapping)))
            action = next_run(state, root, spec, fingerprint, baseline)
            if action == "new-design":
                details.update(nextAction=action, nextRun=state.get("run", 1) + 1,
                               message="上一轮已完成，新设计可直接 auto，旧记录将归档")
            elif action:
                details["nextAction"] = action
            if (state["state"] == "open" and state.get("ready") == fingerprint
                    and state.get("baseline") == digest(baseline)
                    and state.get("runtime") == check_runtime() and state.get("reviewPath")
                    and time.time() < state["start"] + WINDOW):
                details.update(nextAction="build", review=state["reviewPath"])
    remaining = max(0, int(state["start"] + WINDOW - time.time()))
    if state["state"] == "open" and not remaining:
        state["state"] = "expired"
    return dict(state=state["state"], workspace=str(workspace(source)), revision=revision,
                attempts={k: len(v) for k, v in state["attempts"].items()},
                limits=LIMITS, remainingSeconds=remaining,
                lastError=state.get("error"), **details,
                **({"upgradePreview": "1.8.0 → 1.8.1"} if flag_fix_available(state) else {}))


def load(db, key):
    db.execute("CREATE TABLE IF NOT EXISTS tasks (id TEXT PRIMARY KEY, payload TEXT NOT NULL)")
    row = db.execute("SELECT payload FROM tasks WHERE id=?", (key,)).fetchone()
    return json.loads(row[0]) if row else initial()


def save(db, key, state):
    db.execute("INSERT OR REPLACE INTO tasks VALUES (?,?)", (key, json.dumps(state)))
    db.commit()


def reserve(state, command, fingerprint, runtime, *, upgrade=None, baseline=None):
    if upgrade is not None:
        if (command != "preview" or not flag_fix_available(state) or digest(state) != upgrade
                or runtime in FLAG_FIX_RUNTIMES or state["versions"] != [fingerprint]
                or state["baseline"] != digest(baseline)):
            raise Blocked("upgrade", "仅限 v1.8.0 首次分页压线失败的原任务、原输入和原需求")
        state["previousFailure"] = dict(revision=upgrade, start=state["start"],
                                        runtime=state["runtime"], error=state.pop("error"))
        state.update(runtime=runtime, start=time.time(), state="open")

    if state["state"] in ("running", "blocked", "finished"):
        raise Blocked("closed", "任务已停止、已完成或执行中，禁止重试 " + state.get("error", ""))
    if state.setdefault("runtime", runtime) != runtime:
        raise Blocked("integrity", "任务期间程序或规则已变化，停止执行")
    if not 0 <= time.time() - state["start"] < WINDOW:
        raise Blocked("timeout", "已超过 10 分钟，停止启动后续步骤")
    attempts = state["attempts"]
    history = attempts.setdefault(command, [])
    if len(history) >= LIMITS[command]:
        raise Blocked("limit", f"{command} 已达次数上限")
    if fingerprint in history and upgrade is None:
        raise Blocked("duplicate", "输入未变化，禁止重复计算，请使用已有结果")
    versions = state["versions"]
    if command == "build":
        if state["ready"] != fingerprint:
            raise Blocked("review", "缺同一任务、同一输入的可写预览")
    elif not versions or fingerprint != versions[-1]:
        if len(versions) >= 2:
            raise Blocked("limit", "已使用一次输入补正，禁止继续试错")
        versions.append(fingerprint)
        state.update(ready=None, receipt=None, reviewPath=None)
    if ((command == "layout" and (attempts.get("preview") or attempts.get("recognize")))
            or (command != "layout" and attempts.get("layout"))):
        raise Blocked("scope", "禁止在同一任务切换排版与新绘入口")
    history.append(fingerprint)
    state["state"] = "running"


def require_phase(*commands):
    active = _active.get()
    if not active or active["command"] not in commands:
        raise Blocked("scope", "禁止直接调用内部计算，请使用受计数的 schematic.py 入口")
    return active


def require_inputs(spec, library, *commands):
    active = require_phase(*commands)
    if active["inputs"] != digest((spec, library)):
        raise Blocked("scope", "本次计算与登记的输入不一致")


def require_build(spec, library, record):
    active = _active.get()
    if not active or active["command"] != "build" or active["inputs"] != digest((spec, library)):
        raise Blocked("scope", "禁止直接生成工程，请使用同一任务的 schematic.py build")
    import review
    result = authorized()
    if review.digest(record) != review.digest(result["record"]) or record["inputs"] != review.digest([spec, library]):
        raise Blocked("review", "提交内容与程序复核不符")
    return result


def authorized(target=None):
    import independent
    active = require_phase("build")
    with closing(database()) as db:
        saved = load(db, active["job"])
    if (saved["state"] != "running" or saved["ready"] != active["inputs"]
            or not saved.get("receipt") or saved["receipt"] != active["receipt"]
            or saved["workspace"] != str(active["root"])):
        raise Blocked("review", "没有已登记的本轮写入任务")
    return independent.verify_reservation(active, target)


def sheet_check(spec, library, baseline):
    """Return only partition and feasibility diagnostics. No plan, receipt or reservation."""
    import draw
    import review
    if spec.get("schema") != "topology-v1":
        raise ValueError("分页检查仅适用于 topology-v1")
    token = _active.set(dict(command="sheet-check", inputs=digest((spec, library))))
    try:
        plan = draw.plan(spec, library)
        record, _ = review.evaluate(spec, library, plan, baseline)
        pages = plan.get("pages", [plan])
        return dict(pageCount=len(pages), sheets=[
            dict(name=p.get("sheet", {}).get("name", "P1"),
                 members=sorted(p["design"]["parts"]), blocks=list(p["appearance"]["frames"]))
            for p in pages], links=plan.get("links", {}), blockers=record["blockers"],
            pending=plan["pending"], scope="只读检查，不登记预览或写入许可")
    finally:
        _active.reset(token)


def readback(raw, spec, library, occupied=None):
    """Offline verification is bound to an exported netlist, never a preview."""
    import draw
    if raw.get("schema") == "sheets-readback-v1":
        exports = raw["sheets"]
        if not isinstance(exports, list) or len(exports) < 2:
            raise Blocked("readback", "缺分页回读包")
    else:
        exports = [raw]
    for page in exports:
        check_export(page, spec)
    token = _active.set(dict(command="verify", inputs=digest((spec, library))))
    try:
        return draw.audit(raw, draw.plan(spec, library, occupied))
    finally:
        _active.reset(token)


def check_export(raw, spec):
    from evidence import pads
    from check_net_names import endpoints
    if not raw.get("objects") or not raw.get("netlist", {}).get("components") or not raw.get("pads"):
        raise Blocked("readback", "需要完整的客户端回读包")
    if endpoints(raw["netlist"]) != endpoints(spec):
        raise Blocked("readback", "回读端点与设计不符")
    _, exported = pads(raw["pads"])
    if exported != {name: set(pins) for name, pins in spec["nets"].items()}:
        raise Blocked("readback", "回读 PADS 与设计不符")


def require_layout(raw, plan, design):
    active = require_phase("layout", "check-move")
    if active["inputs"] != digest((raw, plan, design)):
        raise Blocked("scope", "排版与登记的输入不一致")


def check_move(raw, plan, design, action):
    """Dispatch can check a single proposed edit, without returning a new preview."""
    import lint
    token = _active.set(dict(command="check-move", inputs=digest((raw, plan, design))))
    try:
        report = lint.preflight(raw, plan, design)
        if report["issues"] or report["order"][:1] != [action["group"]]:
            raise ValueError("移动未通过自动排版或未按预演顺序")
        move = next(m for m in report["moves"] if m["id"] == action["group"])
        if move["delta"] != action.get("delta"):
            raise ValueError("位移与自动排版不符")
    finally:
        _active.reset(token)


def execute(source, command, inputs, operation, *, baseline=None, upgrade=None):
    """Commit before doing work. Even an interrupted worker leaves a closed reservation."""
    runtime = check_runtime()
    fingerprint = digest(inputs)
    root = workspace(source)
    with closing(database()) as db:
        db.execute("BEGIN IMMEDIATE")
        key = identify(db, source, claim=True)
        state = load(db, key)
        if state.setdefault("workspace", str(root)) != str(root):
            raise Blocked("identity", "同一任务不能更换项目目录")
        if (state["state"] == "finished" and command in ("preview", "recognize")
                and upgrade is None and isinstance(inputs, tuple) and len(inputs) == 2
                and isinstance(inputs[0], dict)):
            action = next_run(state, root, inputs[0], fingerprint, baseline)
            if action == "new-design":
                # Archive and reserve in the same transaction under the workspace lock.
                # Never inherit a previous challenge, approval, timer or attempt count.
                run = state.get("run", 1)
                db.execute("CREATE TABLE IF NOT EXISTS task_history (job TEXT, run INTEGER, "
                           "payload TEXT NOT NULL, PRIMARY KEY(job, run))")
                db.execute("INSERT INTO task_history VALUES (?, ?, ?)", (key, run, json.dumps(state)))
                state = dict(initial(), workspace=str(root), run=run + 1)
            elif action:
                raise Blocked("closed", "上一轮已完成，无法启动新设计 " + action)
        reserve(state, command, fingerprint, runtime, upgrade=upgrade, baseline=baseline)
        save(db, key, state)
        try:
            if state.setdefault("baseline", digest(baseline)) != digest(baseline):
                raise Blocked("baseline", "任务期间独立需求已变化，禁止改验收条件")
            if command == "preview":
                state["challenge"] = secrets.token_hex(24)
            active = dict(command=command, inputs=fingerprint, root=root, runtime=runtime,
                          job=key, reviewPath=state.get("reviewPath"),
                          baseline=baseline, challenge=state.get("challenge"), receipt=state.get("receipt"))
            token = _active.set(active)
            try:
                result = operation()
            finally:
                _active.reset(token)
            if command == "layout" and result["issues"]:
                raise Blocked("layout", "无合格布局，保留预演，停止操作", result["issues"])
            if command == "preview":
                state["receipt"] = active.get("receipt")
                state["reviewPath"] = active.get("reviewPath")
                state["ready"] = fingerprint if state["receipt"] and state["reviewPath"] else None
            if (command == "build" and isinstance(inputs, tuple) and isinstance(inputs[0], dict)
                    and inputs[0].get("schema") == "topology-v1"):
                state["designKey"] = design_key(inputs[0])
            state["state"] = "finished" if command == "build" else "open"
        except Exception as exc:
            state.update(state="blocked", error=str(exc)[:400])
            save(db, key, state)
            raise
        save(db, key, state)
        return result
