# A4 · A1/A2 全片 5,640 帧稳定性抽检

- 日期：2026-12-03
- 分支：`research/a-rigid-skirt` @ `34c7a2f`
- Blender：**5.2.2 LTS**
- 范围：A1（+2.5 cm 刚性裙）vs A2（+0.4 腿权）
- 验证：`step 5 / 1–5640 / 机位_近景 / visibility`
- 结论：**A2 明显优于 A1，但仍剩 68 条 high**；
  300 帧通过不等于全片干净，A2 还不是最终版。

---

## 1. 口径

- 全片 5,640 帧，step 5 → 1,128 个采样帧；
- 只统计 `leg-skirt`；
- 可见 high 按“非 no”计（`yes` + `partial`）；
- 这不是 step 1，不能直接和 A1/A2 的 300 帧 step 1 数字横向比较；
  只能和同一 step 5 的 A1 对照。

## 2. 结果

| 指标 | A1（无腿权） | A2（腿权 0.4） | 差异 |
|---|---:|---:|---:|
| records | 3,793 | 3,676 | -117 |
| leg-skirt | 483 | 365 | -118 |
| high | **122** | **68** | **-54** |
| 可见 high | 109 | 64 | -45 |
| max | 69.12 mm | 66.69 mm | -2.43 mm |
| mean | 23.41 mm | 19.82 mm | -3.59 mm |

相对 A1：**fixed 64 / new 10 / common 58**，净减少 54 条 high。

### 2.1 分段分布

| 帧段 | A1 high | A2 high |
|---|---:|---:|
| 0–999 | 9 | 5 |
| 1000–1999 | 30 | 19 |
| 2000–2999 | 15 | 11 |
| 3000–3999 | 30 | 16 |
| 4000–4999 | 24 | 10 |
| 5000–5639 | 14 | 7 |

A2 在每个 1000 帧段都减少，改善不是局部的。

### 2.2 新增 high

A2 相对 A1 新增 10 条，帧号：

```text
1221, 1461, 1756, 3141, 3676, 3686, 4721, 4766, 4816, 5061
```

这些是下一轮视觉检查的重点；它们可能来自腿权把裙摆带向腿，
也可能是 A1 原本隐藏的穿模被腿权改变了遮挡关系。

## 3. 判定

**部分通过 / 不能收片**：

- 全片 high 122 → 68，方向明确正确；
- 但仍剩 68 条 high、64 条可见 high，远未到“干净”；
- 300 帧 step 1 的“high 19”只代表开头样本，不能代表全片；
- A2 0.4 可以继续作为 A 线基线候选，但不能直接作为最终出片版本。

## 4. 下一步

1. ~~先看 10 个 new high 帧~~ **已完成**：
   [a05-new-high-visual.md](a05-new-high-visual.md)；f4721/f4766/f1221
   可见粘腿/拉扯，A2 0.4 **不直接收片**；
2. **优先试 0.35 腿权全片 step 5**，重点看这三帧是否减轻；
3. 如果 0.35 仍粘腿，再试 0.3 或局部权重遮罩，而不是直接上 A3；
4. A3 弹簧骨仍暂缓，A4 轻量物理不优先。

## 5. 数据

- [`variant_full_s5.csv`](a04/variant_full_s5.csv)（A1）
- [`leg040_full_s5.csv`](a04/leg040_full_s5.csv)（A2）
- 测试 `.blend` 未入库。

## 6. 复现

```bash
# A1
blender -b "scenes/薇斯纳_恋爱循环_修复版_裙摆测试.blend" \
  --python ../mmd-retarget/tools/blender_validate.py -- \
  --out variant_full_s5.csv --step 5 --start 1 --end 5640 --visibility

# A2
blender -b "scenes/薇斯纳_恋爱循环_修复版_腿权040.blend" \
  --python ../mmd-retarget/tools/blender_validate.py -- \
  --out leg040_full_s5.csv --step 5 --start 1 --end 5640 --visibility
```
