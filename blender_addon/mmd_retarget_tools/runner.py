# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender add-on 与纯 Python 管线之间的薄封装。

这里不 import bpy，方便在没有 Blender 的环境做静态检查。
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parents[1]


def _bootstrap_core() -> None:
    """开发仓库用 ``src/``；打包扩展用扩展目录里的 vendored 包。"""
    for candidate in (_HERE, _REPO_ROOT / "src"):
        if (candidate / "mmd_retarget").is_dir():
            text = str(candidate)
            if text not in sys.path:
                sys.path.insert(0, text)


_bootstrap_core()


def core_available() -> bool:
    try:
        import mmd_retarget  # noqa: F401
    except Exception:
        return False
    return True


def resource_path(*parts: str) -> Path | None:
    for base in (_HERE, _REPO_ROOT):
        path = base.joinpath(*parts)
        if path.exists():
            return path
    return None


def default_config_paths() -> dict[str, str]:
    retarget = resource_path("configs", "retarget.json")
    physics = resource_path("configs", "physics.json")
    return {
        "retarget": str(retarget) if retarget else "",
        "physics": str(physics) if physics else "",
    }


def run_pipeline(
    source_model: str,
    motion: str,
    target_model: str,
    output_dir: str,
    *,
    retarget_config: str = "",
    physics_config: str = "",
    morph_map: str = "",
    run_physics: bool = True,
    progress=None,
) -> Any:
    from mmd_retarget.pipeline import run_pipeline as _run

    return _run(
        source_model,
        motion,
        target_model,
        output_dir,
        retarget_config=retarget_config or None,
        physics_config=physics_config or None,
        morph_map=morph_map or None,
        run_physics=run_physics,
        progress=progress,
    )


def validation_command(
    blender_bin: str,
    *,
    target_model: str,
    motion: str,
    out_csv: str,
    out_json: str = "",
    step: int = 20,
    start: int = 0,
    end: int | None = None,
    visibility: bool = False,
    camera: str = "",
    visibility_points: int = 3,
    thumbnails: str = "",
    contact_sheet: str = "",
    parts_config: str = "",
) -> list[str]:
    cmd = [
        blender_bin,
        "-b",
        "--python",
        str(_HERE / "validate_runner.py"),
        "--",
        "--model",
        target_model,
        "--motion",
        motion,
        "--out",
        out_csv,
        "--step",
        str(step),
        "--start",
        str(start),
    ]
    if end is not None:
        cmd += ["--end", str(end)]
    if out_json:
        cmd += ["--json", out_json]
    if visibility:
        cmd += ["--visibility", "--visibility-points", str(visibility_points)]
    if camera:
        cmd += ["--camera", camera]
    if thumbnails:
        cmd += ["--thumbnails", thumbnails]
    if contact_sheet:
        cmd += ["--contact-sheet", contact_sheet]
    if parts_config:
        cmd += ["--parts-config", parts_config]
    return cmd


def run_validation_subprocess(
    blender_bin: str,
    *,
    target_model: str,
    motion: str,
    out_csv: str,
    out_json: str = "",
    step: int = 20,
    start: int = 0,
    end: int | None = None,
    visibility: bool = False,
    camera: str = "",
    visibility_points: int = 3,
    thumbnails: str = "",
    contact_sheet: str = "",
    parts_config: str = "",
    timeout: float | None = None,
) -> tuple[int, str]:
    """在独立 Blender 进程里验证，避免 import_model 重置当前场景。"""
    cmd = validation_command(
        blender_bin,
        target_model=target_model,
        motion=motion,
        out_csv=out_csv,
        out_json=out_json,
        step=step,
        start=start,
        end=end,
        visibility=visibility,
        camera=camera,
        visibility_points=visibility_points,
        thumbnails=thumbnails,
        contact_sheet=contact_sheet,
        parts_config=parts_config,
    )
    env = os.environ.copy()
    extra = [str(_HERE), str(_REPO_ROOT / "src")]
    existing = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = os.pathsep.join([*extra, existing]).strip(os.pathsep)
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        env=env,
        timeout=timeout,
    )
    output = "\n".join(part for part in (proc.stdout, proc.stderr) if part).strip()
    return proc.returncode, output
