#!/usr/bin/env python3
"""提交前自动递增技能版本号（patch 位）。

由 ``scripts/hooks/pre-commit`` 调用，也可以手动运行：

    python3 scripts/bump_version.py             # 递增并 git add
    python3 scripts/bump_version.py --dry-run   # 只显示将要发生的改动

规则
----
- 版本号写在 ``SKILL.md`` frontmatter 的 ``version`` 字段，形如 ``1.0`` 或 ``1.0.3``。
- 每次提交把 patch 位加一；不足三位的补 0，所以 ``1.0`` → ``1.0.1``。
- 工作区版本号与 HEAD 不一致时视为手动改版，保留手动值，不自动递增。
- 合并、变基、首次提交，或设置环境变量 ``SKIP_VERSION_BUMP=1`` 时跳过。
- 只更新 ``SKILL.md``、``README.md`` 与 ``README.en.md`` 里的版本展示
  （标题、当前版本行、安装命令中的 zip 文件名），不改其他内容。
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "SKILL.md"
README = ROOT / "README.md"
README_EN = ROOT / "README.en.md"

VERSION_LINE = re.compile(r'(?m)^[ \t]*version:[ \t]*"?(\d+(?:\.\d+)*)"?[ \t]*$')
TITLE = re.compile(r"(#\s*lceda-sch-bonsai\s+v)(\d+(?:\.\d+)*)")
CURRENT = re.compile(r"(当前版本\s*\*\*v)(\d+(?:\.\d+)*)(\*\*（)(\d{4}-\d{2}-\d{2})(）)")
CURRENT_EN = re.compile(
    r"(Current version\s*\*\*v)(\d+(?:\.\d+)*)(\*\* \()(\d{4}-\d{2}-\d{2})(\))"
)
ZIP = re.compile(r"(lceda-sch-bonsai-)(\d+(?:\.\d+)*)(\.zip)")


def git(*args: str) -> str | None:
    """跑一条 git 命令，失败返回 None。"""
    result = subprocess.run(
        ["git", *args], cwd=ROOT, capture_output=True, text=True, check=False
    )
    return result.stdout if result.returncode == 0 else None


def frontmatter(text: str) -> str:
    """取出文件开头的 YAML frontmatter 块。"""
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    return text[3:end] if end != -1 else text[3:]


def read_version(text: str) -> str | None:
    match = VERSION_LINE.search(frontmatter(text))
    return match.group(1) if match else None


def bump(version: str) -> str:
    parts = [int(p) for p in version.split(".")]
    while len(parts) < 3:
        parts.append(0)
    parts[2] += 1
    return ".".join(map(str, parts))


def skip_reason() -> str | None:
    if os.environ.get("SKIP_VERSION_BUMP"):
        return "已设置 SKIP_VERSION_BUMP"
    if not SKILL.exists():
        return "找不到 SKILL.md"
    git_dir = ROOT / ".git"
    if (git_dir / "MERGE_HEAD").exists():
        return "合并提交"
    if (git_dir / "rebase-merge").exists() or (git_dir / "rebase-apply").exists():
        return "变基中"
    return None


def main() -> int:
    dry_run = "--dry-run" in sys.argv[1:]

    reason = skip_reason()
    if reason:
        print(f"[bump_version] 跳过：{reason}")
        return 0

    head = git("show", "HEAD:SKILL.md")
    if head is None:
        print("[bump_version] 跳过：仓库还没有 HEAD（首次提交）")
        return 0

    head_version = read_version(head)
    work_text = SKILL.read_text(encoding="utf-8")
    work_version = read_version(work_text)
    if work_version is None:
        print("[bump_version] 跳过：SKILL.md frontmatter 里没有 version 字段")
        return 0
    if head_version is None:
        print("[bump_version] 跳过：HEAD 的 SKILL.md 没有 version 字段")
        return 0
    if work_version != head_version:
        print(f"[bump_version] 跳过：检测到手动改版 {head_version} → {work_version}，保留手动值")
        return 0

    new_version = bump(work_version)
    today = date.today().isoformat()

    skill_text = VERSION_LINE.sub(f'  version: "{new_version}"', work_text, count=1)
    skill_text = TITLE.sub(rf"\g<1>{new_version}", skill_text)
    skill_text = ZIP.sub(rf"\g<1>{new_version}\g<3>", skill_text)

    print(f"[bump_version] v{work_version} → v{new_version}（{today}）")
    if dry_run:
        print("[bump_version] dry-run：未写入文件，未 git add")
        return 0

    SKILL.write_text(skill_text, encoding="utf-8")
    changed = ["SKILL.md"]
    for path, current in ((README, CURRENT), (README_EN, CURRENT_EN)):
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        text = TITLE.sub(rf"\g<1>{new_version}", text)
        text = current.sub(rf"\g<1>{new_version}\g<3>{today}\g<5>", text)
        text = ZIP.sub(rf"\g<1>{new_version}\g<3>", text)
        path.write_text(text, encoding="utf-8")
        changed.append(path.name)
    git("add", *changed)
    print("[bump_version] 已写入并加入本次提交：" + "、".join(changed))
    return 0


if __name__ == "__main__":
    sys.exit(main())
