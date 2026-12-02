# A2 · 裙摆腿骨辅助权重 0.4

- 日期：2026-12-02
- 分支：`research/a-rigid-skirt` @ `badef54`
- Blender：**5.2.2 LTS**（build 2026-09-15）
- MMD Tools：4.5.14
- 输入：A1 的 `..._裙摆测试.blend`
- 输出测试资产：`..._腿权040.blend`（未入库）
- 验证：`step 1 / 1–300 / 机位_近景 / visibility`

## 1. 生成

```bash
cp "scenes/薇斯纳_恋爱循环_修复版_裙摆测试.blend" \
   "scenes/薇斯纳_恋爱循环_修复版_腿权040.blend"

blender -b "scenes/薇斯纳_恋爱循环_修复版_腿权040.blend" \
  --python tools/add_leg_weights.py -- --max-weight 0.4
```

日志关键行：

```text
LEGS ['足.L', '足.R'] x 0.076 -0.076
SKIRT 3049 z 0.707..1.036 cx -0.000
AFFECTED 1604 / 3049, max leg weight 0.400, dry_run=False
```

`AFFECTED 1604/3049` 与参考的 ~1600 一致。

## 2. 结果

CSV：[`leg040_s1.csv`](a02/leg040_s1.csv)

| 指标 | A1 基线 | A2 参考（0.4） | 本轮 0.4 | 与参考差异 |
|---|---:|---:|---:|---:|
| leg-skirt 记录 | 113 | 65 | **63** | -2 |
| high | 20 | 19 | **19** | 0 |
| 可见 high | 20 | 19 | **19** | 0 |
| max | 60.84 mm | 55.98 mm | **55.44 mm** | -0.54 mm |
| mean | 25.45 mm | — | 27.57 mm | — |

- high 帧：`254, 261, 262, 263, 264, 265, 266, 267, 268, 269`
- 可见 high：16 条 `yes` + 3 条 `partial`（f264/f265 左腿等），
  按“非 no”计为 **19**；只数 `yes` 则是 16。
- 相对 A1：**new 1**（f254 leftLeg）、**fixed 2**（f254 rightLeg、f260 leftLeg）、
  common 18；净 high -1。
- 最大深度从 60.84 降到 55.44 mm。

## 3. 判定

**通过（在 ±3 条容差内）**：

- leg-skirt 63 vs 65：-2，容差内；
- high 19 = 19，可见 high 19 = 19；
- max 55.44 vs 55.98：-0.54 mm，容差内；
- 视觉 f100/f300 没有明显“裙摆被腿拉出尖角/贴腿/炸开”。

A2 0.4 达到当前验收口径（high ≤20、可见 high ≤20、max ≤60.84），
可作为新的刚性裙候选基线；但仍剩 19 条 high，不是最终干净版。

> 2026-12-03 补：high 帧（f254–f269）视觉闸门已做，见
> [`a03-high-frame-visual.md`](a03-high-frame-visual.md)。结论为通过，
> 仅 f254 左裙摆轻微跟腿，无炸开/尖角。

> 2026-12-03 全片 step 5 抽检：A1 high 122 → A2 68（new 10 / fixed 64），
> 仍剩 68 条 high，不能直接收片；见
> [`a04-full-film.md`](a04-full-film.md)。

## 4. 近景

- [`leg040_00100.png`](a02/leg040_00100.png)
- [`leg040_00300.png`](a02/leg040_00300.png)

渲染：Cycles CPU，700×700，16 samples，f100/f300。
与 A1 对应帧相比，裙摆轮廓基本一致，没有明显被腿拉扯的尖角。

> 说明：计划默认 EEVEE 在 headless 下 EGL 失败，本轮用 Cycles CPU；
> 测试副本的贴图路径已在 A1 阶段重映射，原资产未改。

## 5. 复现

```bash
blender -b "scenes/薇斯纳_恋爱循环_修复版_腿权040.blend" \
  --python ../mmd-retarget/tools/blender_validate.py -- \
  --out leg040_s1.csv --step 1 --start 1 --end 300 --visibility

blender -b "scenes/薇斯纳_恋爱循环_修复版_腿权040.blend" \
  --python tools/render_closeup.py -- \
  --out renders/a2 --frames 100,300 --tag leg040 \
  --engine CYCLES --samples 16
```

测试 .blend 未入库；按上面命令可重建。
