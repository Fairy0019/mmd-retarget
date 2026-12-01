# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""构建可安装的 Blender 扩展 zip。

结构::

    dist/mmd_retarget_tools-0.1.0.zip
      blender_manifest.toml
      __init__.py
      runner.py
      validate_runner.py
      mmd_retarget/      # vendored 纯 Python 包
      configs/           # retarget/physics 预设
"""
from __future__ import annotations

import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "blender_addon" / "mmd_retarget_tools"
DIST = ROOT / "dist"
STAGE = DIST / "mmd_retarget_tools"


def _version() -> str:
    text = (ADDON / "blender_manifest.toml").read_text(encoding="utf-8")
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    return match.group(1) if match else "0.1.0"


def _ignore(_dir: str, names: list[str]) -> set[str]:
    return {name for name in names if name == "__pycache__" or name.endswith(".pyc")}


def main() -> int:
    if not (ADDON / "blender_manifest.toml").is_file():
        print(f"error: manifest not found: {ADDON}", file=sys.stderr)
        return 2
    if STAGE.exists():
        shutil.rmtree(STAGE)
    STAGE.mkdir(parents=True)

    shutil.copytree(ADDON, STAGE, dirs_exist_ok=True, ignore=_ignore)
    shutil.copytree(
        ROOT / "src" / "mmd_retarget",
        STAGE / "mmd_retarget",
        dirs_exist_ok=True,
        ignore=_ignore,
    )
    shutil.copytree(
        ROOT / "configs",
        STAGE / "configs",
        dirs_exist_ok=True,
        ignore=_ignore,
    )
    license_path = ROOT / "LICENSE"
    if license_path.is_file():
        shutil.copy2(license_path, STAGE / "LICENSE")

    version = _version()
    zip_path = DIST / f"mmd_retarget_tools-{version}.zip"
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(STAGE.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(STAGE).as_posix())
    print(f"built: {zip_path}")
    print(f"stage: {STAGE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
