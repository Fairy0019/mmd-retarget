# 项目状态 · v0.1.2

- 发布日期：2026-12-01
- 当前版本：`0.1.2`
- 一句话：**M0–M2 + M4 可用；M3 头发可用；裙摆 C4-B 未通过，未进入全片。**

> 标记约定：
> **未实现** = 还没有代码/功能；
> **未完成** = 有代码但没跑完/没达到验收；
> **未验证** = 有实现但缺实测；
> **已判负** = 实测后淘汰，不要再重复。

---

## 1. 可以直接用

| 能力 | 状态 | 证据 |
|---|---|---|
| VMD/PMX 读写、canonical、writer | ✅ | 103 测试；真实素材 round-trip |
| 比例缩放 / 脚锁 / 骨盆补偿 / 脊柱链 / 手臂 IK / twist | ✅ | 报告 16/18；真实 5,640 帧 |
| BVH 穿模、severity、CSV/JSON、可见性、缩略图、contact sheet | ✅ | 报告 11–13/16 |
| CLI 五个子命令 | ✅ | `skeleton / inspect / retarget / physics / validate` |
| 头发骨链 PBD | ✅ | 报告 17/22 |
| 平滑限速 | ✅ | 报告 35；最大步长 0.346→0.126 |
| 纯 Python 测试 CI | ✅ | GitHub Actions 3.11/3.12/3.13 |

## 2. 明确未实现 / 未完成

| # | 项 | 标记 | 现状 | 位置 |
|---|---|---|---|---|
| 1 | C4-B 300 帧验收通过 | **未完成** | 15mm 间距 high 59→50；原始 17，未达标 | 报告 36 |
| 2 | C4-B 全片 5,640 帧 | **未实现** | 300 帧都没过，不能跑全片 | 报告 34/36 |
| 3 | C4-B 视觉终验 | **未完成** | 只有抽帧/局部渲染，没有逐段人工验收 | 报告 34/36 |
| 4 | 长序列分段求解 / 锚定 | **未实现** | 报告 34 指出的后段漂移没有结构修复 | 报告 34 |
| 5 | 碰撞代理 30% 精度实验 | **未实现** | 当前默认 12% decimate；30% 未跑 | 报告 36 下一步 |
| 6 | self-collision 300 帧 | **未验证** | 只在 20 帧筛过，未跑 300 | 报告 36 |
| 7 | q8/q10 + 15mm 300 帧 | **未完成** | 本机 2 vCPU 跑到 271 帧后超时 | 报告 36 |
| 8 | Blender 端 CI | **未实现** | GitHub Actions 只跑纯 Python；Blender/MMD Tools 未上 CI | `.github/workflows/tests.yml` |
| 9 | 全片 Blender 穿模回归 | **未完成** | `tools/ci_physics.sh` 只覆盖 900 帧 | 报告 28 |
| 10 | C4-B 视觉/轮廓验收工具链 | **未完成** | 有 `render_acceptance.py`，未接入 C4-B 判定 | 工具已有，流程未定 |

### 已判负，不要重复

| 项 | 标记 | 结论 |
|---|---|---|
| C4-A 权重转移 | **已判负** | high 17=17，无收益（报告 27/34） |
| lower-body collision proxy | **已判负** | 20 帧就出现 4 条 leg-skirt high，max 45.49mm（报告 36） |
| pin 顶部 20% | **已判负/不稳定** | 545/3049 pin；20 帧 max 17.15；300 帧 42 分钟未完成 |
| 继续调 mass/bending/quality | **已判负** | 报告 34 五组参数矩阵，最好仍 high 20>17 |
| 裙摆骨链 PBD | **已判负** | 会把腿顶穿，默认关闭（报告 17/19/28） |

## 3. 需要换更快机器验证

> 本机：2 vCPU / 无 GPU。以下项目不是算法结论，是**算力不足**。

- [ ] **P0：q10/m0.02/b10 + `--collision-distance 0.015`，300 帧**
  - 目标：验证报告 34 的 high 20 能否降到 ≤17；
  - 预估：本机不可完成，需 ≥8 核或 GPU。
- [ ] **P1：q8/m0.02/b10 + 15mm，300 帧**
  - 本机 66 分钟未完成；换机复跑，和 q10 对比。
- [ ] **P2：碰撞代理 `--proxy-ratio 0.3` + 10–15mm，300 帧**
  - 报告 34 指出 12% decimate 太粗；提高精度但更慢。
- [ ] **P3：300 帧通过后，跑全片 5,640 帧**
  - 先 `--start 1 --end 300`，通过后再全片；不要直接全片。
- [ ] **P4：视觉抽帧 5–10 张**
  - 至少覆盖 161/206/261/296 这些后段帧；`render_acceptance.py --clay`。
- [ ] **P5：换机后重跑 `pytest -q` + 真实 5,640 帧 retarget**
  - 确认不是只有本机环境通过。

### 换机后执行顺序

```bash
# 0) 环境
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
pytest -q

# 1) q10 + 15mm
blender -b scene.blend --python tools/skirt_cloth.py -- \
  --out q10_dist15.blend --start 1 --end 300 \
  --quality 10 --mass 0.02 --bending 10 --collision-distance 0.015
blender -b q10_dist15.blend --python tools/blender_validate.py -- \
  --out q10_dist15.csv --step 5 --start 1 --end 299 \
  --visibility --camera 机位_近景

# 2) 通过后再全片；不通过先做代理精度/分段锚定
```

## 4. 发布范围（v0.1.2）

包含：

- `smooth_foot_lock` 30 次迭代上限修复；
- `dev` extra + 纯 Python GitHub Actions；
- C4-B 工具结构参数（碰撞间距/模式、pin 顶部、self-collision）；
- 骨链尾部无权重骨裁剪（117→103）；
- 报告 35（平滑）、报告 36（C4-B 结构实验）。

**不包含**：

- C4-B 300 帧通过；
- 全片裙摆布料；
- Blender 端 CI；
- v0.1.2 之外的模型/动作素材。

## 5. 路线选择（2026-12-01 04:19 CST）

> 经 2026-12-01 与 AI 的简单讨论，项目后续不再默认“继续死磕 C4-B”。
> 现在有两条明显不同的路线；决定：**先走 B，A 保留实验分支。**

### 路线 A：继续攻克技术难题

重点：

- **Rest Pose 适配**：不同模型的 rest/roll/骨长/权重差异；
- **裙摆物理**：C4-B 300 帧、全片、视觉终验；
- **长序列稳定性**：分段求解 / 锚定 / 漂移抑制；
- **跨模型泛化**：更多 PMX、体型、骨骼命名与拓扑。

定位：**研究分支**，不阻塞主线。建议分支名 `research/rest-pose`、
`research/c4b`、`research/cross-model`。

验收：C4-B 300 帧 high ≤ 原始 17；全片可复现；跨模型矩阵不劣于基线。

### 路线 B：转向产品化（优先）

把目前已经可用的 **M0–M2 + 头发物理** 做成更方便使用的 Blender 工具，
降低普通 MMD 用户的使用门槛。

交付：

- Blender 面板 / Operator：选模型、选动作、选配置 → 一键
  `retarget + physics + validate`；
- 自动生成 skeleton profile / canonical / 预设配置；
- 错误提示、日志、报告可视化（CSV/JSON/contact sheet）；
- 安装包、图文教程、无版权示例流程；
- 兼容 Blender 5.x + MMD Tools。

验收：普通 MMD 用户按教程 **30 分钟内**完成一次身体重定向 + 验收，
不需要手敲 CLI。

### 为什么先 B

- 身体重定向 + 验收链已经实际可用，价值已经成立；
- 裙摆只是单点难题，长期阻塞整个项目不划算；
- 产品化能先让用户用起来、收集真实反馈，再反哺 A；
- A 仍然保留，只是不再占据主线发布节奏。

### 分支与合并

- `main`：B 产品化主线；
- `research/*`：A 技术实验；只有通过 300 帧/全片/跨模型验收才合并；
- C4-B 不再作为 v0.1.x 的发布阻塞项。

## 6. 相关文档

- [报告 36：C4-B 结构实验](reports/36-c4b-structural.md)
- [报告 35：平滑迭代上限修复](reports/35-smoothing-cap.md)
- [C4 裙摆设计](design/C4-skirt.md)
- [v0.1.2 发布说明](releases/v0.1.2.md)
- [交接说明](HANDOFF.md)
