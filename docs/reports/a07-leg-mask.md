# A7 · 局部腿权遮罩实验（不采用）

- 日期：2026-12-04
- 分支：`research/a-rigid-skirt` @ `1b1fbc0`
- Blender：**5.2.2 LTS**
- 输入：A1 的 +2.5 cm 变体，腿权 0.4 + 局部遮罩
- 遮罩：f1221/f4721/f4766 最近的外裙顶点 3 个，沿网格扩 3 圈，
  共 **58 个顶点**；ring0/1/2/3 乘数 **0 / 0.25 / 0.5 / 0.75**
- 结论：**不采用**。全片 high 68→66、可见 high 64→59，但 f1221/f4766
  出现黑色背面/裙片折叠伪影；局部遮罩不是 clear win。

---

## 1. 做法

- 从 A2（0.4）的高点附近找到 3 个外裙顶点：
  `62039`（f1221，材质 37）、`42299`（f4721，材质 25）、
  `42053`（f4766，材质 25）；
- 在裙片网格上 BFS 3 圈，得到 58 个顶点；
- 乘数按圈数 0/0.25/0.5/0.75 平滑衰减；
- `add_leg_weights.py --max-weight 0.4 --mask-json leg_mask.json`；
- `AFFECTED 1599 / 3049`（ring0 被置 0，少 5 个有效顶点）。

工具改动：`mmd-vision/tools/add_leg_weights.py` 新增 `--mask-json`
（`{vertex_index: multiplier}`）。本轮遮罩文件：
[`leg_mask.json`](a07/leg_mask.json)。

## 2. 300 帧 step 1

| 指标 | A2 0.4 | 0.4 + mask |
|---|---:|---:|
| leg-skirt | 63 | 74 |
| high | 19 | **18** |
| max | 55.44 mm | 55.44 mm |

- mask 修掉 f254；
- 但 leg-skirt 记录从 63 增到 74（low/medium 变多）。

CSV：[`leg040_mask_300_s1.csv`](a07/leg040_mask_300_s1.csv)

## 3. 全片 step 5

| 指标 | A1 | A2 0.4 | 0.4 + mask |
|---|---:|---:|---:|
| leg-skirt | 483 | 365 | 400 |
| high | 122 | **68** | **66** |
| 可见 high | 109 | 64 | **59** |
| max | 69.12 | 66.69 | 66.69 |
| mean | 23.41 | 19.82 | 20.21 |

相对 A2：**new 6 / fixed 8 / common 60**，净 high -2、可见 high -5。

- fixed：f1461/1756/3676/3686/**4721/4766**/4816/5061；
- new：f501/1106/1351/1386/3051/4436；
- **f1221 仍然 high**。

CSV：[`leg040_mask_full_s5.csv`](a07/leg040_mask_full_s5.csv)

## 4. 视觉

![mask vs A1/A2](a07/comparison_mask_vs_a1_a2.png)

- f4721/f4766 的 high 消失，前片抬起有所减轻；
- 但 mask 在 f1221/f4766 的裙摆下缘出现**黑色背面/裙片折叠伪影**，
  A1/A2 没有这个现象；
- f1221 仍然偏粘腿；
- 整体看 mask 不是“更自然”，只是把问题从 high 数值换成了局部折叠。

## 5. 判定

**不采用。**

- 数值上小胜（high -2、可见 high -5），但视觉出现新的背面/折叠伪影；
- 300 帧 leg-skirt 记录反而增加；
- 说明“按最近顶点扩圈置零”的遮罩太粗，不能作为收片方案。

## 6. 下一步

1. **A2 0.4 仍是 aggregate 最佳候选**；
2. 不再做这种粗粒度局部遮罩，也不再扫 0.3/0.35；
3. 二选一：
   - 接受 A2 0.4 + 3 个已知热点（f1221/f4721/f4766），进入全片清理/收片决策；
   - 如果必须修，改为**按裙片层级/UV 岛**做更精确的遮罩，而不是按顶点邻域；
4. A3 弹簧骨、A4 轻量物理继续暂缓。

## 7. 复现

```bash
cp "scenes/薇斯纳_恋爱循环_修复版_裙摆测试.blend" \
   "scenes/薇斯纳_恋爱循环_修复版_腿权040_mask.blend"

blender -b "scenes/薇斯纳_恋爱循环_修复版_腿权040_mask.blend" \
  --python tools/add_leg_weights.py -- \
  --max-weight 0.4 --mask-json leg_mask.json

blender -b "scenes/薇斯纳_恋爱循环_修复版_腿权040_mask.blend" \
  --python ../mmd-retarget/tools/blender_validate.py -- \
  --out leg040_mask_full_s5.csv --step 5 --start 1 --end 5640 --visibility
```

测试 `.blend` 未入库。
