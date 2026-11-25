# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
from __future__ import annotations

import math

import pytest

from mmd_retarget.retarget import (
    contact_slide_stats,
    height_scale,
    retarget_motion,
)


def make_profiles(factor: float = 1.0):
    def prof(height: float, factor: float) -> dict:
        return {
            "model": "M",
            "map": {
                "root": "センター",
                "leftUpperLeg": "左足",
                "leftLowerLeg": "左ひざ",
                "leftFoot": "左足首",
                "leftFootIK": "左足ＩＫ",
            },
            "rest": {
                "センター": {"head": [0.0, 10.0 * factor, 0.0], "parent": None},
                "左足": {"head": [0.5 * factor, 5.0 * factor, 0.0], "parent": "センター"},
                "左ひざ": {"head": [1.0 * factor, 2.5 * factor, 0.0], "parent": "左足"},
                "左足首": {"head": [0.5 * factor, 0.0, 0.0], "parent": "左ひざ"},
                "左足ＩＫ": {"head": [0.5 * factor, 0.0, 0.0], "parent": "センター"},
            },
        }

    return prof(10, 1.0), prof(10 * factor, factor)


def make_canonical(contact_pos=(0.6, 0.0, 0.0), ik_keys=None) -> dict:
    if ik_keys is None:
        ik_keys = [[0, 0.0, 0.0, 0.0], [10, 0.2, 0.0, 0.0]]
    return {
        "schema": 1,
        "fps": 30,
        "frames": 11,
        "root": {"pos": [[0, 0.0, 0.0, 1.0]], "rot": []},
        "joints": {},
        "translations": {"leftFootIK": ik_keys},
        "extra": {},
        "extra_translations": {},
        "contacts": [
            {"start": 0, "end": 10, "effector": "leftFoot", "pos": list(contact_pos), "mean_slide": 0.5}
        ],
        "morphs": {},
        "meta": {},
    }


def test_height_scale():
    src, tgt = make_profiles(2.0)
    assert height_scale(src, tgt) == pytest.approx(2.0)


def test_scale_root_and_translations():
    src, tgt = make_profiles(2.0)
    out = retarget_motion(make_canonical(), src, tgt, config={"foot_lock": {"enabled": False}})
    assert out["root"]["pos"][0][1:] == pytest.approx([0.0, 0.0, 2.0])
    assert out["translations"]["leftFootIK"][0][1:] == pytest.approx([0.0, 0.0, 0.0])
    assert out["meta"]["retarget"]["scale"] == pytest.approx(2.0)


def test_foot_lock_is_constant_over_segment():
    src, tgt = make_profiles(1.0)
    out = retarget_motion(make_canonical(ik_keys=[[0, 0.0, 0.5, 0.0]]), src, tgt)
    keys = out["translations"]["leftFootIK"]
    in_segment = [k for k in keys if 0 <= k[0] <= 10]
    assert len(in_segment) == 11
    values = {tuple(round(v, 6) for v in k[1:]) for k in in_segment}
    assert len(values) == 1
    assert next(iter(values)) == pytest.approx((0.0, 0.5, 0.0))
    assert out["contacts"][0]["locked_chunks"][0][2] == pytest.approx([0.5, 0.5, 0.0])


def test_foot_lock_eliminates_slide():
    src, tgt = make_profiles(1.0)
    motion = make_canonical(ik_keys=[[0, 0.0, 0.0, 0.0], [10, 0.2, 0.0, 0.0]])
    before = contact_slide_stats(motion, src)
    out = retarget_motion(motion, src, tgt, config={"foot_lock": {"clamp_unreachable": True}})
    after = contact_slide_stats(out, tgt)
    assert before["mean_slide"] > 0.0
    assert after["mean_slide"] == pytest.approx(0.0, abs=1e-9)


def test_high_drift_segment_is_not_locked():
    """源脚在一个窗口内移动太多，说明是迈步，不应硬锁。"""
    src, tgt = make_profiles(1.0)
    motion = make_canonical(ik_keys=[[0, 0.0, 0.0, 0.0], [10, 5.0, 0.0, 0.0]])
    out = retarget_motion(motion, src, tgt)
    assert out["meta"]["retarget"]["locked"] == 0
    assert out["meta"]["retarget"]["skipped_drift"] == 1


def test_unreachable_contact_is_clamped():
    src, tgt = make_profiles(1.0)
    motion = make_canonical(contact_pos=(0.5, 0.0, 30.0), ik_keys=[[0, 0.0, 0.0, 30.0]])
    out = retarget_motion(
        motion, src, tgt, config={"foot_lock": {"clamp_unreachable": True}}
    )
    assert out["meta"]["retarget"]["clamped"] == 1
    locked = out["contacts"][0]["locked_chunks"][0][2]
    hip = tgt["rest"]["左足"]["head"]
    hip = (hip[0], hip[1], hip[2] + 1.0)  # root 的 z 位移
    leg_len = ((0.5 ** 2 + 2.5 ** 2) ** 0.5) * 2
    assert ((locked[0] - hip[0]) ** 2 + (locked[1] - hip[1]) ** 2 + (locked[2] - hip[2]) ** 2) ** 0.5 <= leg_len * 0.99


def test_missing_ik_is_skipped():
    src, tgt = make_profiles(1.0)
    tgt["map"].pop("leftFootIK")
    out = retarget_motion(make_canonical(), src, tgt)
    assert out["meta"]["retarget"]["skipped_no_ik"] == 1
    assert out["meta"]["retarget"]["locked"] == 0


def test_spine_chain_is_distributed():
    from mmd_retarget.canonical import qmul
    from mmd_retarget.retarget import retarget_rotations

    # 30° 绕 Z
    q = (0.0, 0.0, 0.2588190451, 0.9659258263)
    joints = {"spine": [[0, *q]]}
    target = {"map": {"spine": "上半身", "spine1": "上半身1", "spine2": "上半身2"}}
    out, split = retarget_rotations(joints, target)
    assert split == ["spine", "spine1", "spine2"]
    assert len(out["spine1"]) == 1
    # 每段 10°，复合回 30°
    total = (0.0, 0.0, 0.0, 1.0)
    for name in ("spine", "spine1", "spine2"):
        total = qmul(total, tuple(out[name][0][1:]))
    assert abs(total[2] - q[2]) < 1e-6 and abs(total[3] - q[3]) < 1e-6


def test_spine_split_only_extends_missing_tail():
    from mmd_retarget.retarget import retarget_rotations

    q1 = (0.0, 0.0, 0.1, 0.9949874)
    joints = {"spine": [[0, 0, 0, 0.2588, 0.9659]], "spine1": [[0, *q1]]}
    target = {"map": {"spine": "上半身", "spine1": "上半身1", "spine2": "上半身2"}}
    out, split = retarget_rotations(joints, target)
    assert out["spine"] == joints["spine"]  # 不拆已有完整前缀
    assert split == ["spine1", "spine2"]


def test_rotation_passthrough_without_target_chain():
    from mmd_retarget.retarget import retarget_rotations

    joints = {"leftUpperArm": [[0, 0.1, 0.2, 0.3, 0.9]]}
    out, split = retarget_rotations(joints, {"map": {"leftUpperArm": "左腕"}})
    assert out == joints and split == []


def test_smooth_series_limits_step():
    from mmd_retarget.retarget import smooth_series

    vals = [(0.0, 0.0, 0.0)] * 10 + [(1.0, 0.0, 0.0)] * 10
    out = smooth_series(vals, window=1, max_rate=0.2)
    max_step = max(((out[i][0] - out[i - 1][0]) ** 2) ** 0.5 for i in range(1, len(out)))
    assert max_step <= 0.2 + 1e-9
    # 首尾仍然收敛到原值
    assert out[0] == pytest.approx((0.0, 0.0, 0.0))
    assert out[-1] == pytest.approx((1.0, 0.0, 0.0))


def test_foot_lock_smoothing_handles_more_than_30_drops():
    """真实动作可能需要丢弃 30 个以上锁定窗口；不能有固定迭代上限。"""
    from mmd_retarget.retarget import smooth_foot_lock

    n = 80
    frames = n * 2
    contacts = [
        {
            "start": frame,
            "end": frame,
            "effector": "leftFoot",
            "locked_chunks": [
                [frame, frame, [0.0, 0.0, 0.0] if i % 2 == 0 else [0.2, 0.0, 0.0]]
            ],
        }
        for i, frame in enumerate(range(0, frames, 2))
    ]
    motion = {
        "frames": frames,
        "contacts": contacts,
        "translations": {
            "leftFootIK": [
                [0, 0.0, 0.0, 0.0],
                [frames - 1, 0.0, 0.0, 0.0],
            ]
        },
    }
    profile = {"map": {"leftFootIK": "左足ＩＫ"}, "rest": {"左足ＩＫ": {"head": [0, 0, 0]}}}
    stats = smooth_foot_lock(
        motion, profile, {"smoothing": {"window": 1, "max_rate_m_per_frame": 0.01}}
    )
    assert stats["dropped_smoothing"] > 30
    assert stats["unresolved_runs"] == 0
    assert stats["max_after"] <= stats["rate"] + 1e-9


def test_foot_lock_smoothing_reduces_jump():
    from mmd_retarget.retarget import smooth_foot_lock

    motion = {
        "frames": 41,
        "contacts": [
            {"start": 0, "end": 10, "effector": "leftFoot", "locked_chunks": [[0, 10, [0, 0, 0]]]},
            {"start": 11, "end": 30, "effector": "leftFoot", "locked_chunks": [[11, 30, [2, 0, 0]]]},
        ],
        "translations": {
            "leftFootIK": [
                [0, 0.0, 0.0, 0.0],
                [10, 0.0, 0.0, 0.0],
                [11, 2.0, 0.0, 0.0],
                [30, 2.0, 0.0, 0.0],
                [31, 0.0, 0.0, 0.0],
                [40, 0.0, 0.0, 0.0],
            ]
        },
    }
    profile = {"map": {"leftFootIK": "左足ＩＫ"}, "rest": {"左足ＩＫ": {"head": [0, 0, 0]}}}
    stats = smooth_foot_lock(motion, profile, {"smoothing": {"window": 1, "max_rate_m_per_frame": 0.01}})
    assert stats["series"] == 1
    assert stats["max_after"] < stats["max_before"]
    assert stats["max_after"] <= 0.13 + 1e-6


def test_qfrom_to_basic():
    from mmd_retarget.retarget import _qfrom_to
    from mmd_retarget.canonical import qrot

    q = _qfrom_to((1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    assert qrot(q, (1.0, 0.0, 0.0)) == pytest.approx((0.0, 1.0, 0.0), abs=1e-6)
    q180 = _qfrom_to((1.0, 0.0, 0.0), (-1.0, 0.0, 0.0))
    assert qrot(q180, (1.0, 0.0, 0.0)) == pytest.approx((-1.0, 0.0, 0.0), abs=1e-6)


def _arm_profiles():
    return {
        "map": {
            "root": "センター",
            "leftUpperArm": "腕",
            "leftLowerArm": "ひじ",
            "leftHand": "手",
        },
        "rest": {
            "センター": {"head": [0.0, 0.0, 0.0], "parent": None},
            "腕": {"head": [0.0, 0.0, 0.0], "parent": "センター"},
            "ひじ": {"head": [1.0, 0.0, 0.0], "parent": "腕"},
            "手": {"head": [2.0, 0.0, 0.0], "parent": "ひじ"},
        },
    }


def test_arm_ik_reaches_source_wrist():
    from mmd_retarget.canonical import forward_positions
    from mmd_retarget.retarget import retarget_arms

    profile = _arm_profiles()
    # 源上臂绕 Z 转 90°，手腕应到 (0,2,0)
    src = {
        "frames": 1,
        "joints": {"leftUpperArm": [[0, 0.0, 0.0, 0.7071068, 0.7071068]]},
        "translations": {},
        "root": {"pos": [], "rot": []},
    }
    out = {"frames": 1, "joints": {}, "translations": {}, "root": {"pos": [], "rot": []}}
    stats = retarget_arms(out, src, profile, profile, scale=1.0)
    assert stats["sides"] == 1
    wrist = forward_positions(
        profile, out["joints"], {}, {"pos": [], "rot": []}, 1, ["手"]
    )["手"][0]
    assert wrist == pytest.approx((0.0, 2.0, 0.0), abs=1e-3)

# ---------------------------------------------------------------- M1: clearance / twist

def _arm_profile(radius: float):
    rest = {
        "センター": {"head": [0.0, 10.0, 0.0], "parent": None},
        "上半身": {"head": [0.0, 10.0, 0.0], "tail": [0.0, 14.0, 0.0], "parent": "センター"},
        "肩.L": {"head": [0.0, 14.0, 0.0], "tail": [0.5, 14.0, 0.0], "parent": "上半身"},
        "腕.L": {"head": [0.5, 14.0, 0.0], "tail": [1.5, 14.0, 0.0], "parent": "肩.L"},
        "ひじ.L": {"head": [1.5, 14.0, 0.0], "tail": [2.5, 14.0, 0.0], "parent": "腕.L"},
        "手首.L": {"head": [2.5, 14.0, 0.0], "tail": [3.5, 14.0, 0.0], "parent": "ひじ.L"},
    }
    return {
        "model": "arm",
        "map": {
            "root": "センター",
            "leftUpperArm": "腕.L",
            "leftLowerArm": "ひじ.L",
            "leftHand": "手首.L",
        },
        "rest": rest,
        "colliders": [
            {
                "bone": "上半身",
                "semantic": "spine",
                "type": "capsule",
                "a": [3.0, 10.0, 0.0],
                "b": [3.0, 14.0, 0.0],
                "radius": radius,
            }
        ],
    }


def _empty_motion(frames: int = 1) -> dict:
    return {
        "schema": 1,
        "fps": 30,
        "frames": frames,
        "root": {"pos": [], "rot": []},
        "joints": {},
        "translations": {},
        "extra": {},
        "extra_translations": {},
        "contacts": [],
        "morphs": {},
        "meta": {},
    }


def test_clearance_pushes_wrist_out_of_torso():
    from mmd_retarget.retarget import retarget_arms

    # 源骨架的胶囊更细（手腕在体外），目标骨架更粗（手腕原本埋在体内），
    # 这样才不会被“源动作本来就是贴身”白名单跳过。
    source = _arm_profile(radius=0.2)
    target = _arm_profile(radius=1.0)
    motion = _empty_motion()
    src_motion = _empty_motion()

    stats = retarget_arms(
        motion, src_motion, source, target, scale=1.0,
        config={"arm_ik": {"clearance_m": 0.015, "max_push_m": 0.08, "iterations": 2}},
    )
    assert stats["clearance_pushed"] == 1
    assert stats["clearance_max_push_m"] > 0.0

    from mmd_retarget.canonical import forward_positions

    wrist = forward_positions(target, motion["joints"], {}, {}, 1, ["手首.L"])["手首.L"][0]
    # 胶囊轴在 x=3，半径 1.0；手腕应被推到 1.0 + clearance 之外（向 -x）
    clearance_units = 0.015 * (14.0 / 1.6)
    assert 3.0 - wrist[0] >= 1.0 + clearance_units - 1e-6


def test_twist_keeps_hand_position():
    import math

    from mmd_retarget.canonical import forward_positions
    from mmd_retarget.retarget import restore_twist

    rest = {
        "腕.L": {"head": [0.0, 14.0, 0.0], "tail": [1.0, 14.0, 0.0], "parent": None},
        "腕捩.L": {"head": [1.0, 14.0, 0.0], "tail": [2.0, 14.0, 0.0], "parent": "腕.L"},
        "ひじ.L": {"head": [2.0, 14.0, 0.0], "tail": [3.0, 14.0, 0.0], "parent": "腕捩.L"},
        "手首.L": {"head": [3.0, 14.0, 0.0], "tail": [3.5, 14.0, 0.0], "parent": "ひじ.L"},
    }
    profile = {
        "model": "twist",
        "map": {
            "leftUpperArm": "腕.L",
            "leftUpperArmTwist": "腕捩.L",
            "leftLowerArm": "ひじ.L",
            "leftHand": "手首.L",
        },
        "rest": rest,
    }
    angle = math.radians(30.0)
    s, c = math.sin(angle / 2), math.cos(angle / 2)
    source_motion = _empty_motion()
    source_motion["joints"] = {"leftUpperArmTwist": [[0, s, 0.0, 0.0, c]]}
    motion = _empty_motion()

    before = forward_positions(profile, motion["joints"], {}, {}, 1, ["手首.L"])["手首.L"][0]
    stats = restore_twist(motion, source_motion, profile, profile, factor=0.5)
    after = forward_positions(profile, motion["joints"], {}, {}, 1, ["手首.L"])["手首.L"][0]

    assert stats["bones"] == 1
    assert stats["mean_abs_deg"] == pytest.approx(15.0, abs=1e-6)
    assert sum((after[i] - before[i]) ** 2 for i in range(3)) ** 0.5 < 1e-9


def test_pelvic_shift_is_reported_for_unreachable_contact():
    src, tgt = make_profiles(1.0)
    motion = make_canonical(contact_pos=(0.5, 0.0, 30.0), ik_keys=[[0, 0.0, 0.0, 30.0]])
    out = retarget_motion(motion, src, tgt)
    stats = out["meta"]["retarget"]
    assert stats["skipped_reach"] == 1
    assert stats["pelvic_shift_frames"] == 1
    assert stats["pelvic_shift_max_m"] > 0.0


def test_pelvic_compensation_moves_root_and_locks():
    from mmd_retarget.canonical import forward_positions

    src, tgt = make_profiles(1.0)
    # 脚只比腿长多 1 个单位：默认 8cm 上限内，应自动补
    motion = make_canonical(contact_pos=(0.5, 0.0, 2.5), ik_keys=[[0, 0.0, 0.0, 2.5]])
    out = retarget_motion(motion, src, tgt)
    stats = out["meta"]["retarget"]
    assert stats["pelvic_applied"] == 1
    assert stats["skipped_reach"] == 0
    assert stats["pelvic_max_shift_m"] > 0.0
    # root 必须真的动了
    assert out["root"]["pos"]
    hip = tgt["map"]["leftUpperLeg"]
    foot = tgt["map"]["leftFootIK"]
    pos = forward_positions(
        tgt, out["joints"], out["translations"], out["root"], out["frames"], [hip, foot]
    )
    for f in range(out["frames"]):
        assert math.dist(pos[hip][f], pos[foot][f]) <= 5.1 * 1.0 + 1e-3


def test_pelvic_compensation_can_be_disabled():
    src, tgt = make_profiles(1.0)
    motion = make_canonical(contact_pos=(0.5, 0.0, 2.5), ik_keys=[[0, 0.0, 0.0, 2.5]])
    out = retarget_motion(
        motion, src, tgt,
        config={"foot_lock": {"pelvic_compensation": {"mode": "suggest"}}},
    )
    stats = out["meta"]["retarget"]
    assert stats["pelvic_applied"] == 0
    assert stats["skipped_reach"] == 1


def test_two_bone_length_invariants():
    """Bug 001 的直接回归：任意目标/极向量下 |E-S|=L1、|T-E|=L2。"""
    from mmd_retarget.retarget import _solve_two_bone

    S = (0.0, 0.0, 0.0)
    cases = [
        ((2.0, 0.0, 0.0), (0.0, 1.0, 0.0)),    # 伸直
        ((2.0, 0.0, 0.0), (2.0, 0.0, 0.0)),    # 伸直 + 极向量共线
        ((1.5, 0.0, 0.0), (1.5, 0.0, 0.0)),    # 共线
        ((0.0, 0.0, 2.0), (0.0, 0.0, 0.0)),    # 零极向量
        ((1.0, 1.0, 1.0), (1.0, 2.0, 0.0)),    # 一般情况
    ]
    for T, pole in cases:
        T2, E = _solve_two_bone(S, T, 1.0, 1.0, pole)
        assert math.dist(S, E) == pytest.approx(1.0, abs=1e-6)
        assert math.dist(T2, E) == pytest.approx(1.0, abs=1e-6)
