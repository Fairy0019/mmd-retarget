# 阶段报告 39 · Blender 工具 MVP（产品化）

- 日期：2026-12-02
- 环境：Blender 5.0.1 headless / 2 vCPU，MMD Tools 4.5.14
- 范围：产品化路线的第一个可用 MVP（旧编号“路线 B”，与研究分支 B 无关）
- 结论：**Blender 面板 + 一键文件管线 + 独立进程验证可用**；
  C4-B 裙摆仍未包含。

---

## 1. 做了什么

### 1.1 纯 Python 文件级管线

新增 `src/mmd_retarget/pipeline.py`：

```text
源 PMX + 动作 VMD + 目标 PMX
  → source_profile.json / target_profile.json
  → motion.json（canonical）
  → retargeted.json / retargeted.vmd
  → final.json / final.vmd（含头发物理）
  → run.json（输入、输出、统计）
```

CLI 和 Blender 面板共用这一层，避免两边逻辑漂移。

### 1.2 Blender 扩展

`blender_addon/mmd_retarget_tools/`：

- 3D View 右侧栏 `MMD Retarget` 面板；
- 输入：源 PMX、动作 VMD、目标 PMX、输出目录、配置、morph 映射；
- 一键 **运行重定向管线**；
- **验证结果（独立进程）**：不重置当前场景；
- **验证当前场景**：对已导入模型/动作做检查；
- **导入结果到当前场景**：目标 PMX + final.vmd；
- 运行后显示语义覆盖率与缺失骨（薇斯纳：89/97，缺 8）；
- 验证后显示 `records / high / visible high / max`（未开可见性时显示 `—`）；
- 运行日志写入 Blender Text `MMD Retarget Log`。

### 1.3 构建

`tools/build_blender_extension.py` 生成：

```text
dist/mmd_retarget_tools-0.1.0.zip
  blender_manifest.toml
  __init__.py
  runner.py
  validate_runner.py
  mmd_retarget/   # vendored 包
  configs/
```

Blender 5.x 可从磁盘安装；headless 安装命令见
[`docs/BLENDER_TOOL.md`](../BLENDER_TOOL.md)。

## 2. 实测

### 2.1 面板一键管线

用薇斯纳 + 恋爱循环：

| 项 | 结果 |
|---|---|
| 输出 | `final.vmd`（5,640 帧） |
| `final.vmd` 大小 | 43 MB |
| `run.json` | 5.1 KB |
| 耗时 | 约 20 s（纯 Python，不含 Blender 导入） |
| 状态 | `完成：final.vmd（5640 帧）` |

### 2.2 独立进程验证

目标 PMX + final.vmd，0–299，step 20：

| 项 | 结果 |
|---|---|
| records | 61 |
| high | 7 |
| medium / low | 26 / 28 |
| max | 63.22 mm |
| 当前场景 | 未被重置 |
| 报告 | `report.csv` + `report.json` |

### 2.3 导入结果

| 项 | 结果 |
|---|---|
| 导入对象 | 3 |
| 帧范围 | 0–5639 |
| 耗时 | 约 83 s |
| 状态 | `已导入：final.vmd` |

### 2.4 当前场景验证

导入后直接验证：

| 项 | 结果 |
|---|---|
| records | 59 |
| high | 6 |
| max | 61.92 mm |
| 耗时 | 2.7 s（已导入场景） |

## 3. 已知限制

- **不含 C4-B 裙摆**；只做身体重定向 + 头发物理；
- 面板操作是阻塞的；5640 帧管线约 20s，验证/导入更久；
- 文件级验证在独立进程里导入模型，不继承当前场景相机/灯光；
- 没有 profile 覆盖率预览，缺语义骨要打开 `run.json` 看；
- 没有预设下拉、报告 summary、图文教程；
- 男性角色、裤装/长袍/铠甲等未验证；
- 还没有“普通用户 30 分钟”实测。

## 4. 下一步

1. ~~面板显示 `mapped/semantics` 和缺失骨~~（已做：89/97，缺 8）；
2. ~~验证报告在面板内显示 high/visible high~~（已做；未开可见性时显示 `—`）；
3. 预设下拉（默认/小体型/大体型/男性待验证）；
4. 图文教程 + 无版权示例；
5. 找一位没写过脚本的 MMD 用户做 30 分钟验收。

## 5. 复现

```bash
.venv/bin/python -m pytest -q                 # 103 passed
.venv/bin/python tools/build_blender_extension.py
blender --command extension install-file -r user_default \
  dist/mmd_retarget_tools-0.1.0.zip -e

# headless 跑面板 Operator
blender -b --python-expr "
import bpy
bpy.ops.preferences.addon_enable(module='bl_ext.user_default.mmd_retarget_tools')
s=bpy.context.scene.mmd_retarget
s.source_pmx='.../model.pmx'; s.motion_vmd='.../motion.vmd'
s.target_pmx='.../target.pmx'; s.output_dir='/tmp/mmd_out'
print(bpy.ops.mmd_retarget.run_pipeline())
"
```

数据和临时输出在 `/tmp/opencode/addon-check/`，不入库。
