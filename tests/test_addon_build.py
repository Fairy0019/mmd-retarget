# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender 扩展构建冒烟测试（纯 Python，不需要 bpy）。"""
from __future__ import annotations

import importlib.util
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_tool():
    spec = importlib.util.spec_from_file_location(
        "build_blender_extension", ROOT / "tools" / "build_blender_extension.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_build_extension_zip(tmp_path, monkeypatch):
    tool = _load_tool()
    dist = tmp_path / "dist"
    monkeypatch.setattr(tool, "DIST", dist)
    monkeypatch.setattr(tool, "STAGE", dist / "stage")

    assert tool.main() == 0
    zips = sorted(dist.glob("*.zip"))
    assert len(zips) == 1

    with zipfile.ZipFile(zips[0]) as zf:
        names = set(zf.namelist())

    assert "blender_manifest.toml" in names
    assert "__init__.py" in names
    assert "runner.py" in names
    assert "validate_runner.py" in names
    assert any(name.startswith("mmd_retarget/") for name in names)
    assert any(name.startswith("configs/") for name in names)
