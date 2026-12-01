# Blender 工具 · MMD Retarget Tools

路线 B（产品化）的第一个 MVP：把已经可用的 **M0–M2 + 头发物理** 做成
Blender 侧的一键入口，普通 MMD 用户不必手敲 CLI。

> 范围：身体重定向 + 头发物理 + 穿模报告。
> **不包含** C4-B 裙摆布料；裙摆仍是 `research/c4b` 实验分支。

## 1. 安装

### 从构建好的扩展 zip

```bash
python tools/build_blender_extension.py
# 产物：dist/mmd_retarget_tools-0.1.0.zip
```

GitHub Actions 也会构建并上传 artifact：`mmd_retarget_tools-extension`。

Blender 5.x：

1. `Edit > Preferences > Get Extensions`；
2. 右上角菜单 `Install from Disk...`；
3. 选 `dist/mmd_retarget_tools-0.1.0.zip`；
4. 确认启用 `MMD Retarget Tools`；
5. 3D View 右侧栏出现 `MMD Retarget` 标签。

命令行安装（headless）：

```bash
blender --command extension install-file -r user_default \
  dist/mmd_retarget_tools-0.1.0.zip -e
```

### 开发模式

不打包，直接把仓库的 `blender_addon/` 加到 Blender 的脚本路径，
或把整个仓库作为扩展安装。扩展里的 `runner.py` 会自动找：

- 扩展目录下的 vendored `mmd_retarget/`（打包版）；
- 仓库 `src/mmd_retarget`（开发版）。

## 2. 使用流程

1. 打开 Blender，3D View 右侧栏选 `MMD Retarget`；
2. 填：
   - **源模型 PMX**：动作原本的模型；
   - **动作 VMD**：要套的动作；
   - **目标模型 PMX**：要套动作的模型；
   - **输出目录**：默认 `//mmd_retarget_out/`；
   - 配置留空则用 `configs/retarget.json` / `configs/physics.json`；
3. 点 **运行重定向管线**；
4. 输出目录会生成：
   - `source_profile.json` / `target_profile.json`
   - `motion.json`（canonical）
   - `retargeted.vmd`（只重定向）
   - `final.vmd`（含头发物理）
   - `run.json`（参数/统计）
5. 点 **导入结果到当前场景** 预览；
6. 点 **验证结果（独立进程）** 生成 `report.csv` / `report.json`；
   或先把模型/动作导入当前场景，再点 **验证当前场景**。

验证在独立 Blender 进程里跑，不会因为 `import_model` 重置当前场景。

## 3. 30 分钟验收

目标：没有用过 CLI 的 MMD 用户，按本文能在 30 分钟内完成一次：

- [ ] 选好源模型 / 动作 / 目标模型；
- [ ] 运行管线成功，得到 `final.vmd`；
- [ ] 导入结果并在视口看到动作；
- [ ] 生成 `report.csv`，能说出 high 数量；
- [ ] 能打开 `run.json` 看到帧数、脚锁覆盖率、物理统计。

如果任何一步需要用户改 Python 或手敲 CLI，就算未达标。

## 4. 已知限制

- 只做身体重定向 + 头发物理，**不含裙摆布料**；
- 验证默认不带相机/可见性；需要可见性时填相机名；
- 文件级验证在独立进程里导入 PMX/VMD，不继承当前场景的灯光/相机；
- 目标模型/动作的骨骼命名差异仍可能导致语义映射缺失，面板会在
  `run.json` 的 `target_semantics` 里体现；
- 男性角色、裤装/长袍/铠甲等服饰大类尚未验证（见 `docs/STATUS.md` 第 6 节）；
- 4.2+ 扩展格式；旧版 Blender 需要手动改 `bl_info` 安装。

## 5. 下一步（路线 B）

1. 把 **验证当前场景** 的报告做成面板内可读的 summary（high/visible high）；
2. 加 profile 预览：显示 `mapped / semantic` 覆盖率，缺哪些骨；
3. 加预设下拉：默认 / 小体型 / 大体型 / 男性（待验证）；
4. 加安装包与图文教程；
5. 加无版权示例模型/动作的 30 分钟 walkthrough（不提交素材）。

## 6. 开发与测试

```bash
# 纯 Python 测试
pytest -q

# 构建扩展
python tools/build_blender_extension.py

# headless 安装
blender --command extension install-file -r user_default \
  dist/mmd_retarget_tools-0.1.0.zip -e
```

Blender 面板本身没有自动化 UI 测试；改动后至少做一次：

```bash
blender -b --python-expr "import bpy; bpy.ops.preferences.addon_enable(module='bl_ext.user_default.mmd_retarget_tools'); print(hasattr(bpy.types.Scene, 'mmd_retarget'))"
```
