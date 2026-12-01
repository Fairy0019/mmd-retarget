# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""可复用的文件级重定向管线（CLI / Blender 工具共用）。

输入：源 PMX、动作 VMD、目标 PMX。
输出：source/target profile、canonical、retargeted、头发物理、最终 VMD、
``run.json`` 元数据。

这个模块不依赖 Blender；Blender 面板只负责收集路径和调用它。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import __version__
from .canonical import build_canonical, save_canonical
from .physics import simulate
from .pmx import read_pmx
from .retarget import retarget_motion
from .skeleton import write_profile
from .vmd import read_vmd, write_vmd
from .writer import canonical_to_vmd

Progress = Callable[[str], None]

__all__ = ["PipelineResult", "run_pipeline"]


@dataclass
class PipelineResult:
    output_dir: Path
    source_profile: Path
    target_profile: Path
    canonical: Path
    retargeted: Path
    retargeted_vmd: Path
    final_canonical: Path
    final_vmd: Path
    metadata: Path
    stats: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return {
            "output_dir": str(self.output_dir),
            "source_profile": str(self.source_profile),
            "target_profile": str(self.target_profile),
            "canonical": str(self.canonical),
            "retargeted": str(self.retargeted),
            "retargeted_vmd": str(self.retargeted_vmd),
            "final_canonical": str(self.final_canonical),
            "final_vmd": str(self.final_vmd),
            "metadata": str(self.metadata),
            "stats": self.stats,
        }


def _load_json(value: str | Path | dict[str, Any] | None, label: str) -> dict[str, Any] | None:
    if value is None or value == "":
        return None
    if isinstance(value, dict):
        return value
    path = Path(value)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise FileNotFoundError(f"{label} not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"{label} is not valid JSON: {path}: {exc}") from exc


def _require_file(path: str | Path, label: str) -> Path:
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"{label} not found: {p}")
    return p


def run_pipeline(
    source_model: str | Path,
    motion: str | Path,
    target_model: str | Path,
    output_dir: str | Path,
    *,
    retarget_config: str | Path | dict[str, Any] | None = None,
    physics_config: str | Path | dict[str, Any] | None = None,
    morph_map: str | Path | dict[str, Any] | None = None,
    run_physics: bool = True,
    progress: Progress | None = None,
) -> PipelineResult:
    """跑完整文件级管线。

    ``progress`` 每次收到一条中文进度；异常直接抛出，由调用方展示。
    """
    say = progress or (lambda _msg: None)
    source_path = _require_file(source_model, "source PMX")
    motion_path = _require_file(motion, "motion VMD")
    target_path = _require_file(target_model, "target PMX")
    out = Path(output_dir).expanduser()
    out.mkdir(parents=True, exist_ok=True)

    retarget_cfg = _load_json(retarget_config, "retarget config")
    physics_cfg = _load_json(physics_config, "physics config")
    morph_cfg = _load_json(morph_map, "morph map")

    say(f"读取源模型：{source_path.name}")
    source_pmx = read_pmx(source_path)
    say(f"读取目标模型：{target_path.name}")
    target_pmx = read_pmx(target_path)

    say("生成源/目标骨架档案")
    source_profile_path = out / "source_profile.json"
    target_profile_path = out / "target_profile.json"
    source_profile = write_profile(source_pmx, source_profile_path)
    target_profile = write_profile(target_pmx, target_profile_path)

    say(f"解析 VMD：{motion_path.name}")
    vmd = read_vmd(motion_path, strict=False)
    say("VMD → canonical（接触段/语义关节）")
    canonical = build_canonical(
        vmd,
        source_profile,
        source_path=str(source_path),
        profile_path=str(source_profile_path),
    )
    canonical_path = out / "motion.json"
    save_canonical(canonical, canonical_path)

    say("身体重定向（比例/脚锁/骨盆/手臂 IK/平滑）")
    retargeted = retarget_motion(
        canonical, source_profile, target_profile, config=retarget_cfg
    )
    retargeted_path = out / "retargeted.json"
    save_canonical(retargeted, retargeted_path)
    retargeted_vmd_path = out / "retargeted.vmd"
    retargeted_vmd = canonical_to_vmd(
        retargeted, target_profile, morph_map=morph_cfg
    )
    write_vmd(retargeted_vmd, retargeted_vmd_path)

    if run_physics:
        say("头发物理（PBD）")
        final_motion = simulate(retargeted, target_profile, config=physics_cfg)
        final_canonical_path = out / "final.json"
        save_canonical(final_motion, final_canonical_path)
    else:
        say("跳过头发物理")
        final_motion = retargeted
        final_canonical_path = retargeted_path

    say("写出最终 VMD")
    final_vmd_obj = canonical_to_vmd(
        final_motion, target_profile, morph_map=morph_cfg
    )
    final_vmd_path = out / "final.vmd"
    write_vmd(final_vmd_obj, final_vmd_path)

    retarget_stats = retargeted.get("meta", {}).get("retarget", {})
    physics_stats = (
        final_motion.get("meta", {}).get("physics", {}) if run_physics else {}
    )
    stats: dict[str, Any] = {
        "frames": int(final_motion.get("frames", 0)),
        "fps": final_motion.get("fps", 30),
        "source_model": source_pmx.name,
        "target_model": target_pmx.name,
        "source_bones": len(source_pmx.bones),
        "target_bones": len(target_pmx.bones),
        "source_semantics": source_profile.get("stats", {}),
        "target_semantics": target_profile.get("stats", {}),
        "source_map_missing": list(source_profile.get("map_missing", [])),
        "target_map_missing": list(target_profile.get("map_missing", [])),
        "retarget": retarget_stats,
        "physics": physics_stats,
        "bone_frames": len(final_vmd_obj.bone_frames),
        "morph_frames": len(final_vmd_obj.morph_frames),
        "dropped_bones": list(final_vmd_obj.dropped_bones),
    }
    metadata_path = out / "run.json"
    metadata = {
        "tool": "mmd-retarget",
        "version": __version__,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "inputs": {
            "source_model": str(source_path),
            "motion": str(motion_path),
            "target_model": str(target_path),
        },
        "outputs": {
            "source_profile": str(source_profile_path),
            "target_profile": str(target_profile_path),
            "canonical": str(canonical_path),
            "retargeted": str(retargeted_path),
            "retargeted_vmd": str(retargeted_vmd_path),
            "final_canonical": str(final_canonical_path),
            "final_vmd": str(final_vmd_path),
        },
        "stats": stats,
    }
    metadata_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    say(f"完成：{final_vmd_path}")

    return PipelineResult(
        output_dir=out,
        source_profile=source_profile_path,
        target_profile=target_profile_path,
        canonical=canonical_path,
        retargeted=retargeted_path,
        retargeted_vmd=retargeted_vmd_path,
        final_canonical=final_canonical_path,
        final_vmd=final_vmd_path,
        metadata=metadata_path,
        stats=stats,
    )
