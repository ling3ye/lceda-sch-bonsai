"""Create only an empty folder-project index. LCEDA initializes the actual documents."""
import json
import re
from pathlib import Path

import guard
from groups import require

RESERVED = {"sch", "pcb", "panel", "eprj3-intro.md"}
EXTENSIONS = (".eprj", ".eprj2", ".eprj3", ".esch2", ".epcb2", ".epan2")


def reserved(name):
    return name.casefold() in RESERVED or name.casefold().endswith(EXTENSIONS)


def check_directory(root):
    require(not root.is_symlink() and root.resolve() == root, "工程目录不能指向其他位置")
    if root.exists():
        require(root.is_dir(), "工程目录不是文件夹")
        for entry in root.iterdir():
            require(not reserved(entry.name), f"已有工程或设计文件，禁止覆盖 {entry}")


def check_journal(root, journal, *, editing=False):
    guard.check_output(journal)
    log = journal.resolve()
    require(not root.is_relative_to(log), "工程不能位于写入日志目录中")
    if journal.absolute().is_relative_to(root):
        require(log.is_relative_to(root), "项目内日志路径不能跳转到工程外")
    if log.is_relative_to(root):
        first = log.relative_to(root).parts[0]
        require(not reserved(first), "日志不能占用工程文件或设计目录")
        if editing:
            require(first == ".bonsai", "工程内的编辑日志必须放在 .bonsai/ 下")


def destination(directory, name, journal):
    directory = Path(directory)
    require(not directory.is_symlink(), "工程目录不能是符号链接")
    root = directory.resolve()
    if directory.absolute().is_relative_to(Path.cwd()):
        require(root.is_relative_to(Path.cwd()), "工程目录不能跳转到工作区外")
    guard.check_output(root)
    require(root != root.parent and root != Path.home().resolve(), "请指定独立项目目录")
    name = root.name if name is None else name
    require(re.fullmatch(r"[\w-][\w. -]*", name) and not name.endswith((" ", "."))
            and not reserved(name), "工程名应为不含路径和扩展名的文件名")
    path = root / (name + ".eprj3")
    check_journal(root, journal)
    check_directory(root)
    return path


def initialize(path):
    guard.authorized(path)
    # Folder projects in 4.1.128 create the default board and P1 on first open.
    # No account IDs, document UUIDs or design data are copied from another project.
    check_directory(path.parent)
    path.parent.mkdir(parents=True, exist_ok=True)
    profile = {key: {} for key in ("boards", "schematics", "sheets", "pcbs", "panels",
                                   "blockSymbols", "simSchematics", "simulations")}
    # A second task with a different --name must not create a second index here.
    lock = path.parent / ".bonsai-create.lock"
    with lock.open("x"):
        pass
    try:
        check_directory(path.parent)
        with path.open("x", encoding="utf-8") as stream:
            json.dump(dict(name=path.stem, format="folder", profile=profile, config={}),
                      stream, ensure_ascii=False, indent=2)
    finally:
        lock.unlink()


def verify_index(path, target, targets=None):
    require(path.resolve(strict=True) == path, "工程路径已改变")
    index = json.loads(path.read_text(encoding="utf-8"))
    profile = index["profile"]
    sheets = profile["sheets"]
    expected = {t["page"] for t in (targets or [target])}
    if targets:
        require(all(sheets.get(t["page"], {}).get("title") == t["name"]
                    and sheets[t["page"]]["zIndex"] == i for i, t in enumerate(targets, 1)),
                "图页标题或顺序变化")
    require(index["format"] == "folder" and index["name"] == path.stem
            and set(profile["schematics"]) == {target["schematic"]}
            and set(sheets) == expected
            and all(sheets[p]["schematic_uuid"] == target["schematic"] for p in expected),
            "本地工程索引与客户端图页身份不符")
