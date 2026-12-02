# 40 · Blender 插件 5.2.2 冒烟验收

- 日期：2026-12-02
- 分支：`main`
- 对象：Blender 工具 MVP（报告 39）
- 环境：Blender 5.2.2 LTS（Python 3.13.13）+ MMD Tools 4.5.14
- 结论：**构建、安装、注册、vendored 管线、独立验证进程全部可用**；
  面板按钮的人工点击流程尚未验收。

---

## 1. 构建与安装

```bash
python tools/build_blender_extension.py
# -> dist/mmd_retarget_tools-0.1.0.zip (86 KB)

blender --command extension install-file -r user_default \
  dist/mmd_retarget_tools-0.1.0.zip -e
# STATUS Installed "mmd_retarget_tools"
```

注册检查：

```
CHECK (True, True)
OPS True
```

## 2. vendored 管线（Blender 5.2.2 内置 Python）

在 Blender 里启用插件后导入 `mmd_retarget`，确认加载的是扩展目录里的
vendored 包：

```
PKG ...\extensions\user_default\mmd_retarget_tools\mmd_retarget\__init__.py
```

用 150 帧的截断动作跑完整管线（源/目标同一模型，含头发物理）：

| 项 | 结果 |
|---|---|
| 耗时 | 1.7 s |
| 帧数 | 149 |
| 输出骨帧 | 10,619 |
| 语义覆盖 | 89/97（缺 8，与 5.0.1 一致） |
| 输出 | `final.vmd` / `final.json` / `run.json` |

## 3. 独立验证进程

```bash
blender -b --python blender_addon/mmd_retarget_tools/validate_runner.py -- \
  --model 薇斯纳.pmx --motion motion_150.vmd \
  --out val.csv --step 10 --start 0 --end 149 --visibility
```

```
[validate] parts: ... skirt=2271 ...
[validate] done: 56 records (0.7 s)
```

CSV 表头与既有 validate 一致（frame/part/depth/visible/severity）。

## 4. 新增测试

`tests/test_addon_build.py`：构建 zip 并断言包含 `blender_manifest.toml`、
`__init__.py`、`runner.py`、`validate_runner.py`、vendored `mmd_retarget/`、
`configs/`。main 测试从 103 增至 **104 passed**。

## 5. 未覆盖

- 面板按钮的人工点击流程（选文件 → 运行 → 导入结果）未在 5.2.2 UI 里点过；
- 只做了“自己重定向到自己”，未在 5.2.2 上跑跨模型；
- 插件仍有约 1,300 行没有单元测试，目前只有构建冒烟。

## 6. 建议

MVP 在 5.2.2 上可用，产品化可以继续，但不阻塞研究主线：

1. 先回 A1（模型间隙基线），把出片链路打通；
2. 产品化下次再做：预设下拉、跨模型冒烟、面板点击验收。
