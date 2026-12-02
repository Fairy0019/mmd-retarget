# A2 · 裙摆腿骨辅助权重（刚性裙）

- 日期：2026-12-02
- 分支：`research/a-rigid-skirt`（主线）
- 工具：`mmd-vision/tools/add_leg_weights.py`
- 目的：让裙摆下缘跟腿走一点，减少抬腿/转身时腿穿出裙摆；
  仍不使用布料模拟。

## 1. 做法

1. 在 +2.5 cm 间隙变体上，取裙片材质（25/26/37）的 3,049 个顶点；
2. 按高度 smoothstep 加腿骨权重：腰部 0，裙摆最大 `--max-weight`；
3. 左右腿按顶点 x 自动分配（读取两腿骨头 x，支持 `左足/右足`、
   `足.L/足.R`、`ひざ.L/ひざ.R`），中间 6 cm blend 带；
4. 原有 Q 权重按 `(1-w)` 缩放，总权重保持约 1。

## 2. 本机结果（step 1，300 帧，无布料）

基线：A1 的 +2.5 cm 变体，high 20 / 可见 20 / max 60.84。

| 最大腿权 | leg-skirt | high | 可见 high | max mm |
|---:|---:|---:|---:|---:|
| 0（A1 基线） | 113 | **20** | **20** | 60.84 |
| 0.2 | 87 | 21 | 21 | 70.53 |
| 0.3 | 75 | 21 | 21 | 54.91 |
| **0.4** | 65 | **19** | **19** | **55.98** |

- 0.2 反而让 max 变差（腿部带动裙摆，局部顶得更深）；
- 0.3 减深度但 high 不降；
- **0.4 三项都优于基线**，是当前候选；
- f100 / f300 近景自然，没有明显“裙摆被腿拉变形”。

**服务器复现（2026-12-02，Blender 5.2.2）**：`AFFECTED 1604/3049`；
step 1 → leg 63 / high 19 / 可见 19 / max 55.44。与参考
65/19/19/55.98 在 ±3 条容差内；但仍剩 19 条 high。详见
[`a02-leg-weights.md`](../reports/a02-leg-weights.md)。
high 帧视觉闸门已完成（[a03](../reports/a03-high-frame-visual.md)）：
通过，仅 f254 左裙摆轻微跟腿；A2 0.4 作为 A 线基线候选，
下一步跑全片稳定性抽检。

## 3. 验收口径

- step 1：high ≤ 20、可见 high ≤ 20、max ≤ 60.84；
- f100 / f300 / 抬腿帧近景无贴腿、炸开、裙摆被腿拉出尖角；
- 与 A1 基线的 contact sheet 对比。

## 4. 服务器复现命令

```bash
cd mmd-vision
# A1 变体已生成：scene = 薇斯纳_恋爱循环_修复版_裙摆测试.blend

cp "scenes/薇斯纳_恋爱循环_修复版_裙摆测试.blend" \
   "scenes/薇斯纳_恋爱循环_修复版_腿权040.blend"

blender -b "scenes/薇斯纳_恋爱循环_修复版_腿权040.blend" \
  --python tools/add_leg_weights.py -- --max-weight 0.4

blender -b "scenes/薇斯纳_恋爱循环_修复版_腿权040.blend" \
  --python ../mmd-retarget/tools/blender_validate.py -- \
  --out leg040_s1.csv --step 1 --start 1 --end 300 --visibility

blender -b "scenes/薇斯纳_恋爱循环_修复版_腿权040.blend" \
  --python tools/render_closeup.py -- \
  --out renders/a2 --frames 100,300 --tag leg040
```

可选：把 0.2 / 0.3 也跑一遍，确认曲线一致。

## 5. 备注

- 腿权会让裙摆在走路时轻微跟腿，这是有意的；如果视觉上太“粘腿”，
  优先降 `--max-weight` 到 0.3，而不是改 Q 权重；
- 测试 .blend 不入库，按命令现场生成；
- 这一步仍不需要布料/MMD 物理，2 vCPU 足够。
