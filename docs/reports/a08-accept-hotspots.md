# A8 · 接受 A2 0.4 + 3 个热点（收片决策）

- 日期：2026-12-05
- 分支：`research/a8-accept-hotspots`
- 基线：`research/a-rigid-skirt` @ `576d18d`
- Blender：**5.2.2 LTS**，MMD Tools 4.5.14
- 结论：**冻结 A2 0.4 作为 A 线收片基线**，不再调权重/遮罩；
  3 个已知热点接受；但全片仍剩 68 条 high，必须按下面的
  P0/P1/P2 清单做镜头检查/规避，不能宣称“全片干净”。

---

## 1. 冻结基线

| 项 | 值 |
|---|---|
| 模型 | 薇斯纳 + 恋爱循环 |
| 变体 | +2.5 cm 裙摆外扩 + 腿权 0.4 |
| 全片 step 5 | high **68** / 可见 **64** / max **66.69 mm** |
| A1 对照 | high 122 / 可见 109 / max 69.12 mm |
| 已知热点 | f1221 / f4721 / f4766 |

生成方式（测试 `.blend` 不入库）：

```text
A1: 薇斯纳_恋爱循环_修复版_裙摆测试.blend
A2: 复制 A1 → add_leg_weights.py --max-weight 0.4
```

## 2. 全片 high 分类

`high_classification.csv`：[`high_classification.csv`](a08/high_classification.csv)

68 条 high（55 个唯一帧）按动作分类：

| 动作 | 记录数 | 唯一帧 | 含义 |
|---|---:|---:|---|
| `known_hotspot_accept` | 3 | 3 | f1221/f4721/f4766，已人工确认可接受 |
| `hidden_accept` | 4 | 3 | 最终机位不可见 |
| `P3_accept_with_risk` | 17 | 16 | 30–40 mm，接受但保留风险 |
| `P2_spot_check` | 24 | 21 | 40–50 mm，需要抽检 |
| `P1_camera_review` | 18 | 16 | 50–60 mm，需要最终镜头检查/规避 |
| `P0_camera_avoid_or_fix` | 2 | 2 | ≥60 mm，必须检查/规避 |

### 2.1 P0：必须检查/规避

| VMD 帧 | Blender 帧 | 部位 | 深度 | 可见 |
|---:|---:|---|---:|---|
| 1356 | 1357 | rightLeg–skirt | 65.46 mm | yes 1.0 |
| 3271 | 3272 | rightLeg–skirt | 66.69 mm | partial 0.333 |

这两帧不能直接放过；先看最终机位，必要时镜头规避或单独修。

### 2.2 P1：镜头检查（18 条）

唯一帧：

```text
266, 1101, 1111, 1166, 1396, 1906, 2091, 2146,
2186, 3021, 3031, 4066, 4106, 5291, 5301, 5306
```

主要集中在 1000–2200、3000、4000、5300 附近。逐帧看最终镜头，
能规避就规避，不回到权重调参。

### 2.3 P2：抽检（24 条）

唯一帧：

```text
261, 496, 1046, 1101, 1111, 1361, 1931, 1946, 2181,
2186, 2511, 3031, 3281, 3301, 3316, 3851, 4011,
4101, 4431, 5301, 5306
```

以 contact sheet 抽检为主，不要求逐帧修。

### 2.4 接受项

- 3 个 known hotspot；
- 4 条 hidden high；
- 17 条 P3（30–40 mm）。

## 3. 3 个 known hotspot

验证帧是 VMD 帧；`render_closeup.py` 用 Blender 帧，所以实际渲染
**+1 帧**：

| VMD | Blender | 深度 | 可见 | 图 |
|---:|---:|---:|---|---|
| 1221 | 1222 | 39.31 mm | partial | [`f1222`](a08/hotspots/f1221_vmd_f1222_blender.png) |
| 4721 | 4722 | 32.17 mm | yes 1.0 | [`f4722`](a08/hotspots/f4721_vmd_f4722_blender.png) |
| 4766 | 4767 | 32.82 mm | yes 1.0 | [`f4767`](a08/hotspots/f4766_vmd_f4767_blender.png) |

人工结论：

- 三帧都没有裙摆炸开、严重尖角或大面积穿出；
- f1221 内层裙片略贴腿，f4721/f4766 外片略有拉扯；
- 作为“已知残留”可以接受，但不要再声称“无穿模”。

> 注意：a05 当时渲染的是 f1221/4721/4766 的 Blender 帧，
> 严格说比验证帧早 1 帧；本报告用 +1 帧重渲染，结论一致。

## 4. 收片决策

**接受 A2 0.4 作为 A 线基线，进入收片流程。**

但不是“全片 clean”：

1. 冻结 A2 0.4，不再调 0.3/0.35/0.4/0.45，不再做顶点遮罩；
2. ~~P0（f1356/f3271）最终镜头检查~~ **已完成，通过**（见第 5 节）；
3. ~~P1 18 条逐帧镜头检查~~ **已完成，通过**；
4. ~~P2 24 条做 contact sheet 抽检~~ **已完成，通过**（见第 6 节）；
5. known/hidden/P3 接受，记录在案；
6. A3 弹簧骨、A4 轻量物理不再阻塞本方向。

## 5. 最终镜头检查（2026-12-07）

用最终机位 `机位_近景` 渲染 P0 2 帧 + P1 18 条对应的 16 个 Blender 帧：

- 低分辨率全帧：480×600，Cycles CPU，8 samples，clay；
- P0 高分辨率：960×1200，16 samples，clay；
- 另抽 P1 的 f267/f2092/f3022/f5302 做高分辨率裁剪。

结果：

- 18 个 P0/P1 帧在最终机位下都**没有肉眼可见的 leg–skirt 穿出**；
- f1357/f3272 高分辨率下裙摆覆盖完整，没有尖角/贴腿；
- P1 抽帧的裙摆轮廓正常，没有需要镜头规避的明显问题。

图：

- [`p0_p1_contact.png`](a08/camera/p0_p1_contact.png)：18 帧全图
- [`p0_p1_highres_crops.png`](a08/camera/p0_p1_highres_crops.png)：
  P0 + 4 个 P1 的裙摆裁剪
- [`p0_f1357.png`](a08/camera/p0_f1357.png)
- [`p0_f3272.png`](a08/camera/p0_f3272.png)

**判定：P0/P1 最终镜头检查通过，不需要镜头规避。**
这是 clay 几何检查；最终 beauty render 仍需按正常流程抽检。

## 6. P2 contact sheet 抽检（2026-12-07）

P2 共 24 条、21 个唯一 VMD 帧。用最终机位 `机位_近景` 渲染：

- 21 帧全图：480×600，Cycles CPU，8 samples，clay；
- 深度最大的 4 帧做 960×1200 高分辨率裁剪：
  - VMD 3281 → Blender 3282（49.3 mm）
  - VMD 3031 → Blender 3032（48.8 mm）
  - VMD 2186 → Blender 2187（48.0 mm）
  - VMD 5301 → Blender 5302（47.9 mm）

结果：

- 21 帧在最终机位下都没有肉眼可见的 leg–skirt 穿出；
- 4 个高分辨率帧裙摆覆盖完整，没有尖角/贴腿；
- P2 不需要镜头规避，也不需要返工。

图：

- [`p2_contact.png`](a08/camera/p2_contact.png)：21 帧全图
- [`p2_highres_crops.png`](a08/camera/p2_highres_crops.png)：4 个最深深度的裁剪

**判定：P2 抽检通过。** known/hidden/P3 接受；P0/P1/P2 全部完成镜头检查。

## 7. 复现

```bash
# A2 全片 step 5
blender -b "scenes/薇斯纳_恋爱循环_修复版_腿权040.blend" \
  --python ../mmd-retarget/tools/blender_validate.py -- \
  --out leg040_full_s5.csv --step 5 --start 1 --end 5640 --visibility

# 3 个热点（Blender 帧 = VMD + 1）
blender -b "scenes/薇斯纳_恋爱循环_修复版_腿权040.blend" \
  --python tools/render_closeup.py -- \
  --out renders/a8_hotspots --tag a2_actual \
  --frames 1222,4722,4767 --engine CYCLES --samples 16
```

测试 `.blend` 未入库。
