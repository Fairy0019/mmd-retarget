# 交接说明

> 状态：**v0.1.2（2026-12-01）· M0–M2 完成，M3 头发可用，C4-B 300 帧未通过，M4 发布**。
> **未完成项与换机验证清单：见 [`docs/STATUS.md`](STATUS.md)。**
> M1：比例、承重、分窗脚锁、骨盆补偿、锚定平滑、脊柱链、手臂两骨 IK、间隙约束、twist。
> M2：BVH 深度、severity、回归门槛、多机位/多点可见性、缩略图、contact sheet、
> 可配置部位规则。
> M3：头发骨链 PBD（侧/后分组）；裙摆 C4-A 权重工具（验收未通过）+
> C4-B 布料代理 `tools/skirt_cloth.py`（5 帧冒烟通过，300 帧验收未通过，见报告 34）。
> M4：CLI/配置/QUICKSTART/demo/视觉验收。

## 1. 环境

| 项 | 版本 / 位置 |
|---|---|
| Python | 3.12（本机 `.venv`，`uv venv --python 3.12`） |
| 依赖 | `numpy`、`pytest`（`pip install -e ".[dev]"`） |
| Blender | 5.2.2 LTS（M1 需要；`blender -b --python ...` 可用） |
| 素材 | `/root/mmd-vision/assets/`（私有，**不入库**） |

```bash
.venv/bin/python -m pytest -q          # 103 passed
.venv/bin/python tools/bench_vmd.py    # 140×5640, 约 3.4s
```

## 2. 已完成（M0 + M1 stage 1/2）

```
src/mmd_retarget/
├── vmd.py        VMD 读写，字节级 round-trip，插值解码
├── pmx.py        PMX 2.0/2.1 最小集，骨骼/权重/材质/morph
├── skeleton.py   语义映射 + profile（rest/limits/colliders/morphs）
├── canonical.py  VMD → canonical，接触段检测（源骨架 FK）
├── parts.py      部位规则（左右前缀/后缀、材质、pair）
├── validate.py   severity / CSV / diff / contact sheet
├── validate_blender.py  BVH 深度 + 多机位可见性 + 缩略图
├── writer.py     canonical → 目标 VMD
├── retarget.py   比例 / 脚锁 / 脊柱链 / 手臂 IK / 间隙 / twist
├── physics.py    骨链 PBD（头发启用，裙摆实验）
└── cli.py        inspect / skeleton / retarget / physics / validate
```

实测数据（详见 `docs/reports/01`–`03`）：

- `恋爱循环.vmd`：2.9 MB / 140 骨 / 25,973 帧 / 2,344 morph 帧，解析 0.086 s；
- `薇斯纳.pmx`：6.4 MB / 63,278 顶点 / 550 骨 / 67 morph，解析 0.35 s；
- 同骨架 round-trip：25,973 帧旋转误差 < 0.00001°、位移误差 0；
- 换骨架：66 个语义骨写出 23,266 帧，63 根目标没有的物理骨被丢弃；
- 接触段：249 段，覆盖 67.4% 的“脚-帧”；用足 IK 目标检测（报告 05）；
- 脚锁：承重判断后 217/493 窗口；锚定平滑后 107 窗口、1708 帧（15.1%），
  窗口内漂移 0、最大步长 0.126 ≤ 限速（报告 06/10）；
- 脊柱链：`上半身` 均分到 `上半身/1/2`，回放上半身中位偏差 7.2 mm（报告 07）；
- 时间平滑：锚定版窗口内漂移 0、最大步长 ≤ 限速（报告 10）；
- M2 穿模检测：282 帧 / 24 s / 1,051 条记录；手臂–躯干最大 31 mm（报告 11）；
- 手臂 IK：手腕目标误差 mean 3e-8 / max 4e-5 单位（报告 14）；
- 可见性：288/1,051 可见，37 条可见 high 全部是腿–裙（报告 12）；
- 缩略图/回归：43 张 high 缩略图；`--max-new/--max-worse` 可让 CI 失败（报告 13）；
- 骨盆补偿：53 个不可达窗口 -> 38 个自动补偿，root 最大 48 mm（报告 18）。

## 3. 下一步（v0.1.2 之后，2026-12-01 04:19 CST）

> **路线决定：优先 B 产品化；A 技术攻坚保留 `research/*` 实验分支。**
> 完整清单见 [`docs/STATUS.md`](STATUS.md) 第 5 节。

**已完成验收**（v0.1.1，报告 21–32）：头发分组、根合并、morph 映射、插值保留、
视觉验收、CI、跨模型、发布；**C4-A 未通过**。

### 路线 B：产品化（主线，优先）

**MVP 已实现（2026-12-02）**：`blender_addon/mmd_retarget_tools/`，
见 [`docs/BLENDER_TOOL.md`](BLENDER_TOOL.md) 和
[报告 37](reports/37-blender-mvp.md)。

1. Blender 面板 / Operator：选源模型、动作、目标模型、输出目录 → 一键
   `profile → canonical → retarget → 头发物理 → final.vmd`；
2. 独立 Blender 进程验证，不重置当前场景；支持导入结果预览；
3. 安装 zip：`python tools/build_blender_extension.py`；
4. 已做：语义覆盖率/缺失骨预览、报告 summary；
   待做：预设下拉、30 分钟真实用户验收、图文教程/无版权示例。

### 路线 A：技术攻坚（实验分支，不阻塞）

1. **C4-B 布料代理**：300 帧已失败（high 20>17，后段漂移，报告 34）；
   结构实验（报告 36）里 15 mm 间距把 q3 high 59→50，仍不达标；
   pin 顶部 20% 与 q8/m0.02 在本机 300 帧未完成。下一步换更快机器跑
   q10/m0.02 + 15 mm，或做碰撞代理精度/分段锚定；不要再回头改骨链参数；
2. 通过 300 帧后再跑全片（quality 6），并用 `render_acceptance.py` 做视觉验收；
3. 布料结果与 `validate` 对照，确认 `leg-skirt` 的 high 不增加；
4. **覆盖范围（2026-12-01 10:03 CST）**：现有验证以女性角色为主
   （薇斯纳、Lumine）；男性角色、裤装/长袍/铠甲等服饰大类尚未验证。
   后续优先做通用层，必要时加男性 preset 或按服饰大类拆 preset；
   详见 [`docs/STATUS.md`](STATUS.md) 第 6 节。

### 已知坑（务必先看）

- **根运动只认 センター**：用 `グルーブ` / `全ての親` 的动作会丢根位移；
- 接触检测是高度启发式，源动作本身在滑；M1 必须用 IK 重算，不能直接锁；
- PMX 的 `tail` 是显示提示，不是形变段；碰撞体端点要用父子 rest 偏移；
- PMX 没有 roll，profile 里的 `roll: 0.0` 是占位；
- 腿部蒙皮常在 D 骨上（左足D/ひざD），本体骨没有权重；
- writer 统一写线性插值，源 VMD 的非线性曲线没有保留；
- morph 靠日文同名匹配，跨模型需要映射表。

## 4. 约束

- **不要**把任何模型/动作/音乐素材提交进仓库（版权）；`.gitignore` 已
  忽略 `*.pmx` / `*.vmd` / `*.blend` 等；
- 依赖保持最小：标准库 + numpy；新增依赖需在提交说明里写理由；
- 许可证 GPL-3.0-or-later，新文件保留 SPDX 标识；
- 不要改 `docs/VISION.md` 的定位与非目标，除非先开 issue 讨论；
- 每个阶段提交一份 `docs/reports/NN-*.md`，写清实测数字与风险；
- 修完一个 bug，建议顺手补一份 `docs/bugs/NNN-*.md` 短复盘（现象 / 根因 /
  改法 / 波及面），几段话即可，不强制长篇。模板见 `docs/bugs/README.md`。

## 5. 验收口径（全项目）

- 身体：穿透 < 2 mm 或白名单；
- 脚部：接触段滑步 < 5 mm；
- 连续性：相邻帧末端速度无 > 50% 突跳；
- 衣物：最终机位不可见穿透；
- 所有模拟结果烘焙成关键帧后交付。
