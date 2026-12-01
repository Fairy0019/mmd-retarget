# B3 · 顶部锚定（pin 20% / 30%）· 最后一次 B 尝试

- 日期：2026-12-01
- 分支：`research/b-cloth-rebuild`
- 目的：给裙摆加“形状记忆”，阻止 300 帧上爬/塌缩。

## 1. 做法

在 B2 的程序裙（连续单层、8 条 `QB_` 链）上：

- `--pin-top-ratio 0.2`：顶部 20% 全部 pin；
- `--pin-top-ratio 0.3`：顶部 30% 全部 pin；
- 其余同 B2：q5 / m0.2 / b1 / 碰撞 15 mm / 自碰撞 15 mm；
- 300 帧，step 1 + f300 近景。

## 2. 结果

| 版本 | pin 顶点 | leg | high | 可见 high | max | 保真度 mean |
|---|---:|---:|---:|---:|---:|---:|
| 程序裙刚性 | — | 16 | **16** | 8 | 54.73 | — |
| B2 无锚定 | 64/288 | 508 | 340 | 158 | 76.15 | 43.8 mm |
| pin 20% | 64/288 | 508 | **340** | 158 | 76.15 | 43.8 mm |
| pin 30% | 96/288 | 204 | **158** | 101 | 63.52 | 33.6 mm |

注意：pin 20% 与 B2 完全一致——顶部 20% 正好被 `Q_0` 权重覆盖，
没有新增任何 pin；pin 30% 才多钉了一行（32 个顶点）。

## 3. 判读

- pin 30% 把 high 从 340 降到 158、保真度从 43.8 降到 33.6 mm，
  **方向有效，但远远不够**；
- f300 近景仍然缩短、折叠，裙摆堆在大腿根；
- 继续加大 pin 只会让裙子变成“刚体 + 一小段布料”，失去布料意义。

## 4. 结论（按约定降级）

B 线连续三次未通过（B1 66、B2 340、B3 158；刚性基线 16）。
按 `docs/PLAN.md` 的规则：

- **B 降为副线**，不再阻塞出片；
- **A 转主线**：模型间隙 + 刚性裙/简单二级运动；
- C（`research/qbone`）保持独立；
- “加长到膝下”作为研究方向备注保留在
  [`B-cloth-rebuild.md`](../design/B-cloth-rebuild.md)，
  用于以后验证“裙长是否关键变量”，不进入当前主线。

## 5. 复现

```bash
blender -b 程序裙变体.blend --python tools/skirt_cloth.py -- \
  --out b3_pin30.blend --start 1 --end 300 \
  --quality 5 --mass 0.2 --bending 1 \
  --collision-distance 0.015 --self-collision \
  --bones QB_ --materials 裙 --material-exact --pin-top-ratio 0.3
```
