# -*- coding: utf-8 -*-
# SPDX-License-Identifier: GPL-3.0-or-later
"""C4-B：裙摆布料代理 → 烘焙回 Q 骨。

为什么这样做
------------
骨链 PBD 只能让骨点躲开腿，裙片网格仍会被顶穿（报告 17/19）。布料能给出
真正的“壳”，但直接把布料网格作为成品会打断 VMD 管线。所以这里：

1. 复制裙片面 → `SkirtCloth` 代理；
2. 腰部 pin 到身体，身体用低模碰撞代理；
3. 跑 Blender Cloth 并烘焙 cache；
4. **两遍采样**：先把每帧每根 Q 骨的顶点质心读出来（此时 Q 骨还是 identity，
   避免布料被骨骼二次变换），再解算 Q 骨旋转并写入 Action；
5. 保存 .blend，原来的网格/材质/权重不变，Q 骨驱动裙摆。

用法::

    blender -b scene.blend --python tools/skirt_cloth.py -- \
      --out scene_cloth.blend --start 1 --end 300

    # 结构实验：碰撞间距 / pin 顶部 / 自碰撞 / 只保留下半身碰撞
    blender -b scene.blend --python tools/skirt_cloth.py -- \
      --out scene_cloth.blend --start 1 --end 300 \
      --collision-distance 0.015 --pin-top-ratio 0.2 --self-collision

    # 只搭场景不烘（检查 pin/碰撞设置）
    blender -b scene.blend --python tools/skirt_cloth.py -- \
      --out scene_cloth.blend --dry-run

注意：布料质量/耗时随 `--quality` 与帧数增长；先跑 300 帧确认稳定。
"""
from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path


def _args() -> argparse.Namespace:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", default=None, help="open this .blend first")
    ap.add_argument("--out", required=True, help="save the result .blend")
    ap.add_argument("--materials", default="裙,裙内", help="skirt material keywords")
    ap.add_argument(
        "--material-exact", action="store_true",
        help="match material names exactly instead of substring",
    )
    ap.add_argument("--bones", default="Q_", help="skirt bone prefix")
    ap.add_argument("--start", type=int, default=None, help="first frame (Blender frame)")
    ap.add_argument("--end", type=int, default=None, help="last frame (Blender frame)")
    ap.add_argument("--quality", type=int, default=6, help="cloth quality (3-10)")
    ap.add_argument("--mass", type=float, default=0.2)
    ap.add_argument("--bending", type=float, default=1.0)
    ap.add_argument(
        "--stiffness", type=float, default=15.0,
        help="tension/compression/shear stiffness (default 15, Blender default)",
    )
    ap.add_argument("--collision-distance", type=float, default=0.005)
    ap.add_argument("--proxy-ratio", type=float, default=0.12, help="body collision decimate ratio")
    ap.add_argument(
        "--collision-mode", choices=["full", "lower"], default="full",
        help="full body proxy, or lower body only (waist down; faster, ignores arms)",
    )
    ap.add_argument("--pin-weight", type=float, default=0.05, help="min Q_0 weight to pin")
    ap.add_argument(
        "--pin-top-ratio", type=float, default=0.0,
        help="also pin this top fraction of skirt height (0..0.5)",
    )
    ap.add_argument("--self-collision", action="store_true", help="enable cloth self collision")
    ap.add_argument(
        "--self-distance", type=float, default=0.015,
        help="self-collision distance (default 0.015)",
    )
    ap.add_argument(
        "--collision-thickness", type=float, default=0.01,
        help="collision proxy shell thickness (default 0.01)",
    )
    ap.add_argument(
        "--no-collision", action="store_true",
        help="debug: skip the body collision proxy",
    )
    ap.add_argument("--max-angle-deg", type=float, default=12.0, help="per-frame bone clamp")
    ap.add_argument(
        "--segment", type=int, default=0,
        help="frames per segment (0 = single pass); resets cloth each segment to stop drift",
    )
    ap.add_argument(
        "--segment-blend", type=int, default=8,
        help="crossfade frames at each segment start",
    )
    ap.add_argument("--dry-run", action="store_true", help="setup only, no bake/save")
    ap.add_argument(
        "--friction", type=float, default=5.0,
        help="cloth friction against the collision proxy (default 5.0)",
    )
    ap.add_argument(
        "--fidelity", action="store_true",
        help="after baking, report centroid error vs simulated cloth (mm)",
    )
    return ap.parse_args(argv)


def _dist(a, b) -> float:
    return math.sqrt(sum((a[i] - b[i]) ** 2 for i in range(3)))


def _q_from_to(a, b):
    def norm(v):
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return (v[0] / n, v[1] / n, v[2] / n)

    a, b = norm(a), norm(b)
    d = sum(x * y for x, y in zip(a, b))
    if d > 0.999999:
        return (0.0, 0.0, 0.0, 1.0)
    if d < -0.999999:
        ref = (0.0, 1.0, 0.0) if abs(a[1]) < 0.9 else (0.0, 0.0, 1.0)
        axis = (
            a[1] * ref[2] - a[2] * ref[1],
            a[2] * ref[0] - a[0] * ref[2],
            a[0] * ref[1] - a[1] * ref[0],
        )
        axis = norm(axis)
        return (axis[0], axis[1], axis[2], 0.0)
    axis = (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )
    q = (axis[0], axis[1], axis[2], 1.0 + d)
    n = math.sqrt(sum(v * v for v in q)) or 1.0
    return (q[0] / n, q[1] / n, q[2] / n, q[3] / n)


def _q_mul(a, b):
    ax, ay, az, aw = a
    bx, by, bz, bw = b
    return (
        aw * bx + ax * bw + ay * bz - az * by,
        aw * by - ax * bz + ay * bw + az * bx,
        aw * bz + ax * by - ay * bx + az * bw,
        aw * bw - ax * bx - ay * by - az * bz,
    )


def _q_angle(a, b) -> float:
    d = abs(sum(x * y for x, y in zip(a, b)))
    return 2.0 * math.acos(max(-1.0, min(1.0, d)))


def _q_slerp(a, b, t):
    d = sum(x * y for x, y in zip(a, b))
    if d < 0:
        b = tuple(-v for v in b)
        d = -d
    if d > 0.9995:
        q = tuple(a[i] + (b[i] - a[i]) * t for i in range(4))
        n = math.sqrt(sum(v * v for v in q)) or 1.0
        return tuple(v / n for v in q)
    theta = math.acos(max(-1.0, min(1.0, d)))
    s = math.sin(theta) or 1e-9
    wa = math.sin((1 - t) * theta) / s
    wb = math.sin(t * theta) / s
    return tuple(a[i] * wa + b[i] * wb for i in range(4))


def _skirt_material_indices(obj, keywords, exact: bool = False) -> set[int]:
    idx = set()
    for i, slot in enumerate(obj.material_slots):
        if not slot.material:
            continue
        name = slot.material.name
        if exact:
            if name in keywords:
                idx.add(i)
        elif any(k in name for k in keywords):
            idx.add(i)
    return idx


def _make_proxy(src, name: str, mat_idx: set[int]):
    import bpy
    import bmesh

    proxy = src.copy()
    proxy.data = src.data.copy()
    proxy.name = name
    proxy.data.name = name + "_mesh"
    for col in src.users_collection:
        col.objects.link(proxy)

    bm = bmesh.new()
    bm.from_mesh(proxy.data)
    bm.faces.ensure_lookup_table()
    doomed = [f for f in bm.faces if f.material_index not in mat_idx]
    if doomed:
        bmesh.ops.delete(bm, geom=doomed, context="FACES")
    # MMD 网格按法线/UV 拆点：不焊接的话布料是一堆互不相连的三角形，
    # 没有弹簧约束，2 秒内就会被重力拉散（包围盒 0.33 → 8.2 单位）。
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5)
    bm.to_mesh(proxy.data)
    bm.free()
    proxy.data.update()
    print(f"[cloth] proxy welded: {len(proxy.data.vertices)} verts")
    return proxy


def _anchor_islands(pinned, islands, zs, ratio: float = 0.08):
    """给没有任何 pin 的连通岛钉住顶部 ``ratio`` 高度。

    返回 (新增 pin 数, 被补锚的岛数)。多片裙里 Q_0 可能只覆盖主片，
    其余裙片若没有 pin 会整片自由落体（bug 013）。
    """
    added = 0
    anchored = 0
    for comp in islands:
        if any(i in pinned for i in comp):
            continue
        anchored += 1
        zmax = max(zs[i] for i in comp)
        zmin = min(zs[i] for i in comp)
        band = (zmax - zmin) * ratio + 1e-6
        for i in comp:
            if zs[i] >= zmax - band:
                pinned.add(i)
                added += 1
    return added, anchored


def _pin_group(
    proxy,
    arm,
    prefix: str,
    min_weight: float = 0.05,
    top_ratio: float = 0.0,
) -> str:
    """腰部 pin：Q_0_* 权重，可选再加裙片顶部比例。"""
    import bpy

    group = proxy.vertex_groups.new(name="cloth_pin")
    names = {g.index: g.name for g in proxy.vertex_groups}
    pinned: set[int] = set()
    for v in proxy.data.vertices:
        if any(
            names.get(g.group, "").startswith(prefix + "0_") and g.weight > min_weight
            for g in v.groups
        ):
            pinned.add(v.index)
    q0_count = len(pinned)

    if top_ratio > 0:
        zs = [(proxy.matrix_world @ v.co).z for v in proxy.data.vertices]
        if zs:
            top = max(zs)
            floor = top - (top - min(zs)) * min(0.5, top_ratio)
            for v in proxy.data.vertices:
                if (proxy.matrix_world @ v.co).z >= floor:
                    pinned.add(v.index)

    # 没有 Q_0 权重时退回顶部 12%
    if not pinned:
        zs = [(proxy.matrix_world @ v.co).z for v in proxy.data.vertices]
        if zs:
            top = max(zs)
            floor = top - (top - min(zs)) * 0.12
            for v in proxy.data.vertices:
                if (proxy.matrix_world @ v.co).z >= floor:
                    pinned.add(v.index)

    # 多片裙：Q_0 只覆盖主片，其余裙片没有 pin，会整片自由落体。
    # 每个连通岛若一个 pin 都没有，就钉住它自己的顶部 8%。
    import bmesh

    bm = bmesh.new()
    bm.from_mesh(proxy.data)
    bm.verts.ensure_lookup_table()
    seen: set[int] = set()
    islands: list[list[int]] = []
    for v in bm.verts:
        if v.index in seen:
            continue
        stack = [v.index]
        seen.add(v.index)
        comp: list[int] = []
        while stack:
            i = stack.pop()
            comp.append(i)
            for e in bm.verts[i].link_edges:
                j = e.other_vert(bm.verts[i]).index
                if j not in seen:
                    seen.add(j)
                    stack.append(j)
        islands.append(comp)
    bm.free()

    zs_world = [(proxy.matrix_world @ v.co).z for v in proxy.data.vertices]
    extra, anchored = _anchor_islands(pinned, islands, zs_world)
    if anchored:
        print(f"[cloth] pinned {extra} verts on {anchored}/{len(islands)} islands")

    for vi in pinned:
        group.add([vi], 1.0, "REPLACE")
    print(
        f"[cloth] pin vertices: {len(pinned)}/{len(proxy.data.vertices)}"
        f" (Q_0 {q0_count}, top {top_ratio:.2f})"
    )
    return group.name


def _apply_collision_settings(
    mod, distance: float, self_collision: bool, self_distance: float = 0.015
) -> None:
    """把碰撞间距写到 ClothModifier.collision_settings。

    注意：这个结构挂在 **modifier** 上，不在 `mod.settings`（ClothSettings）
    上。旧代码从 settings 上 getattr 取不到，返回 None 后静默跳过，导致
    `--collision-distance` 从 0.005 到 0.05 结果逐位相同（bug 012）。
    这里取不到就直接报错，不再静默。
    """
    cs = getattr(mod, "collision_settings", None)
    if cs is None:
        cs = getattr(getattr(mod, "settings", None), "collision_settings", None)
    if cs is None:
        raise RuntimeError("cloth modifier has no collision_settings")
    cs.distance_min = distance
    cs.use_self_collision = self_collision
    if self_collision:
        cs.self_distance_min = max(0.001, min(0.1, self_distance))
    sd = getattr(cs, "self_distance_min", 0.0)
    print(
        f"[cloth] collision distance {cs.distance_min:.4f}, "
        f"self={bool(cs.use_self_collision)} "
        f"self_dist={sd:.4f}"
    )


def _setup_cloth(proxy, pin_group: str, args, start: int, end: int):
    mod = proxy.modifiers.new("Cloth", "CLOTH")
    s = mod.settings
    for attr, value in (
        ("quality", args.quality),
        ("mass", args.mass),
        ("bending_stiffness", args.bending),
        ("tension_stiffness", args.stiffness),
        ("compression_stiffness", args.stiffness),
        ("shear_stiffness", args.stiffness),
        ("vertex_group_mass", pin_group),
        ("pin_stiffness", 1.0),
    ):
        try:
            setattr(s, attr, value)
        except Exception as exc:
            print(f"[cloth] warn: {attr} -> {exc}")
    _apply_collision_settings(
        mod, args.collision_distance, args.self_collision, args.self_distance
    )
    # modifiers.new() 默认追加在末尾，即 Armature 之后，保持不动
    # 布料 cache 范围要显式设，否则 bake_all 会按场景默认范围（可能是全片）跑。
    try:
        pc = mod.point_cache
        pc.frame_start = start
        pc.frame_end = end
        print(f"[cloth] cache range {pc.frame_start}..{pc.frame_end}")
    except Exception as exc:
        print(f"[cloth] warn cache: {exc}")
    return mod


def _collision_proxy(
    body,
    ratio: float,
    exclude_materials: set[int] | None = None,
    z_max: float | None = None,
    friction: float = 5.0,
    thickness: float = 0.01,
):
    import bmesh

    proxy = body.copy()
    proxy.data = body.data.copy()
    proxy.name = "BodyCollision"
    for col in body.users_collection:
        col.objects.link(proxy)
    # 碰撞体不能包含裙子自身：否则布料在和自己的一份静态拷贝打架，
    # 会被顶回腰部/塌成一团（300 帧 quality 3 的首轮失败原因）。
    # z_max 用于只保留腰部以下：减少碰撞面，也避免手臂/头发把裙摆顶开。
    if exclude_materials or z_max is not None:
        bm = bmesh.new()
        bm.from_mesh(proxy.data)
        bm.faces.ensure_lookup_table()
        doomed = set()
        for f in bm.faces:
            if exclude_materials and f.material_index in exclude_materials:
                doomed.add(f)
            elif z_max is not None and any(
                (proxy.matrix_world @ v.co).z > z_max for v in f.verts
            ):
                doomed.add(f)
        if doomed:
            bmesh.ops.delete(bm, geom=list(doomed), context="FACES")
        bm.to_mesh(proxy.data)
        bm.free()
        proxy.data.update()
        print(
            f"[cloth] collision proxy: removed {len(doomed)} faces"
            f" (materials={bool(exclude_materials)}, z_max={z_max})"
        )
    mod = proxy.modifiers.new("Decimate", "DECIMATE")
    mod.ratio = max(0.02, min(1.0, ratio))
    cm = proxy.modifiers.new("Collision", "COLLISION")
    try:
        cm.settings.thickness_outer = thickness
        cm.settings.thickness_inner = thickness * 0.5
        cm.settings.cloth_friction = friction
    except Exception as exc:
        print(f"[cloth] warn collision: {exc}")
    proxy.hide_render = True
    proxy.display_type = "WIRE"
    return proxy


def _bone_chains(arm, prefix: str):
    import re

    pat = re.compile(r"^" + re.escape(prefix) + r"(\d+)_(\d+)$")
    groups: dict[int, list[tuple[int, str]]] = {}
    for b in arm.data.bones:
        m = pat.match(b.name)
        if m:
            groups.setdefault(int(m.group(2)), []).append((int(m.group(1)), b.name))
    chains = []
    for _j, items in sorted(groups.items()):
        items.sort()
        if len(items) >= 2:
            chains.append([name for _i, name in items])
    return chains


def _weighted_chains(proxy, chains):
    """裁掉骨链首尾没有裙片权重的骨。

    这个模型每条 Q 链的第 8 根（Q_7_j）没有裙子权重，甚至全身都没有。
    对这些骨写旋转没有视觉收益，还会多出 14 根/帧的无效关键帧。
    """
    names = {g.index: g.name for g in proxy.vertex_groups}
    weighted: set[str] = set()
    for v in proxy.data.vertices:
        for g in v.groups:
            name = names.get(g.group, "")
            if name and g.weight > 0.0:
                weighted.add(name)
    kept = []
    dropped = []
    trimmed = 0
    for c in chains:
        hits = [i for i, b in enumerate(c) if b in weighted]
        if not hits:
            dropped.append(c)
            continue
        # 只裁掉首尾没有权重的骨；中间骨保留，避免断链。
        lo, hi = hits[0], hits[-1]
        if lo != 0 or hi != len(c) - 1:
            trimmed += len(c) - (hi - lo + 1)
        kept.append(c[lo : hi + 1])
    if dropped:
        print(
            f"[cloth] dropped {len(dropped)} unweighted chains: "
            f"{', '.join(c[0] for c in dropped)}"
        )
    if trimmed:
        print(f"[cloth] trimmed {trimmed} unweighted chain-end bones")
    return kept


def _sample_centroids(proxy, arm, chains, start: int, end: int):
    """两遍中的第一遍：逐帧采样每根 Q 骨的两样东西。

    - 顶点质心（armature space），用于保真度对比与方向回退；
    - Kabsch 最优旋转（rest 顶点簇 → 模拟顶点簇），用于烘焙。

    只存质心的话，“质心连线方向”在裙片折叠/拉伸时会失真；Kabsch 直接
    最小化顶点位置误差，静止帧严格等于单位旋转。
    """
    import bpy
    import numpy as np

    inv = arm.matrix_world.inverted()
    names = {g.index: g.name for g in proxy.vertex_groups}
    bone_verts: dict[str, list[tuple[int, float]]] = {}
    for v in proxy.data.vertices:
        for g in v.groups:
            name = names.get(g.group, "")
            if name and g.weight > 0.02:
                bone_verts.setdefault(name, []).append((v.index, g.weight))

    base = [inv @ (proxy.matrix_world @ v.co) for v in proxy.data.vertices]
    rest_pts: dict[str, tuple] = {}
    rest_stats: dict[str, tuple] = {}
    for bone, items in bone_verts.items():
        idxs = [i for i, _w in items]
        ws = np.array([w for _i, w in items], dtype=float)
        A = np.array([[base[i].x, base[i].y, base[i].z] for i in idxs], dtype=float)
        rest_pts[bone] = (A, ws.reshape(-1, 1))
        sr = (A * ws.reshape(-1, 1)).sum(axis=0)
        rest_stats[bone] = (tuple(float(v) for v in sr), float(ws.sum()))

    scene = bpy.context.scene
    frames = list(range(start, end + 1))
    out: dict[str, list[tuple[float, float, float]]] = {
        b: [] for chain in chains for b in chain
    }
    # 逐骨存二阶矩：M1 = Σw·r·sᵀ、Ss = Σw·s、Sr/W 为常量。
    # 求解时再按“骨头位置”做 Kabsch，避免绕质心拟合造成的偏移。
    raw: dict[str, list[tuple | None]] = {b: [] for chain in chains for b in chain}
    t0 = time.monotonic()
    for fi, f in enumerate(frames):
        scene.frame_set(f)
        if fi % 30 == 0 or fi == len(frames) - 1:
            print(
                f"[cloth] sample frame {f} ({fi + 1}/{len(frames)}, "
                f"{time.monotonic() - t0:.1f}s)",
                flush=True,
            )
        dg = bpy.context.evaluated_depsgraph_get()
        ev = proxy.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ev.matrix_world
        coords = [inv @ (mw @ v.co) for v in me.vertices]
        if fi == 0 or fi == len(frames) - 1:
            xs = [c.x for c in coords]
            ys = [c.y for c in coords]
            zs = [c.z for c in coords]
            print(
                f"[cloth] sim bbox f{f}: "
                f"x {max(xs) - min(xs):.3f} y {max(ys) - min(ys):.3f} "
                f"z {max(zs) - min(zs):.3f} zmin {min(zs):.3f} "
                f"(armature units)"
            )
        for chain in chains:
            for bone in chain:
                items = bone_verts.get(bone, [])
                if not items:
                    out[bone].append((0.0, 0.0, 0.0))
                    raw[bone].append(None)
                    continue
                wsum = sum(w for _i, w in items) or 1.0
                x = sum(coords[i].x * w for i, w in items) / wsum
                y = sum(coords[i].y * w for i, w in items) / wsum
                z = sum(coords[i].z * w for i, w in items) / wsum
                out[bone].append((x, y, z))

                pts = rest_pts.get(bone)
                if pts is None or len(items) < 3:
                    raw[bone].append(None)
                    continue
                try:
                    A, W = pts
                    B = np.array(
                        [[coords[i].x, coords[i].y, coords[i].z] for i, _w in items],
                        dtype=float,
                    )
                    M1 = (A * W).T @ B
                    Ss = (B * W).sum(axis=0)
                    raw[bone].append(
                        (tuple(float(v) for v in M1.ravel()),
                         tuple(float(v) for v in Ss))
                    )
                except Exception:
                    raw[bone].append(None)
        ev.to_mesh_clear()
    print(f"[cloth] sampled {len(frames)} frames x {len(out)} bones")
    return frames, out, raw, rest_stats


def _rest_centroids(proxy, arm, chains):
    """裙片在 armature 空间的静止质心（不施加骨架变形）。"""
    inv = arm.matrix_world.inverted()
    names = {g.index: g.name for g in proxy.vertex_groups}
    wanted = {b for c in chains for b in c}
    acc: dict[str, list[float]] = {b: [0.0, 0.0, 0.0, 0.0] for b in wanted}
    for v in proxy.data.vertices:
        co = inv @ (proxy.matrix_world @ v.co)
        for g in v.groups:
            name = names.get(g.group, "")
            if name in wanted and g.weight > 0.02:
                a = acc[name]
                a[0] += co.x * g.weight
                a[1] += co.y * g.weight
                a[2] += co.z * g.weight
                a[3] += g.weight
    return {
        b: (a[0] / a[3], a[1] / a[3], a[2] / a[3]) if a[3] else None
        for b, a in acc.items()
    }


def _solve_chunk(
    arm, chains, frames, centroids, max_angle_deg: float,
    prev_pose: dict[str, tuple] | None = None, blend: int = 0,
    rest_cents: dict | None = None, raw: dict | None = None,
    rest_stats: dict | None = None,
):
    """质心 → Q 骨旋转（不写关键帧）。

    ``prev_pose`` 是上一段最后一帧的局部四元数；分段求解时用它做前
    ``blend`` 帧的交叉淡入，避免每段起点跳变。
    """
    import bpy
    import numpy as np
    from mathutils import Matrix, Quaternion, Vector

    scene = bpy.context.scene
    rest = {b.name: b for b in arm.data.bones}
    limit = math.radians(max_angle_deg)
    prev_local: dict[str, tuple | None] = {
        b: (prev_pose or {}).get(b) for chain in chains for b in chain
    }
    # 静止基准用“质心连线”，不是骨骼方向：Q 骨方向与裙片质心连线平均差
    # 10.5°（最大 41°），拿骨骼方向做基准会让静止帧凭空旋转，烘焙严重失真。
    rest_dirs: dict[str, tuple] = {}
    for chain in chains:
        for i, bone in enumerate(chain):
            rb = rest[bone]
            fallback = (rb.tail_local - rb.head_local).normalized()
            if rest_cents:
                a = b = None
                if i + 1 < len(chain):
                    a, b = rest_cents.get(bone), rest_cents.get(chain[i + 1])
                elif i > 0:
                    a, b = rest_cents.get(chain[i - 1]), rest_cents.get(bone)
                if a is not None and b is not None:
                    d = Vector(b) - Vector(a)
                    if d.length > 1e-9:
                        rest_dirs[bone] = d.normalized()
                        continue
            rest_dirs[bone] = fallback
    out: dict[int, dict[str, tuple]] = {}

    for idx, f in enumerate(frames):
        scene.frame_set(f)
        frame_rot: dict[str, tuple] = {}
        for chain in chains:
            root = chain[0]
            parent = rest[root].parent
            parent_pose_q = (
                arm.pose.bones[parent.name].matrix.to_quaternion()
                if parent is not None
                else Quaternion((1, 0, 0, 0))
            )
            parent_rest_q = (
                parent.matrix_local.to_quaternion()
                if parent is not None
                else Quaternion((1, 0, 0, 0))
            )
            pq = parent_pose_q
            if parent is not None:
                pmat = arm.pose.bones[parent.name].matrix.copy()
                head = pmat @ (parent.matrix_local.inverted() @ rest[root].head_local)
            else:
                head = rest[root].head_local.copy()
            for i, bone in enumerate(chain):
                rb = rest[bone]
                R_rest_b = rb.matrix_local.to_quaternion()
                rest_dir_world = Vector(rest_dirs[bone])
                if i + 1 < len(chain):
                    desired = Vector(centroids[chain[i + 1]][idx]) - Vector(centroids[bone][idx])
                elif i > 0:
                    # 链尾骨：延续上一段的切线，否则裙摆末端永远停在静止方向。
                    desired = Vector(centroids[bone][idx]) - Vector(centroids[chain[i - 1]][idx])
                else:
                    desired = (rb.tail_local - rb.head_local).copy()
                if desired.length < 1e-9:
                    continue
                desired.normalize()

                # 世界/armature 空间的最短弧，保持 rest 的 roll
                R_extra = None
                if raw is not None and rest_stats is not None:
                    seq = raw.get(bone) or []
                    st = seq[idx] if idx < len(seq) else None
                    stats = rest_stats.get(bone)
                    if st is not None and stats is not None:
                        m1, ss = st
                        M1 = np.array(m1, dtype=float).reshape(3, 3)
                        Ss = np.array(ss, dtype=float)
                        Sr = np.array(stats[0], dtype=float)
                        wsum = stats[1]
                        hr = np.array(
                            (rb.head_local.x, rb.head_local.y, rb.head_local.z)
                        )
                        hs = np.array((head.x, head.y, head.z))
                        H = (
                            M1
                            - np.outer(Sr, hs)
                            - np.outer(hr, Ss)
                            + wsum * np.outer(hr, hs)
                        )
                        try:
                            U, S, Vt = np.linalg.svd(H)
                            if S[1] > 1e-10:
                                R = Vt.T @ U.T
                                if np.linalg.det(R) < 0:
                                    Vt = Vt.copy()
                                    Vt[-1] *= -1.0
                                    R = Vt.T @ U.T
                                R_extra = Matrix(
                                    (
                                        tuple(R[0]),
                                        tuple(R[1]),
                                        tuple(R[2]),
                                    )
                                )
                        except Exception:
                            R_extra = None
                if R_extra is not None:
                    # Kabsch：绕骨头拟合顶点簇（不是绕质心）。
                    R_pose_b = R_extra.to_quaternion() @ R_rest_b
                else:
                    R_delta = rest_dir_world.rotation_difference(desired)
                    R_pose_b = R_delta @ R_rest_b
                # pose = parent_pose * (parent_rest^-1 * bone_rest) * local
                base = pq @ (parent_rest_q.inverted() @ R_rest_b)
                local = base.inverted() @ R_pose_b
                q = (local.x, local.y, local.z, local.w)
                if prev_local[bone] is not None and _q_angle(prev_local[bone], q) > limit:
                    q = _q_slerp(prev_local[bone], q, limit / _q_angle(prev_local[bone], q))
                if prev_pose is not None and blend > 0 and idx < blend and bone in prev_pose:
                    t = (idx + 1) / float(blend)
                    q = _q_slerp(prev_pose[bone], q, t)
                prev_local[bone] = q
                frame_rot[bone] = q
                local = Quaternion((q[3], q[0], q[1], q[2]))
                pq = base @ local
                parent_rest_q = R_rest_b
                if i + 1 < len(chain):
                    nxt = rest[chain[i + 1]]
                    offset = R_rest_b.inverted() @ (nxt.head_local - rb.head_local)
                    head = head + pq @ offset
        out[f] = frame_rot

    last = {b: q for b, q in prev_local.items() if q is not None}
    return out, last


def _write_rotations(arm, rotations: dict[int, dict[str, tuple]]):
    """把 (frame, bone) 旋转写入当前 Action。"""
    import bpy
    from mathutils import Quaternion

    scene = bpy.context.scene
    act = arm.animation_data.action if arm.animation_data else None
    if act is not None:
        paths = {
            f'pose.bones["{bone}"].rotation_quaternion'
            for frame_rot in rotations.values()
            for bone in frame_rot
        }
        for fc in list(act.fcurves):
            if fc.data_path in paths:
                act.fcurves.remove(fc)
    for f in sorted(rotations):
        scene.frame_set(f)
        for bone, q in rotations[f].items():
            pb = arm.pose.bones[bone]
            pb.rotation_mode = "QUATERNION"
            pb.rotation_quaternion = Quaternion((q[3], q[0], q[1], q[2]))
            pb.keyframe_insert("rotation_quaternion", frame=f, group=bone)
    print(f"[cloth] wrote {sum(len(v) for v in rotations.values())} bone keys")


def _bake_fidelity(body, arm, chains, frames, centroids, mat_idx=None, assumed_height_m=1.6):
    """比较“烘焙后原裙片质心”和“布料模拟质心”，单位 mm。

    这是 C4-B 的关键诊断：如果质心误差本身就大，那么 Q 骨烘焙没有忠实
    复现布料，后面调碰撞参数只是在错误的指标上优化。
    """
    import bpy

    inv = arm.matrix_world.inverted()
    names = {g.index: g.name for g in body.vertex_groups}
    wanted = {b for c in chains for b in c}
    # 只统计裙片材质上的顶点：body 上还有 3,044 个非裙片顶点带 Q 权重，
    # 把它们算进来会让“烘焙质心”系统性偏移（第一版度量就是这样错的）。
    allowed: set[int] | None = None
    if mat_idx:
        allowed = set()
        for poly in body.data.polygons:
            if poly.material_index in mat_idx:
                allowed.update(poly.vertices)
    bone_verts: dict[str, list[tuple[int, float]]] = {}
    for v in body.data.vertices:
        if allowed is not None and v.index not in allowed:
            continue
        for g in v.groups:
            name = names.get(g.group, "")
            if name in wanted and g.weight > 0.02:
                bone_verts.setdefault(name, []).append((v.index, g.weight))

    top = max((body.matrix_world @ v.co).z for v in body.data.vertices)
    mm = assumed_height_m * 1000.0 / top if top > 1e-6 else 1.0
    scene = bpy.context.scene
    errs: list[float] = []
    frame_err: list[float] = []
    worst = (0.0, "", 0)
    seg_pairs = [
        (chain[i], chain[i + 1]) for chain in chains for i in range(len(chain) - 1)
    ]

    def _sim_len(idx: int) -> float:
        total = 0.0
        for a, b in seg_pairs:
            pa, pb = centroids[a][idx], centroids[b][idx]
            total += (
                (pa[0] - pb[0]) ** 2 + (pa[1] - pb[1]) ** 2 + (pa[2] - pb[2]) ** 2
            ) ** 0.5
        return total

    rest_len = _sim_len(0) or 1.0
    frame_stretch: list[float] = []
    for idx, f in enumerate(frames):
        scene.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        ev = body.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ev.matrix_world
        coords = [inv @ (mw @ v.co) for v in me.vertices]
        f_errs: list[float] = []
        for chain in chains:
            for bone in chain:
                items = bone_verts.get(bone)
                if not items:
                    continue
                wsum = sum(w for _i, w in items) or 1.0
                cx = sum(coords[i].x * w for i, w in items) / wsum
                cy = sum(coords[i].y * w for i, w in items) / wsum
                cz = sum(coords[i].z * w for i, w in items) / wsum
                sx, sy, sz = centroids[bone][idx]
                err = ((cx - sx) ** 2 + (cy - sy) ** 2 + (cz - sz) ** 2) ** 0.5
                f_errs.append(err * mm)
                if err * mm > worst[0]:
                    worst = (err * mm, bone, f)
        ev.to_mesh_clear()
        errs.extend(f_errs)
        frame_err.append(sum(f_errs) / len(f_errs) if f_errs else 0.0)
        frame_stretch.append(_sim_len(idx) / rest_len)

    if not errs:
        print("[cloth] fidelity: no samples")
        return
    ordered = sorted(errs)
    p95 = ordered[int(0.95 * (len(ordered) - 1))]
    over5 = sum(1 for e in errs if e > 5.0)
    over10 = sum(1 for e in errs if e > 10.0)
    print(
        f"[cloth] fidelity: mean {sum(errs) / len(errs):.2f} mm, "
        f"p95 {p95:.2f} mm, max {worst[0]:.2f} mm, "
        f">5mm {over5}/{len(errs)}, >10mm {over10}/{len(errs)}, "
        f"worst {worst[1]} @ f{worst[2]}"
    )
    step = max(1, len(frames) // 8)
    curve = " ".join(
        f"f{frames[i]}:{frame_err[i]:.0f}" for i in range(0, len(frames), step)
    )
    print(f"[cloth] fidelity curve: {curve} (mm)")
    s_curve = " ".join(
        f"f{frames[i]}:{frame_stretch[i]:.2f}" for i in range(0, len(frames), step)
    )
    print(f"[cloth] sim stretch: {s_curve} (x rest chain length)")


def main() -> int:
    import bpy

    args = _args()
    if args.blend:
        bpy.ops.wm.open_mainfile(filepath=args.blend)

    scene = bpy.context.scene
    orig_start, orig_end = scene.frame_start, scene.frame_end
    start = args.start if args.start is not None else scene.frame_start
    end = args.end if args.end is not None else scene.frame_end
    scene.frame_start, scene.frame_end = start, end

    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    keywords = [k.strip() for k in args.materials.split(",") if k.strip()]
    candidates = [
        (o, _skirt_material_indices(o, keywords, exact=args.material_exact))
        for o in meshes
    ]
    candidates = [(o, idx) for o, idx in candidates if idx]
    if not candidates:
        print("error: no skirt materials found", file=sys.stderr)
        return 2
    body, mat_idx = max(candidates, key=lambda x: len(x[0].data.vertices))
    print(f"[cloth] body={body.name} skirt materials={sorted(mat_idx)}")

    proxy = _make_proxy(body, "SkirtCloth", mat_idx)
    pin = _pin_group(
        proxy, arm, args.bones, args.pin_weight, args.pin_top_ratio
    )
    _setup_cloth(proxy, pin, args, start, end)
    z_max = None
    if args.collision_mode == "lower":
        z_max = max((proxy.matrix_world @ v.co).z for v in proxy.data.vertices) + 0.03
        print(f"[cloth] lower-body collision, z_max={z_max:.3f}")
    if not args.no_collision:
        _collision_proxy(
                        body, args.proxy_ratio, mat_idx, z_max=z_max,
                        friction=args.friction, thickness=args.collision_thickness,
                    )

    chains = _weighted_chains(proxy, _bone_chains(arm, args.bones))
    print(f"[cloth] chains={len(chains)} bones={sum(len(c) for c in chains)}")
    if not chains:
        print("error: no skirt bone chains", file=sys.stderr)
        return 2
    rest_cents = _rest_centroids(proxy, arm, chains)

    if args.dry_run:
        print("[cloth] dry-run: setup only")
        return 0

    if args.segment and args.segment > 0:
        seg = max(2, int(args.segment))
        rotations: dict[int, dict[str, tuple]] = {}
        seg_data: list[tuple[list[int], dict, list[list[str]]]] = []
        prev_pose = None
        f = start
        while f <= end:
            e = min(end, f + seg - 1)
            scene.frame_start, scene.frame_end = f, e
            if f != start:
                proxy = _make_proxy(body, "SkirtCloth", mat_idx)
                pin = _pin_group(proxy, arm, args.bones, args.pin_weight, args.pin_top_ratio)
                _setup_cloth(proxy, pin, args, f, e)
                if not args.no_collision:
                    _collision_proxy(
                        body, args.proxy_ratio, mat_idx, z_max=z_max,
                        friction=args.friction, thickness=args.collision_thickness,
                    )
                seg_chains = _weighted_chains(proxy, _bone_chains(arm, args.bones))
            else:
                seg_chains = chains
            print(f"[cloth] segment {f}..{e} chains={len(seg_chains)}")
            frames, cents, raw, rstats = _sample_centroids(proxy, arm, seg_chains, f, e)
            chunk, prev_pose = _solve_chunk(
                arm, seg_chains, frames, cents, args.max_angle_deg,
                prev_pose=prev_pose,
                blend=args.segment_blend if prev_pose else 0,
                rest_cents=rest_cents,
                raw=raw,
                rest_stats=rstats,
            )
            rotations.update(chunk)
            seg_data.append((frames, cents, seg_chains))
            for name in ("SkirtCloth", "BodyCollision"):
                ob = bpy.data.objects.get(name)
                if ob is not None:
                    bpy.data.objects.remove(ob, do_unlink=True)
            f = e + 1
        _write_rotations(arm, rotations)
        print(
            f"[cloth] segmented: {len(rotations)} frames, "
            f"segment {seg}, blend {args.segment_blend}"
        )
    else:
        # 注意：不用 bake_all。这个模型有 447 个 Child Of 刚体，场景里还有一个
        # 5640 帧的 rigid body cache，bake_all 会连它一起烘。布料在顺序帧推进时
        # 会自己填充内存 cache，采样一遍即可。
        print("[cloth] sampling (sequential frame stepping drives the cloth) ...")
        frames, centroids, raw, rstats = _sample_centroids(proxy, arm, chains, start, end)
        rotations, _ = _solve_chunk(
            arm, chains, frames, centroids, args.max_angle_deg,
            rest_cents=rest_cents,
            raw=raw,
            rest_stats=rstats,
        )
        _write_rotations(arm, rotations)
        seg_data = [(frames, centroids, chains)]

    if args.fidelity:
        for frames, cents, seg_chains in seg_data:
            _bake_fidelity(body, arm, seg_chains, frames, cents, mat_idx=mat_idx)

    # 布料代理只用于采样；成品由 Q 骨驱动原网格。删掉代理，避免渲染时重复模拟。
    for name in ("SkirtCloth", "BodyCollision"):
        ob = bpy.data.objects.get(name)
        if ob is not None:
            bpy.data.objects.remove(ob, do_unlink=True)
    print("[cloth] proxies removed")

    scene.frame_start, scene.frame_end = orig_start, orig_end
    out = Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(out), relative_remap=True, compress=True)
    print(f"[cloth] saved: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
