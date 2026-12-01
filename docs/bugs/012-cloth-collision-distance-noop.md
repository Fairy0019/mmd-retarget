# 012 · `skirt_cloth` 的 `--collision-distance` / `--self-collision` 是空开关

| 项 | 内容 |
|---|---|
| 日期 / 状态 / 严重度 | 2026-12-01 · 已修 · **高** |
| 发现方式 | 1 mm 与 50 mm 两个极端值的 20 帧结果 Q 骨哈希完全相同 |
| 修复提交 | `research/c4b` 本轮提交 |
| 相关报告 | `docs/reports/34-c4b-300.md`、`36-c4b-structural.md`、`37-c4b-segmentation.md` |

## 现象

```bash
blender -b scene.blend --python tools/skirt_cloth.py -- \
  --out a.blend --start 1 --end 20 --quality 1 --collision-distance 0.001
blender -b scene.blend --python tools/skirt_cloth.py -- \
  --out b.blend --start 1 --end 20 --quality 1 --collision-distance 0.05
```

两个 .blend 里所有 `Q_*` 旋转关键帧的哈希相同（`9344a51b…`）。
1 mm 和 50 mm 不可能产生逐位相同的结果，说明参数没有生效。

300 帧层面：`q10/m0.02/b10` 在 5 mm 与 15 mm 下的
leg-skirt 记录（96）、high（54）、max（65.01）、mean（33.98）、
high 帧列表全部相同。

## 根因

```python
s = mod.settings                       # ClothSettings
cs = getattr(s, "collision_settings", None)   # 永远 None
if cs is not None:                     # 直接跳过，无警告
    ...
```

`collision_settings` 挂在 **ClothModifier** 上，不在 `ClothSettings` 上：

```python
>>> bpy.types.ClothSettings.bl_rna.properties.keys()
# 没有 collision_settings
>>> mod.collision_settings.distance_min
0.015
```

`getattr(..., None)` + `if cs is not None` 把编程错误变成了静默 no-op。
`_setup_cloth` 里其余属性都有 `except` 打印警告，唯独这里连警告都没有。

## 验证（修复前）

最小场景（平面布料 + 球体碰撞）确认正确的属性是有效的：

| 写法 | 结果 |
|---|---|
| `cl.settings.collision_settings` | `AttributeError` |
| `cl.collision_settings.distance_min = 0.001` | 最低点 z = 0.5996 |
| `cl.collision_settings.distance_min = 0.050` | 最低点 z = 0.6680 |

差距 ≈ 68 mm，与间距差 49 mm 加碰撞厚度同量级，行为正确。

## 修复

```python
def _apply_collision_settings(mod, distance, self_collision):
    cs = getattr(mod, "collision_settings", None)
    if cs is None:
        cs = getattr(getattr(mod, "settings", None), "collision_settings", None)
    if cs is None:
        raise RuntimeError("cloth modifier has no collision_settings")
    cs.distance_min = distance
    cs.use_self_collision = self_collision
    print(f"[cloth] collision distance {cs.distance_min:.4f}, ...")
```

取不到就抛错，不再静默；每次运行打印读回值，日志里能直接核对。

## 波及面

**所有历史布料结果实际都跑在 Blender 默认 15 mm 上**——这个开关从
`98ea873`（工具第一版）起就存在且一直是空操作。

| 位置 | 影响 |
|---|---|
| 报告 34 调参矩阵 | 各配置的“间距”列不存在；全部是 15 mm |
| 报告 36 “15 mm high 59→50” | **无效结论**。baseline 与 15 mm 两组实际同配置，差异另有来源 |
| 报告 36 20 帧筛选“15 mm 无变化” | 与空开关一致 |
| 报告 37 q10 复跑 | 我写的“5 mm vs 15 mm 差异”解释错误，已改 |
| `--self-collision` | 同样从未生效；报告 36 “self-collision 早期无变化、更慢”需重测 |

服务器报告 34 的 `q10/m0.02/b10` 是 leg 44 / high 20，本机同一配置
（同为 15 mm）是 leg 96 / high 54。这条差异**不能**用间距解释，
目前未复现，暂按“历史数字不可比”处理。

## 回归测试

`tests/test_skirt_cloth.py`

- `test_collision_settings_live_on_modifier`：真实布局（在 modifier 上）能写入；
- `test_collision_settings_fallback_on_settings`：兼容旧布局；
- `test_collision_settings_missing_raises`：取不到必须报错，不允许静默。

纯 Python 假对象，不需要 bpy；`pytest` 从 103 增至 106。

## 教训

- **`getattr(x, name, None)` + 静默跳过 = 参数接线错误的温床**；关键参数取不到应报错；
- 参数生效性要用**极端值 A/B** 验证（1 mm vs 50 mm），不要只看“数值有变化”；
- 带 `default=` 的 CLI 参数必须打印读回值，日志才对得上；
- 报告里的“某参数有改善”必须能用一个独立 A/B 复现，否则可能只是两次运行的噪声。
