# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""MMD Retarget Tools — Blender 侧的一键重定向入口。

面板只做三件事：
1. 收集源 PMX / 动作 VMD / 目标 PMX / 输出目录；
2. 调用纯 Python 的 ``mmd_retarget.pipeline``；
3. 在独立 Blender 进程里跑穿模验证，避免重置当前场景。
"""
from __future__ import annotations

import json
import traceback
from pathlib import Path

import bpy

from . import runner

bl_info = {
    "name": "MMD Retarget Tools",
    "author": "Fairy0019",
    "version": (0, 1, 0),
    "blender": (4, 2, 0),
    "location": "View3D > Sidebar > MMD Retarget",
    "description": "One-click MMD retarget, hair physics and clipping report",
    "category": "Animation",
}

LOG_NAME = "MMD Retarget Log"


def _settings(context) -> "MMDRetargetSettings":
    return context.scene.mmd_retarget


def _path(value: str) -> Path:
    return Path(bpy.path.abspath(value)).expanduser()


def _output_dir(settings) -> Path:
    return _path(settings.output_dir or "//mmd_retarget_out/")


def _write_log(lines: list[str]) -> None:
    text = bpy.data.texts.get(LOG_NAME)
    if text is None:
        text = bpy.data.texts.new(LOG_NAME)
    text.clear()
    text.write("\n".join(lines) + "\n")


def _set_status(settings, message: str) -> None:
    settings.status = message


def _report_summary(csv_path: Path) -> str:
    from mmd_retarget.validate import read_csv, summarize

    rows = read_csv(csv_path)
    stats = summarize(rows)
    high = stats["by_severity"].get("high", 0)
    has_visibility = any(row.get("visible") in {"yes", "no"} for row in rows)
    if has_visibility:
        visible_high = sum(
            1
            for row in rows
            if row.get("severity") == "high" and row.get("visible") == "yes"
        )
        visible_text = str(visible_high)
    else:
        visible_text = "—（未开可见性）"
    return (
        f"{stats['records']} 条 / high {high} / visible high {visible_text} / "
        f"max {stats['max_depth_mm']:.1f} mm"
    )


class MMDRetargetSettings(bpy.types.PropertyGroup):
    source_pmx: bpy.props.StringProperty(
        name="源模型 PMX", subtype="FILE_PATH", description="动作原本的骨架/模型"
    )
    motion_vmd: bpy.props.StringProperty(
        name="动作 VMD", subtype="FILE_PATH", description="要重定向的 VMD"
    )
    target_pmx: bpy.props.StringProperty(
        name="目标模型 PMX", subtype="FILE_PATH", description="要套动作的模型"
    )
    output_dir: bpy.props.StringProperty(
        name="输出目录", subtype="DIR_PATH", default="//mmd_retarget_out/"
    )
    retarget_config: bpy.props.StringProperty(
        name="重定向配置", subtype="FILE_PATH", description="留空使用 configs/retarget.json"
    )
    physics_config: bpy.props.StringProperty(
        name="物理配置", subtype="FILE_PATH", description="留空使用 configs/physics.json"
    )
    morph_map: bpy.props.StringProperty(
        name="Morph 映射", subtype="FILE_PATH", description="可选 JSON：源表情名 → 目标表情名"
    )
    run_physics: bpy.props.BoolProperty(name="烘焙头发物理", default=True)
    auto_import: bpy.props.BoolProperty(name="完成后导入结果", default=False)

    validate_step: bpy.props.IntProperty(name="验证步长", default=20, min=1, max=1000)
    validate_start: bpy.props.IntProperty(name="起始帧", default=0, min=0)
    validate_end: bpy.props.IntProperty(name="结束帧（0=自动）", default=0, min=0)
    validate_visibility: bpy.props.BoolProperty(name="可见性检查", default=False)
    validate_camera: bpy.props.StringProperty(name="相机名", default="")

    status: bpy.props.StringProperty(name="状态", default="就绪")
    summary: bpy.props.StringProperty(name="摘要", default="")
    last_vmd: bpy.props.StringProperty(name="最近输出 VMD", default="")
    last_report: bpy.props.StringProperty(name="最近报告", default="")


class MMD_RETARGET_OT_run_pipeline(bpy.types.Operator):
    bl_idname = "mmd_retarget.run_pipeline"
    bl_label = "运行重定向管线"
    bl_description = "生成 profile / canonical，重定向，烘焙头发，写出最终 VMD"
    bl_options = {"REGISTER"}

    def execute(self, context):
        settings = _settings(context)
        logs: list[str] = []

        def progress(message: str) -> None:
            logs.append(message)
            print(f"[mmd-retarget] {message}")

        try:
            if not settings.source_pmx:
                raise ValueError("请选择源模型 PMX")
            if not settings.motion_vmd:
                raise ValueError("请选择动作 VMD")
            if not settings.target_pmx:
                raise ValueError("请选择目标模型 PMX")
            out = _output_dir(settings)
            out.mkdir(parents=True, exist_ok=True)
            defaults = runner.default_config_paths()
            retarget_config = settings.retarget_config or defaults["retarget"]
            physics_config = settings.physics_config or defaults["physics"]
            _set_status(settings, "运行中…")
            result = runner.run_pipeline(
                str(_path(settings.source_pmx)),
                str(_path(settings.motion_vmd)),
                str(_path(settings.target_pmx)),
                str(out),
                retarget_config=retarget_config,
                physics_config=physics_config,
                morph_map=settings.morph_map,
                run_physics=settings.run_physics,
                progress=progress,
            )
        except Exception as exc:
            logs.append(f"ERROR: {exc}")
            logs.append(traceback.format_exc())
            _write_log(logs)
            _set_status(settings, f"失败：{exc}")
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}

        settings.last_vmd = str(result.final_vmd)
        settings.last_report = ""
        frames = result.stats.get("frames", 0)
        sem = result.stats.get("target_semantics", {})
        missing = result.stats.get("target_map_missing", [])
        summary = (
            f"语义映射 {sem.get('mapped', '?')}/{sem.get('semantics', '?')}"
            f"（{sem.get('map_coverage', 0) * 100:.1f}%）"
        )
        if missing:
            summary += f"，缺 {len(missing)}: {', '.join(missing[:6])}"
        settings.summary = summary
        _set_status(settings, f"完成：{result.final_vmd.name}（{frames} 帧）")
        logs.append(summary)
        logs.append(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        _write_log(logs)
        self.report({"INFO"}, f"完成：{result.final_vmd}")
        if settings.auto_import:
            return bpy.ops.mmd_retarget.import_result()
        return {"FINISHED"}


class MMD_RETARGET_OT_validate_result(bpy.types.Operator):
    bl_idname = "mmd_retarget.validate_result"
    bl_label = "验证结果（独立进程）"
    bl_description = "用目标 PMX + 最终 VMD 在独立 Blender 进程里跑穿模报告，不重置当前场景"
    bl_options = {"REGISTER"}

    def execute(self, context):
        settings = _settings(context)
        logs: list[str] = []
        try:
            if not settings.target_pmx:
                raise ValueError("请选择目标模型 PMX")
            motion = settings.last_vmd
            if not motion:
                motion = str(_output_dir(settings) / "final.vmd")
            if not Path(motion).is_file():
                raise FileNotFoundError(f"找不到最终 VMD：{motion}")
            out = _output_dir(settings)
            out.mkdir(parents=True, exist_ok=True)
            csv_path = out / "report.csv"
            json_path = out / "report.json"
            end = settings.validate_end or None
            logs.append(f"验证：{Path(motion).name} @ step={settings.validate_step}")
            _set_status(settings, "验证中…")
            code, output = runner.run_validation_subprocess(
                bpy.app.binary_path,
                target_model=str(_path(settings.target_pmx)),
                motion=motion,
                out_csv=str(csv_path),
                out_json=str(json_path),
                step=settings.validate_step,
                start=settings.validate_start,
                end=end,
                visibility=settings.validate_visibility,
                camera=settings.validate_camera,
                timeout=3600,
            )
            logs.extend(output.splitlines())
            _write_log(logs)
            if code != 0:
                _set_status(settings, f"验证失败（exit {code}），见日志")
                self.report({"ERROR"}, f"验证失败：exit {code}")
                return {"CANCELLED"}
            settings.last_report = str(csv_path)
            settings.summary = _report_summary(csv_path)
            _set_status(settings, f"验证完成：{csv_path.name}")
            self.report({"INFO"}, f"验证完成：{csv_path}")
            return {"FINISHED"}
        except Exception as exc:
            logs.append(f"ERROR: {exc}")
            logs.append(traceback.format_exc())
            _write_log(logs)
            _set_status(settings, f"验证失败：{exc}")
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class MMD_RETARGET_OT_validate_current(bpy.types.Operator):
    bl_idname = "mmd_retarget.validate_current"
    bl_label = "验证当前场景"
    bl_description = "对当前已导入的模型/动作做穿模检测；不会重置场景"
    bl_options = {"REGISTER"}

    def execute(self, context):
        settings = _settings(context)
        logs: list[str] = []
        try:
            from mmd_retarget.validate import summarize
            from mmd_retarget.validate_blender import run_validation

            out = _output_dir(settings)
            out.mkdir(parents=True, exist_ok=True)
            csv_path = out / "report_current.csv"
            end = settings.validate_end or None
            records = run_validation(
                model_path=None,
                motion_path=None,
                out_csv=str(csv_path),
                step=settings.validate_step,
                start=settings.validate_start,
                end=end,
                visibility=settings.validate_visibility,
                camera=settings.validate_camera or None,
            )
            stats = summarize(records)
            logs.append(
                f"records={stats['records']} frames={stats['frames']} "
                f"severity={stats['by_severity']} max={stats['max_depth_mm']:.2f}mm"
            )
            _write_log(logs)
            settings.last_report = str(csv_path)
            settings.summary = _report_summary(csv_path)
            _set_status(
                settings,
                f"当前场景验证完成：{stats['records']} 条 / "
                f"max {stats['max_depth_mm']:.2f} mm",
            )
            self.report({"INFO"}, f"验证完成：{csv_path}")
            return {"FINISHED"}
        except Exception as exc:
            logs.append(f"ERROR: {exc}")
            logs.append(traceback.format_exc())
            _write_log(logs)
            _set_status(settings, f"当前场景验证失败：{exc}")
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class MMD_RETARGET_OT_import_result(bpy.types.Operator):
    bl_idname = "mmd_retarget.import_result"
    bl_label = "导入结果到当前场景"
    bl_description = "导入目标 PMX 和最终 VMD（会追加对象，不会清空场景）"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        settings = _settings(context)
        try:
            if not settings.target_pmx:
                raise ValueError("请选择目标模型 PMX")
            motion = settings.last_vmd or str(_output_dir(settings) / "final.vmd")
            if not Path(motion).is_file():
                raise FileNotFoundError(f"找不到最终 VMD：{motion}")
            bpy.ops.preferences.addon_enable(module="bl_ext.user_default.mmd_tools")
            bpy.ops.object.select_all(action="DESELECT")
            bpy.ops.mmd_tools.import_model(
                filepath=str(_path(settings.target_pmx)),
                scale=1.0,
                types={"MESH", "ARMATURE"},
                clean_model=True,
                rename_bones=False,
            )
            roots = [
                obj
                for obj in bpy.data.objects
                if getattr(obj, "mmd_type", "") == "ROOT"
            ]
            if roots:
                root = roots[-1]
                root.select_set(True)
                context.view_layer.objects.active = root
            context.scene.frame_set(0)
            bpy.ops.mmd_tools.import_vmd(
                filepath=motion,
                scale=1.0,
                margin=0,
                update_scene_settings=True,
            )
            _set_status(settings, f"已导入：{Path(motion).name}")
            self.report({"INFO"}, f"已导入：{motion}")
            return {"FINISHED"}
        except Exception as exc:
            traceback.print_exc()
            _set_status(settings, f"导入失败：{exc}")
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}


class MMD_RETARGET_PT_main(bpy.types.Panel):
    bl_label = "MMD Retarget"
    bl_idname = "MMD_RETARGET_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "MMD Retarget"

    def draw(self, context):
        layout = self.layout
        settings = _settings(context)
        defaults = runner.default_config_paths()

        if not runner.core_available():
            layout.label(text="mmd_retarget 包不可用", icon="ERROR")
            layout.label(text="请确认扩展目录里有 mmd_retarget/ 或仓库 src/")
            return

        col = layout.column(align=True)
        col.label(text="输入")
        col.prop(settings, "source_pmx")
        col.prop(settings, "motion_vmd")
        col.prop(settings, "target_pmx")
        col.prop(settings, "output_dir")

        col = layout.column(align=True)
        col.label(text="配置（留空用默认）")
        col.prop(settings, "retarget_config")
        col.prop(settings, "physics_config")
        col.prop(settings, "morph_map")
        col.prop(settings, "run_physics")
        col.prop(settings, "auto_import")
        if defaults["retarget"]:
            col.label(text=f"默认重定向：{Path(defaults['retarget']).name}")
        if defaults["physics"]:
            col.label(text=f"默认物理：{Path(defaults['physics']).name}")

        layout.operator("mmd_retarget.run_pipeline", icon="PLAY")
        layout.separator()

        box = layout.box()
        box.label(text="穿模验证")
        row = box.row(align=True)
        row.prop(settings, "validate_step")
        row.prop(settings, "validate_start")
        row.prop(settings, "validate_end")
        box.prop(settings, "validate_visibility")
        if settings.validate_visibility:
            box.prop(settings, "validate_camera")
        box.operator("mmd_retarget.validate_result", icon="CHECKMARK")
        box.operator("mmd_retarget.validate_current", icon="VIEWZOOM")
        layout.operator("mmd_retarget.import_result", icon="IMPORT")
        layout.separator()

        box = layout.box()
        box.label(text="状态", icon="INFO")
        box.label(text=settings.status)
        if settings.summary:
            box.label(text=settings.summary)
        if settings.last_report:
            box.label(text=f"报告：{Path(settings.last_report).name}")

        if bpy.data.texts.get(LOG_NAME):
            layout.operator("mmd_retarget.show_log", icon="TEXT")


class MMD_RETARGET_OT_show_log(bpy.types.Operator):
    bl_idname = "mmd_retarget.show_log"
    bl_label = "显示日志"
    bl_description = "把最近一次运行日志打印到控制台，并尝试切到文本编辑器"
    bl_options = {"REGISTER"}

    def execute(self, context):
        text = bpy.data.texts.get(LOG_NAME)
        if text is None:
            self.report({"WARNING"}, "还没有日志")
            return {"CANCELLED"}
        print(text.as_string())
        for area in context.screen.areas:
            if area.type == "TEXT_EDITOR":
                area.spaces.active.text = text
                break
        self.report({"INFO"}, f"已显示：{LOG_NAME}")
        return {"FINISHED"}


CLASSES = (
    MMDRetargetSettings,
    MMD_RETARGET_OT_run_pipeline,
    MMD_RETARGET_OT_validate_result,
    MMD_RETARGET_OT_validate_current,
    MMD_RETARGET_OT_import_result,
    MMD_RETARGET_PT_main,
    MMD_RETARGET_OT_show_log,
)


def register() -> None:
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.mmd_retarget = bpy.props.PointerProperty(type=MMDRetargetSettings)
    print("[mmd-retarget] Blender add-on registered")


def unregister() -> None:
    if hasattr(bpy.types.Scene, "mmd_retarget"):
        del bpy.types.Scene.mmd_retarget
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    print("[mmd-retarget] Blender add-on unregistered")


if __name__ == "__main__":
    register()
