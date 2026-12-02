# A1 · 裙摆 +2.5 cm 无布料基线

- 日期：2026-12-02
- 分支：`research/a-rigid-skirt` @ `badef54`
- Blender：**5.2.2 LTS**（build 2026-09-15）
- MMD Tools：4.5.14
- 资产：`mmd-vision/scenes/薇斯纳_恋爱循环_修复版_裙摆测试.blend`
  （由原资产复制后现场生成，未入库）
- 验证：`step 1 / 1–300 / 机位_近景 / visibility`

## 1. 生成

```bash
cp "scenes/薇斯纳_恋爱循环_修复版.blend" \
   "scenes/薇斯纳_恋爱循环_修复版_裙摆测试.blend"

blender -b "scenes/薇斯纳_恋爱循环_修复版_裙摆测试.blend" \
  --python tools/expand_skirt.py -- --amount 0.025
```

日志关键行：

```text
SKIRT 3049
AXIS -0.0000 -0.0653  z 0.7072..1.0358 keys=True
SAVED ... moved 3049
```

## 2. 结果

CSV：[`variant_orig_s1.csv`](a01/variant_orig_s1.csv)

| 指标 | 参考（本机 5.2.2） | 本轮 | 差异 |
|---|---:|---:|---:|
| leg-skirt 记录 | 113 | **113** | 0 |
| high | 20 | **20** | 0 |
| 可见 high | 20 | **20** | 0 |
| max | 60.84 mm | **60.84 mm** | 0.00 |
| mean | — | 25.45 mm | — |

- high 帧：`254, 260, 261, 262, 263, 264, 265, 266, 267, 268, 269`
- 最大深度：f268 `leftLeg` 60.837 mm
- 可见 high 统计：18 条 `yes` + 2 条 `partial`（f264/f265 左腿），
  按“非 no”计为 **20**；如果只数 `yes` 则是 18。

## 3. 判定

**通过（复现）**：四项指标与参考完全一致，差异 0。

A1 是基线，不是“干净终版”——仍有 20 条 leg-skirt high，
集中在 f254–f269 的抬腿段。它可以作为 A2 的对照基线。

## 4. 近景

- [`variant_00100.png`](a01/variant_00100.png)
- [`variant_00300.png`](a01/variant_00300.png)

渲染：Cycles CPU，700×700，16 samples，f100/f300。
f100/f300 裙摆轮廓自然，没有明显贴腿、炸开或缩到腰。

> 说明：计划里的默认 EEVEE 在 headless 下报 EGL_BAD_MATCH，无法出图；
> 本轮改用 Cycles CPU。复制的测试 .blend 里贴图路径原本指向
> `//../../root/mmd-vision/assets/...`，在本机不存在；只在该测试副本里
> 重映射到 `/tmp/opencode/mmd-vision/assets/`，原资产未改。
> 这只影响渲染颜色，不影响几何/验证 CSV。

## 5. 复现

```bash
blender -b "scenes/薇斯纳_恋爱循环_修复版_裙摆测试.blend" \
  --python ../mmd-retarget/tools/blender_validate.py -- \
  --out variant_orig_s1.csv --step 1 --start 1 --end 300 --visibility

blender -b "scenes/薇斯纳_恋爱循环_修复版_裙摆测试.blend" \
  --python tools/render_closeup.py -- \
  --out renders/a1 --frames 100,300 --tag variant \
  --engine CYCLES --samples 16
```

测试 .blend 未入库；按上面命令可重建。
