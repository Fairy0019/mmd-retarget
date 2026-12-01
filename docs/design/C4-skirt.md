# C4 裙摆方案

> 背景：报告 17/19 已证明「骨链 + 胶囊碰撞」不能解决裙摆穿腿——
> 骨点躲开了腿，裙片网格仍会被顶穿；形状匹配和加大余量都更差。
> 这里给出两条真正可行的路线。

## 路线 A：权重转移（已实现工具）

**目标**：让裙片由 `Q_*` 裙骨控制，而不是由腿/骨盆拖动。

**工具**：`tools/skirt_reweight.py`

```bash
blender -b scene.blend --python tools/skirt_reweight.py -- \
  --out scene_reweight.blend --materials 裙,裙内 --dry-run   # 先看影响面
blender -b scene.blend --python tools/skirt_reweight.py -- \
  --out scene_reweight.blend --materials 裙,裙内
```

**做法**

1. 按材质关键字收集裙片顶点；
2. 对没有 Q 骨权重的顶点，找最近的 1–2 根 Q 骨（点到骨段距离）；
3. 移除腿/骨盆权重（`--strip`），按反距离写入 Q 骨权重；
4. 保存新 .blend（不改拓扑/材质/形态键）。

**预期**

- 腿动不再整片拖动裙子；
- 配合 `physics --skirt`，裙摆才有独立摆动；
- 静态形状不变（rest 不变），但动画中的裙摆会与腿解耦。

**局限**

- 权重是几何最近邻，接缝处可能有轻微不自然，需要目视检查；
- 不解决“裙片网格比骨链胖”的壳偏移，极端抬腿仍可能穿；
- 需要 Blender 端验收（缩略图 + 渲染）。

## 路线 B：布料代理（已实现工具，待验收）

**目标**：用真正的布料壳替代裙片变形。

**工具**：`tools/skirt_cloth.py`（报告 33/34；结构选项见报告 36）

```bash
blender -b scene.blend --python tools/skirt_cloth.py -- \
  --out scene_cloth.blend --start 1 --end 300 --quality 3
```

结构相关参数：

| 参数 | 作用 |
|---|---|
| `--collision-mode full/lower` | 全身碰撞代理 / 只保留腰部以下（实验） |
| `--collision-distance` | 布料与碰撞体的最小间距（2026-12-01 前是空开关） |
| `--pin-top-ratio` | 在 Q_0 权重之外再 pin 裙片顶部比例 |
| `--self-collision` | 开启布料自碰撞（同样曾是空开关，修复后有效） |
| `--proxy-ratio` | 身体碰撞代理的 decimate 比例 |
| `--stiffness` | 张力/压缩/剪切刚度（默认 15） |
| `--friction` | 布料与碰撞体摩擦（默认 5） |
| `--fidelity` | 打印烘焙质心误差 + 逐帧曲线（mm） |

**做法**

1. 复制裙片面 → `SkirtCloth` 代理，**焊接分裂顶点**（MMD 网格按 UV/法线拆点）；
2. 腰部顶点（Q 根骨权重）设为 pin 组；**每个连通岛若无 pin，自动钉顶部 8%**；
3. Cloth 参数：quality / mass / bending / stiffness / collision distance；
4. 身体用低模 + Collision 代理（不用 63k 顶点原网格）；
5. 顺序推进帧（`bake_all` 会连带烘焙 447 刚体的 5640 帧 cache，已避开）；
6. 逐帧采样每根 Q 骨的顶点二阶矩，用绕骨头的 Kabsch 拟合旋转写入 Action；
7. 删除代理，保存 .blend（原网格由 Q 骨驱动）。

> 2026-12-01 之前的所有布料结果都是在“未焊接 + 17 个岛无 pin”的爆炸模拟上
> 得出的（[bug 013](../bugs/013-cloth-islands-explosion.md)），不要再引用。

**已验证**：5 帧冒烟（链路、Q 键、代理清理、范围恢复）；
300 帧验收**未通过**（报告 34：best high 20 > 原始 17，后段漂移）。

**长序列分段/锚定**（`research/c4b`，`--segment N --segment-blend B`）：

- 每段重建布料代理，从当前帧的身体姿态重新开始，阻断累积褶皱/贴腿；
- 段首 B 帧与上一段末帧交叉淡入，避免跳变；
- 目的：解决报告 34 的“后半段新 high”漂移；结果见报告 37。

**未验证**：全片稳定性、视觉终验、薄片隧穿、断点续跑。

## 验收（两条路线共用）

- 30 秒样本 + 全片抽样：`leg-skirt` 的 `high` 不高于原始；
- **必须用 step 1 验收**：step 5 会漏掉 60–75% 的 high（2026-12-01 实测：
  原始 17 → 77，布料 4 → 26）；
- 可见性：最终机位下无可见穿透；
- 裙摆轮廓在转身/抬腿时没有“贴腿”或“炸开”；
- 与原始动作对比的 contact sheet 人工确认。

## 实测结果

**C4-A（2026-10-25）**

- 权重转移 547/3,049 个裙片顶点；
- `leg-skirt` high：原始 17 → C4-A 17（持平）→ C4-A+物理 17，max 58.57→61.25；
- 视觉轮廓无变化，无接缝；
- **路线 A 不能解决穿模**，只证明“权重不是主因”。

**C4-B（2026-10-26）**

- 300 帧 best 候选 q10/m0.02/b10：high 20 > 原始 17，可见 high 6；
- 新 high 集中在 161–296，原始 high 与候选 high 完全不重叠；
- 视觉可见褶皱、裙摆变短；**不进入全片**（报告 34）。

**C4-B 结构修正（2026-11-26，报告 36）**

- q3 基线 high 59；15 mm 碰撞间距降到 50、max 67.71→53.09，仍未达标；
- pin 顶部 20% + 15 mm 与 q8/m0.02 + 15 mm 在 2 vCPU 上 300 帧未完成；
- lower-body proxy 20 帧就出现 4 条 high，淘汰；
- 结论：间距只能减深度，不能单独解决；下一步换更快机器跑 q10 或做分段锚定。

> **状态**：C4-B 300 帧未通过，全片未跑，视觉未终验。换机验证清单见
> [`docs/STATUS.md`](../STATUS.md)。
>
> **路线（2026-12-01 04:19 CST）**：C4-B 转入 `research/c4b` 实验分支，
> 不再阻塞主线；主线优先做 Blender 产品化（路线 B）。

## 决定

1. **先跑路线 A**：成本低、确定性高、可回滚（只改权重）；
2. 路线 A 仍不够 → 路线 B；
3. **不要再调** `skirt_shape_stiffness` / `collision_margin_units` /
   `use_mesh_radius`——报告 17/19 已证明是负结果。
