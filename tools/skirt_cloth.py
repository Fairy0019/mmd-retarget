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
    ap.add_argument("--bones", default="Q_", help="skirt bone prefix")
    ap.add_argument("--start", type=int, default=None, help="first frame (Blender frame)")
    ap.add_argument("--end", type=int, default=None, help="last frame (Blender frame)")
    ap.add_argument("--quality", type=int, default=6, help="cloth quality (3-10)")
    ap.add_argument("--mass", type=float, default=0.2)
    ap.add_argument("--bending", type=float, default=1.0)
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


def _skirt_material_indices(obj, keywords) -> set[int]:
    idx = set()
    for i, slot in enumerate(obj.material_slots):
        if slot.material and any(k in slot.material.name for k in keywords):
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
    bm.to_mesh(proxy.data)
    bm.free()
    proxy.data.update()
    return proxy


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

    for vi in pinned:
        group.add([vi], 1.0, "REPLACE")
    print(
        f"[cloth] pin vertices: {len(pinned)}/{len(proxy.data.vertices)}"
        f" (Q_0 {q0_count}, top {top_ratio:.2f})"
    )
    return group.name


def _apply_collision_settings(mod, distance: float, self_collision: bool) -> None:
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
    print(
        f"[cloth] collision distance {cs.distance_min:.4f}, "
        f"self={bool(cs.use_self_collision)}"
    )


def _setup_cloth(proxy, pin_group: str, args, start: int, end: int):
    mod = proxy.modifiers.new("Cloth", "CLOTH")
    s = mod.settings
    for attr, value in (
        ("quality", args.quality),
        ("mass", args.mass),
        ("bending_stiffness", args.bending),
        ("vertex_group_mass", pin_group),
        ("pin_stiffness", 1.0),
    ):
        try:
            setattr(s, attr, value)
        except Exception as exc:
            print(f"[cloth] warn: {attr} -> {exc}")
    _apply_collision_settings(mod, args.collision_distance, args.self_collision)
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
        cm.settings.thickness_outer = 0.01
        cm.settings.thickness_inner = 0.005
        cm.settings.cloth_friction = 5.0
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
    """两遍中的第一遍：每帧每根 Q 骨的顶点质心（armature space）。"""
    import bpy

    inv = arm.matrix_world.inverted()
    names = {g.index: g.name for g in proxy.vertex_groups}
    bone_verts: dict[str, list[tuple[int, float]]] = {}
    for v in proxy.data.vertices:
        for g in v.groups:
            name = names.get(g.group, "")
            if name and g.weight > 0.02:
                bone_verts.setdefault(name, []).append((v.index, g.weight))

    scene = bpy.context.scene
    frames = list(range(start, end + 1))
    out: dict[str, list[tuple[float, float, float]]] = {
        b: [] for chain in chains for b in chain
    }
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
        for chain in chains:
            for bone in chain:
                items = bone_verts.get(bone, [])
                if not items:
                    out[bone].append((0.0, 0.0, 0.0))
                    continue
                wsum = sum(w for _i, w in items) or 1.0
                x = sum(coords[i].x * w for i, w in items) / wsum
                y = sum(coords[i].y * w for i, w in items) / wsum
                z = sum(coords[i].z * w for i, w in items) / wsum
                out[bone].append((x, y, z))
        ev.to_mesh_clear()
    print(f"[cloth] sampled {len(frames)} frames x {len(out)} bones")
    return frames, out


def _solve_chunk(
    arm, chains, frames, centroids, max_angle_deg: float,
    prev_pose: dict[str, tuple] | None = None, blend: int = 0,
):
    """质心 → Q 骨旋转（不写关键帧）。

    ``prev_pose`` 是上一段最后一帧的局部四元数；分段求解时用它做前
    ``blend`` 帧的交叉淡入，避免每段起点跳变。
    """
    import bpy
    from mathutils import Quaternion, Vector

    scene = bpy.context.scene
    rest = {b.name: b for b in arm.data.bones}
    limit = math.radians(max_angle_deg)
    prev_local: dict[str, tuple | None] = {
        b: (prev_pose or {}).get(b) for chain in chains for b in chain
    }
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
            for i, bone in enumerate(chain):
                rb = rest[bone]
                R_rest_b = rb.matrix_local.to_quaternion()
                rest_dir_world = (rb.tail_local - rb.head_local).normalized()
                if i + 1 < len(chain):
                    desired = Vector(centroids[chain[i + 1]][idx]) - Vector(centroids[bone][idx])
                else:
                    desired = (rb.tail_local - rb.head_local).copy()
                if desired.length < 1e-9:
                    continue
                desired.normalize()

                # 世界/armature 空间的最短弧，保持 rest 的 roll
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
    candidates = [(o, _skirt_material_indices(o, keywords)) for o in meshes]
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
    _collision_proxy(body, args.proxy_ratio, mat_idx, z_max=z_max)

    chains = _weighted_chains(proxy, _bone_chains(arm, args.bones))
    print(f"[cloth] chains={len(chains)} bones={sum(len(c) for c in chains)}")
    if not chains:
        print("error: no skirt bone chains", file=sys.stderr)
        return 2

    if args.dry_run:
        print("[cloth] dry-run: setup only")
        return 0

    if args.segment and args.segment > 0:
        seg = max(2, int(args.segment))
        rotations: dict[int, dict[str, tuple]] = {}
        prev_pose = None
        f = start
        while f <= end:
            e = min(end, f + seg - 1)
            scene.frame_start, scene.frame_end = f, e
            if f != start:
                proxy = _make_proxy(body, "SkirtCloth", mat_idx)
                pin = _pin_group(proxy, arm, args.bones, args.pin_weight, args.pin_top_ratio)
                _setup_cloth(proxy, pin, args, f, e)
                _collision_proxy(body, args.proxy_ratio, mat_idx, z_max=z_max)
                seg_chains = _weighted_chains(proxy, _bone_chains(arm, args.bones))
            else:
                seg_chains = chains
            print(f"[cloth] segment {f}..{e} chains={len(seg_chains)}")
            frames, cents = _sample_centroids(proxy, arm, seg_chains, f, e)
            chunk, prev_pose = _solve_chunk(
                arm, seg_chains, frames, cents, args.max_angle_deg,
                prev_pose=prev_pose,
                blend=args.segment_blend if prev_pose else 0,
            )
            rotations.update(chunk)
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
        frames, centroids = _sample_centroids(proxy, arm, chains, start, end)
        rotations, _ = _solve_chunk(arm, chains, frames, centroids, args.max_angle_deg)
        _write_rotations(arm, rotations)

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
