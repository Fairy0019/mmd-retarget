# 阶段报告 35 · 平滑迭代上限修复

- 日期：2026-11-26
- 基线：`dc09a39`（v0.1.2 开发快照）
- 范围：`src/mmd_retarget/retarget.py` 的 `smooth_foot_lock`、CLI 输出、测试
- 结论：修复固定 30 次迭代上限；真实 5,640 帧动作最大步长
  **0.346 → 0.126**（限速 0.130），测试 **103 passed**。

---

## 1. 问题

用薇斯纳 + 恋爱循环 5,640 帧实跑 `retarget`，CLI 输出：

```
smooth    : max step 2.744 -> 0.346 units/frame (limit 0.130)
```

最大步长仍然超过限速，但命令没有报错。报告 10 的验收结论是
“全片最大步长 ≤ 限速”，当前 HEAD 已不成立。

根因在 `smooth_foot_lock`：

```python
for _ in range(30):
```

每轮最多丢弃一个锁定窗口；真实动作需要丢弃 **78** 个窗口。
30 轮之后循环结束，后面的间隙仍按原始长度做过渡，步长超过限速。
`unresolved_runs` 字段虽然存在，但从未增加，失败因此是静默的。

## 2. 修复

1. 迭代上限改为 `len(kept) + 1`：每轮最多丢一个窗口，
   `len(kept)` 轮足够处理完，不再依赖魔数；
2. 找不到可丢弃窗口时，`unresolved_runs += 1`，不再静默；
3. CLI 输出增加 `unresolved` 计数；若 `max_after > rate * 1.001`
   或仍有未解决间隙，向 stderr 打 warning。

## 3. 回归测试

新增 `test_foot_lock_smoothing_handles_more_than_30_drops`：

- 80 个锁定窗口，每隔一个需要丢弃，旧代码在第 30 个窗口处停住；
- 断言 `dropped_smoothing > 30`、`unresolved_runs == 0`、
  `max_after <= rate`。

旧代码失败（`assert 30 > 30`），修复后通过。

## 4. 真实动作前后对比

| 指标 | 修复前 | 修复后 |
|---|---:|---:|
| 最大步长 | 0.346 | **0.126** |
| 限速 | 0.130 | 0.130 |
| 丢弃窗口 | 76 | 78 |
| 脚锁 | 115 窗口 / 1,800 帧（16.0%） | 113 窗口 / 1,785 帧（15.8%） |
| 平均滑步 | 0.0320 | 0.0323 |
| 测试 | 102 passed | **103 passed** |

多丢 2 个窗口换来限速达标，符合报告 10 的取舍：
**宁可少锁，也不要在窗口边界瞬移。**

## 5. 复现

```bash
mmd-retarget skeleton 薇斯纳.pmx -o vesna.json
mmd-retarget inspect 恋爱循环.vmd -p vesna.json -o motion.json
mmd-retarget retarget motion.json -s vesna.json -t vesna.json \
  -o out.vmd -c configs/retarget.json

.venv/bin/python -m pytest -q
# 103 passed
```

## 6. 仍未做

- 裙摆 C4-B 300 帧验收仍未通过（报告 34），不进入全片；
- Blender 端穿模/视觉验收未在本轮复跑（环境没有 Blender）；
- v0.1.2 仍未打 tag，本轮是开发快照上的修复。
