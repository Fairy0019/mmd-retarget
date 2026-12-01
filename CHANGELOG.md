# Changelog

## Unreleased — `research/c4b`

- 修复 **bug 012**：`--collision-distance` / `--self-collision` 写错了对象
  （`ClothSettings` 无 `collision_settings`），从工具第一版起就是空开关；
  历史“5 mm / 15 mm”结论作废（报告 34/36）
- 修复 **bug 013**：裙片是 21 个互不相连的岛，17 个没有 pin，布料在 2 秒内
  被重力拉散（包围盒 0.33→8.09 单位）；同时 MMD 网格分裂顶点未焊接。
  修复后 60 帧保真度 100→24 mm（报告 37）
- `_apply_collision_settings` 每次打印读回值；取不到结构直接报错；
  新增 3 条纯 Python 回归测试
- `skirt_cloth` 采样结束后统一写键，消除“边采样边写 Q 键 → 反向驱动
  布料代理”的反馈环
- 新增 **逐骨 Kabsch** 烘焙（绕骨头拟合顶点簇），60 帧保真度 24→18 mm；
  新增 `--fidelity` 诊断、`--stiffness`、`--friction`、`--self-distance`、
  `--collision-thickness`、`--no-collision`、模拟包围盒日志
- 路径 1/2 结论：皱缩由“裙摆离腿太近”驱动；自间距/厚度/pin/分段都不能
  同时满足裙长与不穿腿（报告 37 §12–13）
- 阶段性试验（报告 38）：裙摆外扩 2.5 cm，**不加布料**时 step 1 high
  77→20；加布料反而 165。模型间隙是刚性裙主导因素，布料管线本身是瓶颈
- 新增 `--segment` / `--segment-blend` 长序列分段/锚定；300 帧未通过
  （报告 37）
- 本机 Blender 5.2.2 复跑 q10 300 帧（约 5.5 分钟）；服务器报告 34
  的 q10 数字无法复现（报告 37）
- 测试：**108 passed**

## 0.1.2 — 2026-12-01

- 新增 `tools/skirt_cloth.py`：裙摆布料代理 → Q 骨烘焙（C4-B）
- 避开 `bake_all` 连带烘焙 447 刚体 5640 帧 cache 的坑
- 5 帧冒烟通过；300 帧验收未通过（报告 34），不进入全片
- C4-B 工具新增结构参数：`--collision-distance` / `--collision-mode` /
  `--pin-top-ratio` / `--self-collision`；裁掉链尾无权重骨（117→103）；
  采样进度与耗时日志（报告 36）
- C4-B 结构实验：15mm 间距 high 59→50，仍未达原始 17；pin20/q8 在本机
  300 帧未完成；不进入全片（报告 36）
- 修复 `smooth_foot_lock` 固定 30 次迭代上限：真实 5,640 帧动作
  最大步长 0.346 → 0.126（限速 0.130），报告 35
- `pyproject.toml` 增加 `dev` extra（pytest），README 安装命令可用
- 测试：**103 passed**
- 发布说明：[`docs/releases/v0.1.2.md`](docs/releases/v0.1.2.md)；
  未完成/换机清单：[`docs/STATUS.md`](docs/STATUS.md)

## 0.1.1 — 2026-10-25

补齐报告 19 的缺口，并完成服务器侧验收：

- 头发分组（side/back 独立参数）；验收 high 0=0、≥5 mm 76<82
- 根运动合并 `グルーブ` / `全ての親`；修 bug 008（纯 グルーブ 丢根）
- morph 映射（`--morph-map`）；验收 2,305 帧目标名
- VMD 非线性插值保留；验收 25,973/25,973 键字节一致
- `tools/render_acceptance.py` 视觉验收 + `--clay`；10 张 / 0 黑图
- `tools/skirt_reweight.py` + `docs/design/C4-skirt.md`（C4-A，实测无收益）
- `tools/ci_physics.sh` 物理回归；900 帧基线 + diff 门槛
- `tools/cross_model_matrix.py`；薇斯纳→Lumine 真实跨模型验证（high 285→206）
- 修 bug 009（`physics --skirt` 空开关）
- 测试：**102 passed**

## 0.1.0 — 2026-10-24

首个可发布版本：M0–M4 主链路打通。

- M0：VMD/PMX 无损读写、skeleton profile、canonical motion、VMD writer
- M1：比例缩放、承重/脚锁、骨盆补偿、脊柱链、手臂两骨 IK + 间隙、twist、锚定平滑
- M2：Blender BVH 穿透检测、severity、CSV/JSON、多机位/多点可见性、
  缩略图、HTML contact sheet、回归 diff + CI 门槛
- M3：头发骨链 PBD 启用；裙摆骨链为实验特性（默认关闭，见报告 17）
- M4：CLI 五个子命令、`configs/` 模板、`docs/QUICKSTART.md`、
  `tools/demo_pipeline.sh`、`python -m mmd_retarget`
- 测试：95 passed

## 0.0.4 — 2026-10-24

- 新增 `physics` 子命令与骨链 PBD（头发启用，裙摆负结果）
- 报告 17

## 0.0.3 — 2026-10-24

- M1 stage 5：手臂间隙约束、twist 恢复、骨盆诊断
- M2 stage 4：部位规则配置、多点可见性、多机位、contact sheet
- 跨模型（薇斯纳 → Lumine）首次跑通
- Bug 复盘库（7 份）

## 0.0.2 — 2026-10-23

- M0 数据层完成；报告 01–04

## 0.0.1 — 2026-10-23

- 设计文档 + CLI 骨架
