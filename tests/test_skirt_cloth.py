# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""skirt_cloth 的碰撞设置回归测试（纯 Python，不需要 bpy）。

bug 012：`--collision-distance` / `--self-collision` 被写到
`mod.settings.collision_settings`，这个属性不存在，getattr 返回 None 后
静默跳过，参数完全无效。这里用假对象锁住正确位置。
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load_tool():
    spec = importlib.util.spec_from_file_location(
        "skirt_cloth_tool", ROOT / "tools" / "skirt_cloth.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class _Collision:
    def __init__(self):
        self.distance_min = 0.015
        self.use_self_collision = False


class _Settings:
    pass


class _Modifier:
    """模拟真实 Blender 布局：collision_settings 在 modifier 上。"""

    def __init__(self, with_collision=True):
        self.settings = _Settings()
        if with_collision:
            self.collision_settings = _Collision()


def test_collision_settings_live_on_modifier():
    tool = _load_tool()
    mod = _Modifier()
    tool._apply_collision_settings(mod, 0.005, True)
    assert mod.collision_settings.distance_min == 0.005
    assert mod.collision_settings.use_self_collision is True


def test_collision_settings_fallback_on_settings():
    tool = _load_tool()
    mod = _Modifier(with_collision=False)
    mod.settings.collision_settings = _Collision()
    tool._apply_collision_settings(mod, 0.02, False)
    assert mod.settings.collision_settings.distance_min == 0.02


def test_collision_settings_missing_raises():
    tool = _load_tool()
    with pytest.raises(RuntimeError):
        tool._apply_collision_settings(_Modifier(with_collision=False), 0.01, False)


def test_anchor_islands_pins_top_of_unpinned_islands():
    tool = _load_tool()
    # 岛 A 已有 pin；岛 B/C 各 4 个顶点，z 从 0 到 3
    islands = [[0, 1, 2, 3], [4, 5, 6, 7], [8, 9, 10, 11]]
    zs = [3.0, 2.0, 1.0, 0.0] * 3
    pinned = {0}
    added, anchored = tool._anchor_islands(pinned, islands, zs)
    assert anchored == 2
    # 每个未锚岛只钉最高处（band = 3*0.08 = 0.24 → 只有 z=3.0）
    assert {4, 8} <= pinned
    assert 7 not in pinned and 11 not in pinned
    assert added == 2


def test_anchor_islands_keeps_fully_pinned_island_untouched():
    tool = _load_tool()
    islands = [[0, 1, 2, 3]]
    zs = [3.0, 2.0, 1.0, 0.0]
    pinned = {0, 1}
    added, anchored = tool._anchor_islands(pinned, islands, zs)
    assert (added, anchored) == (0, 0)
    assert pinned == {0, 1}


def test_self_distance_applied_when_enabled():
    tool = _load_tool()
    mod = _Modifier()
    tool._apply_collision_settings(mod, 0.005, True, 0.003)
    assert mod.collision_settings.use_self_collision is True
    assert mod.collision_settings.self_distance_min == 0.003


def test_self_distance_clamped():
    tool = _load_tool()
    mod = _Modifier()
    tool._apply_collision_settings(mod, 0.005, True, 0.0001)
    assert mod.collision_settings.self_distance_min == 0.001


class _Mat:
    def __init__(self, name):
        self.name = name


class _Slot:
    def __init__(self, name):
        self.material = _Mat(name)


class _Obj:
    def __init__(self, names):
        self.material_slots = [_Slot(n) for n in names]


def test_material_keyword_is_substring_by_default():
    tool = _load_tool()
    obj = _Obj(["裙", "裙内", "裙+", "体"])
    assert tool._skirt_material_indices(obj, ["裙"]) == {0, 1, 2}


def test_material_exact_match():
    tool = _load_tool()
    obj = _Obj(["裙", "裙内", "裙+", "体"])
    assert tool._skirt_material_indices(obj, ["裙"], exact=True) == {0}
