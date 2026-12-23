"""Create a read-only runtime with no authoring tools, regression answers or test programs."""
import argparse
import json
from pathlib import Path
import sys
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from bump_version import read_version
from guard import inventory


def package(dest=None):
    version = read_version((ROOT / "SKILL.md").read_text(encoding="utf-8"))
    if not version:
        raise ValueError("缺技能版本")
    name = "lceda-sch-bonsai"
    dest = dest or ROOT / "out/release" / f"{name}-{version}.zip"
    dest.parent.mkdir(exist_ok=True, parents=True)
    manifest = inventory(ROOT)
    for item in ("scripts/migrate.py", "scripts/ports.js", "scripts/bump_version.py"):
        manifest.pop(item)
    if any(k.endswith(".pem") for k in manifest):
        raise ValueError("禁止在运行包内附带密钥")
    with ZipFile(dest, "x", compression=ZIP_DEFLATED) as archive:
        for path in sorted(set(manifest) | {"LICENSE"}):
            data = (ROOT / path).read_bytes()
            if str(Path.home()).encode() + b"/" in data or b"PRIVATE KEY-----" in data:
                raise ValueError(f"包含本机路径或私钥 {path}")
            archive.writestr(f"{name}/{path}", data)
            archive.filelist[-1].external_attr = 0o100444 << 16
        archive.writestr(f"{name}/runtime-manifest.json", json.dumps(manifest, sort_keys=True, indent=2))
        archive.filelist[-1].external_attr = 0o100444 << 16
    with ZipFile(dest) as archive:
        if archive.testzip() is not None:
            raise ValueError("压缩包校验失败")
    print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    package(args.out)
