# C4-B 长序列分段/锚定（research/c4b）· 300 帧试验

- 日期：2026-12-01
- 分支：`research/c4b`
- 工具：`tools/skirt_cloth.py` 新增 `--segment` / `--segment-blend`
- 结论：**分段没有通过验收**；可见 high 17→15，但总 high 17→31、max 变差。

---

## 1. 做法

- 每 `--segment N` 帧重建一次布料代理，从当前帧的身体姿态重新开始；
- 段首 `--segment-blend B` 帧与上一段末帧的 Q 骨旋转做 slerp 交叉淡入；
- 目的：阻断报告 34 观察到的“后半段累积褶皱/贴腿”。

## 2. 冒烟

30 帧 / segment 10 / blend 4 / quality 1：

```
segment 1..10 / 11..20 / 21..30
wrote 3090 bone keys
proxies removed
```

链路正常。

## 3. 300 帧结果（quality 3 / segment 60 / blend 10）

本机耗时约 **9 分钟**（服务器 2 vCPU 未能完成 q8/q10 同类任务）。

| 指标 | 原始 | 分段布料 |
|---|---:|---:|
| leg-skirt 记录 | 45 | 51 |
| high | **17** | **31** |
| visible high | 17 | **15** |
| max | 58.57 mm | 69.08 mm |
| mean | 23.14 mm | 35.95 mm |

high 帧分布：

```
原始: 76,106,116,161,196,201,206,256,261,271
分段: 31,36,41,46,51,56,61,141,151,156,161,166,171,176,181,186,
      221,231,236,261,271,276,281,286
```

## 4. 判读

**分段确实修掉了一部分原始 high**：76/106/116/196/201/206/256 不再出现。

但它引入了两类新 high：

1. **段内前段（31–61）**：布料从 rest 重新开始时需要时间稳定；
2. **段中后段（141–186、221–286）**：重置只换了几何起点，没有携带上一段的
   布料状态，褶皱/贴腿仍然重新累积。

可见 high 从 17 降到 15，说明“看得见的穿模”略有改善；但总 high 和深度变差，
不能算通过。

## 5. 下一步（按优先级）

1. **状态携带**：新段用上一段末帧的布料形状初始化（而不是 rest），
   只清速度/约束，不清形状；
2. **段首 warmup**：每段先模拟 B 帧再采样，丢弃稳定期；
3. **形状锚定**：每隔 N 帧把布料顶点向 rest-offset 拉一小步（需要改 cache 或
   在采样前重建）；
4. 以上任一方案 300 帧 high ≤17 再谈全片。

## 6. q10 / 15mm 300 帧（本机复跑）

配置：`--quality 10 --mass 0.02 --bending 10 --collision-distance 0.015`，无分段。

| 项 | 数值 |
|---|---:|
| 采样耗时 | 346 s（总计约 6 分钟） |
| leg-skirt 记录 | 96 |
| high | **54** |
| 可见 high | 27 |
| max | 65.01 mm |
| mean | 33.98 mm |

服务器报告 34 的同一配置是 high 20 / max 50.41。差异很大，报告 36 已指出
**Blender 5.0.1 与 5.2.2 的布料求解结果不同**；本机是 5.0.1，服务器是 5.2.2。
因此：

- 本机确实**能跑完**服务器跑不完的 300 帧（6 分钟 vs 66 分钟超时）；
- 但跨版本数字不能直接比较，C4-B 的调参必须在**固定 Blender 版本**下做。

## 7. 复现

```bash
blender -b scene.blend --python tools/skirt_cloth.py -- \
  --out cloth_seg300.blend --start 1 --end 300 \
  --quality 3 --segment 60 --segment-blend 10

blender -b cloth_seg300.blend --python tools/blender_validate.py -- \
  --out seg.csv --step 5 --start 1 --end 300 --visibility
```
