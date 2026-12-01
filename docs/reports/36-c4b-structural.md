# 阶段报告 36 · C4-B 结构修正实验（300 帧未通过）

- 日期：2026-11-26
- 环境：Blender 5.0.1 headless / CPU（2 vCPU，无 GPU）
- 场景：`mmd-vision/scenes/薇斯纳_恋爱循环_修复版.blend`
- 工具：`tools/skirt_cloth.py`
- 验证：`tools/blender_validate.py`，step 5，1–299，`机位_近景`，visibility
- 结论：**仍未通过**。15 mm 碰撞间距把 high 从 59 降到 50、max 从
  67.71 降到 53.09 mm，但离原始 17 很远；pin 顶部 20% 和 q8/m0.02
  两种配置在 300 帧内求解耗时失控，未完成。C4-B 不进入全片。

> **2026-12-01 更正**：本报告的“15 mm”对比无效。`--collision-distance`
> 当时写错了对象，一直是空开关（[bug 012](../bugs/012-cloth-collision-distance-noop.md)），
> baseline 与 15 mm 两组实际都跑在 Blender 默认 15 mm 上；high 59→50
> 不是间距造成的。间距结论需在修复后重测，见报告 37。

> **未完成 / 需换机**：
> q8/q10 + 15mm 的 300 帧、pin20 的完整 300 帧、全片 5,640 帧、视觉终验
> 都未完成；其中 q8/q10 明确需要更快机器。完整清单见
> [`docs/STATUS.md`](../STATUS.md)。

---

## 1. 先复现报告 34 的原始基准

原始动作（修复版场景，无布料）：

| 指标 | 本轮 | 报告 34 |
|---|---:|---:|
| leg-skirt 记录 | 45 | 45 |
| high | **17** | **17** |
| max | **58.57 mm** | **58.57 mm** |
| mean | **23.14 mm** | **23.14 mm** |

帧号整体 +1（本轮 `--start 1`，报告从 0 起），其余完全一致。
说明环境与验证口径可以复现报告 34。

## 2. q3 基线

```bash
blender -b scene.blend --python tools/skirt_cloth.py -- \
  --out base_q3_300.blend --start 1 --end 300 \
  --quality 3 --mass 0.2 --bending 1
```

| 指标 | 原始 | q3 基线 |
|---|---:|---:|
| leg-skirt 记录 | 45 | 109 |
| high | 17 | **59** |
| visible high | 17 | 27 |
| max | 58.57 mm | 67.71 mm |
| mean | 23.14 mm | 31.71 mm |

报告 34 的 q3 行是 high 50 / max 64.33 / mean 30.79；本轮 59 / 67.71 /
31.71。原始行完全一致，差异集中在布料求解，可能是 Blender 5.0.1 与
5.2.2 的 Cloth 实现差异，或起始帧 1 vs 0。同一环境内的前后对比仍然有效。

q3 的 high 帧几乎铺满全片：

```
21,26,31,36,41,56,76,81,86,91,96,101,111,116,121,126,131,136,141,
146,151,156,161,166,171,176,181,186,191,196,201,206,211,216,221,
226,231,241,256,266,271,276,281,286,291
```

## 3. 20 帧筛选

300 帧前先用 20 帧排除明显坏方案：

| 方案 | records | high | medium | max mm | 结论 |
|---|---:|---:|---:|---:|---|
| q3 基线 | 80 | 0 | 10 | 13.53 | 基线 |
| lower-body proxy | 81 | **4** | 11 | 45.49 | 第 17–20 帧出现 leg-skirt high，淘汰 |
| 15 mm 间距 | 79 | 0 | 10 | 13.53 | 早期无变化 |
| pin 顶部 20% | 79 | 0 | 12 | 17.15 | 早期略差 |
| self-collision | 79 | 0 | 10 | 13.53 | 早期无变化，CPU 更慢 |

20 帧看不到长序列漂移，只用于排除“早期就炸”的配置。
lower-body proxy 直接淘汰。

## 4. 300 帧结果

| 方案 | records | leg-skirt | high | visible high | max mm | mean mm | 判定 |
|---|---:|---:|---:|---:|---:|---:|---|
| 原始 | 229 | 45 | **17** | 17 | 58.57 | 23.14 | 基准 |
| q3 基线 | 287 | 109 | **59** | 27 | 67.71 | 31.71 | 明显变差 |
| q3 + 15 mm | 286 | 108 | **50** | 24 | **53.09** | 30.20 | 有改善，未达标 |
| q3 + pin20 + 15 mm | — | — | — | — | — | — | 未完成 |
| q8/m0.02/b10 + 15 mm | — | — | — | — | — | — | 未完成 |

### 4.1 15 mm 间距

相对 q3 基线：fixed 15 条、new 6 条、common 44 条，high 59→50。
最大深度下降 14.62 mm，基本等于增加的 10 mm 间距加上代理厚度余量。
方向正确，但只是把“深穿”变成“浅穿”，high 数量仍然远高于原始。

```bash
blender -b scene.blend --python tools/skirt_cloth.py -- \
  --out dist15.blend --start 1 --end 300 \
  --quality 3 --mass 0.2 --bending 1 --collision-distance 0.015
```

### 4.2 pin 顶部 20% + 15 mm：未完成

545/3049 个顶点被 pin（Q_0 218 + 顶部 340，去重后 545）。
20 帧时 max 13.53→17.15、medium 10→12，已经略差。
300 帧跑到 271 帧后 42 分钟没有保存；CPU 100% 但无 I/O，
判定为求解耗时不可接受，终止。**不要在生产配置里用 pin 顶部 20%。**

### 4.3 q8/m0.02/b10 + 15 mm：未完成

这是报告 34 里 high 21 的邻域配置，希望 15 mm 把它压到 17 以下。
本机跑到 271 帧后 66 分钟没有保存；CPU 100% 但无 I/O，终止。
q8 + 低 mass 在 2 vCPU 上不可接受；不能据此判断效果好坏。

## 5. 结论

1. **C4-B 仍未通过**：没有任何配置在 300 帧内同时满足
   “leg-skirt high ≤ 原始 17”和“可完成求解”；
2. 15 mm 碰撞间距是有效的**减小深度**手段，但单独不够；
3. pin 顶部 20% 会显著增加求解难度，20 帧已略差，300 帧不可完成；
4. q8/m0.02 在本机不可完成，需要更快 CPU/GPU 或更低分辨率代理；
5. 不进入全片，不进入发布。

## 6. 下一步

1. 在更快的机器上跑 q10/m0.02/b10 + 15 mm，验证 high 20→≤17 是否成立；
2. 或把碰撞代理从 12% decimate 提到 30%，配合 10–15 mm 间距；
3. 长序列稳定性优先做**分段求解/锚定**，不要再调 mass/bending/quality；
4. 任何候选先过 300 帧 + 5 帧以上视觉抽帧，再谈全片。

## 7. 工具改动

- `--collision-distance`：可调布料/碰撞体间距（原来固定 5 mm）；
- `--collision-mode full/lower`：只保留下半身碰撞代理（实验，已判负）；
- `--pin-top-ratio`：在 Q_0 权重外再 pin 顶部比例（0.2 已判负）；
- `--self-collision`：显式开关；
- 裁掉骨链首尾无裙片权重的骨（117→103），少写 14 根/帧无效关键帧；
- 每 30 帧打印采样进度和耗时，末帧也会打印，长任务可观测。

## 8. 复现

```bash
# 原始基准
blender -b scene.blend --python tools/blender_validate.py -- \
  --out val_original.csv --step 5 --start 1 --end 299 \
  --visibility --camera 机位_近景

# q3 基线
blender -b scene.blend --python tools/skirt_cloth.py -- \
  --out base_q3_300.blend --start 1 --end 300 \
  --quality 3 --mass 0.2 --bending 1
blender -b base_q3_300.blend --python tools/blender_validate.py -- \
  --out val_base.csv --step 5 --start 1 --end 299 \
  --visibility --camera 机位_近景

# 15 mm
blender -b scene.blend --python tools/skirt_cloth.py -- \
  --out dist15.blend --start 1 --end 300 \
  --quality 3 --mass 0.2 --bending 1 --collision-distance 0.015
blender -b dist15.blend --python tools/blender_validate.py -- \
  --out val_dist15.csv --step 5 --start 1 --end 299 \
  --visibility --camera 机位_近景
```

## 9. 数据文件

本轮 CSV/日志在 `/tmp/opencode/c4b/`：

- `val_original.csv`、`val_base.csv`、`val_dist15.csv`
- `base_q3_300.log`、`dist15.log`、`pin20.log`、`q8_dist15.log`
- `pin20.blend` / `q8_dist15.blend` 未生成（未完成）
