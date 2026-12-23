# lceda-sch-bonsai v1.9.0

**中文** | [English](README.en.md)

支持[指定页只读采集、快照比较与器件孤岛检查](references/snapshots.md)，也支持离线讲解电路、按功能分组和在当前工程纠正归属。可直接[复制试用](evals/reading.md)。

绘图目标是通过**嘉立创 EDA 专业版 CLI（`LCEDA-Pro`）**操作工程，进行原理图绘制与排版美化：按功能分块、虚线框加左上角标题、按复杂度瀑布流排版、复杂时按功能分页。

CLI 调用统一由 `scripts/eda.py` 适配。新建原理图时按用户提供的电路设计绘制；美化已有原理图时只改表达，不改连接，前后网表必须逐脚一致。在已核实的独立测试工程支持单页局部改动和[按功能多页新绘](references/paging.md)。分页使用同一工程、同一原理图，逐页重开核对，保留全图逐脚表。

v1.9.0 支持同一目录先后测试不同设计。原工程已移出时，程序保留上一轮记录并为新设计独立计次。兼容旧表中标成 IC 的 USB-C 和晶振。可先用 `sheet-check SPEC LIB` 查看分组、跨页信号和方向依据。v1.8.0 首次分页压线失败的任务见[限定升级步骤](references/limits.md)。

## 只读运行与次数限制

技能使用与源码开发分开。安装时使用独立副本，禁止链接到开发仓库。所有设计和结果放在技能目录外。宿主为独立任务分配固定的 `BONSAI_TASK_ID`，续跑沿用。以项目真实目录归并计数，改任务 ID、输入路径或 HOME 不会获得新次数。10 分钟内识别至多两次、预演至多两次、生成一次，最多补正一次输入。失败或中断后停止。用 `python3 scripts/schematic.py status SPEC` 查看状态。宿主另外限制工具调用和模型费用，见[运行限制](references/limits.md)。

## 在对话项目目录建工程

启动检查和预览评审通过后，`build` 在调用时的工作目录直接创建 `目录名.eprj3`。也可传 `--project-dir "$PROJECT_DIR"` 指定工程目录，`--name` 可选。已有 `docs/` 可以保留。客户端在此初始化设计文件，保存后按原路径重开验收。已有工程和设计目录禁止覆盖。预览、写入日志及后续局部编辑记录可以放在项目的 `.bonsai/` 下。见[新绘命令](references/new-drawing.md)。

## 按实际引脚和连接绘图

阅读[小模型执行步骤](references/topology.md)。用 `library` 按已选料号获取库脚位和外形，`prepare` 将逐件连接转为未确认的网络表，`recognize --summary` 列出分组和待定原因。程序依据电路路径和可用空间安排芯片、接口、测试点、偏置、按键和稳压支路。项目可独立声明必需器件、测量网、连接、参数和空贴条件。

[EEPROM 逐件表](evals/drawing/eeprom-pins.json)和[电源管理板逐脚表](evals/drawing/linear.json)是两组独立回归数据。新绘不按型号选择接法或版式。查看 [EEPROM 保存重开后导出的原理图](evals/drawing/eeprom.png)。

## AI 自动定版

模型从项目资料整理[电气要求](references/electrical.md)和逐脚设计。需要新建时，直接执行 `python3 "$SKILL_DIR/scripts/schematic.py" auto .bonsai/input/design.json .bonsai/input/library.json`。程序自动审查、复算、建图并重开。无需配置密钥、手动签字或编辑评审表。[审查机制和限制](references/panel.md)。以下示例和回归数据仅供源码开发。

#嘉立创EDA AI生态热身赛

## 电源图回归样例

![AXP2101 五路开关稳压、反馈与辅助电源，嘉立创 EDA 保存重开后导出](evals/drawing/axp2101.png)

程序从真实库脚位和逐脚连接识别支路。芯片按原脚序扇出，五路开关稳压排在同一个框内。前三列可沿输入去耦、开关节点和电感读取，输出下方的细线标出采样网和实际反馈脚。第五路保留分压中点。样例用于布局回归，未经电气设计验证。

```sh
python3 scripts/eda.py --check
python3 scripts/schematic.py recognize evals/drawing/axp2101.json evals/drawing/axp-library.json
python3 scripts/schematic.py preview evals/drawing/axp2101.json evals/drawing/axp-library.json --out "$HOME"/bonsai-results/pmic
python3 scripts/schematic.py verify evals/drawing/axp2101.json evals/drawing/axp-library.json --after evals/drawing/axp-readback.json
```

详见[输入与组合规则](references/topology.md)和[双样例验收记录](evals/topology.md)。新绘按文档支持的接法组合。可声明各页功能与关键器件，单页空间不足时会尝试自动分页。复杂网络存在歧义时先列待定项。

## 重复指示通道

![嘉立创 EDA 专业版重开导出的八路指示电路](evals/drawing/eight.png)

新版用同一组功能框展示重复通道，标出输入、限流和指示功能。每个中点保留独立网名，连续供电轨和地轨只保留必要标识。真实重开验证覆盖单路与八路。详见[复现步骤与限制](evals/release.md)。

```sh
python3 scripts/eda.py --check
python3 scripts/schematic.py --help
python3 scripts/schematic.py preview evals/drawing/eight-widths.json evals/drawing/library.json --out "$HOME"/bonsai-results/demo
python3 scripts/schematic.py verify evals/drawing/eight-widths.json evals/drawing/library.json --after evals/drawing/eight-readback.json
```

预览用新目录，打开其中的 preview.svg。最后一条命令复核已脱敏的回读样本。这些命令不会新建或修改工程。

## 现状

当前版本 **v1.9.0**（2026-12-23）。2026-12-16 立项。原名 sch-beauty，2026-12-22 改为现名，开发记录与历史验收中的旧称保留。第 01～14 轮均有受限实现。第 14 轮的真实迁移仅限新建的固定指示模块测试工程。

| 部分 | 状态 |
|---|---|
| 离线分析 | 宿主读表、解释与分组，Python 校验及保存一次可撤销的工程纠正，见[复现步骤](evals/README.md) |
| 规则文档（`SKILL.md`、`references/`） | 已有初稿，含人手画法 |
| 排块算法（`scripts/pack.py`） | 已实现，瀑布流、按行、功能带三种模式，8 项离线测试通过 |
| EDA 适配层（`scripts/eda.py`） | 查询接口与活动会话，指定页只读 invoke。4.1.128 新建单页实测通过，见[验收记录](evals/stage2.md) |
| 快照比较与器件孤岛 | 已实测单页实线与双标签版本，见[样例与边界](evals/stage2.md) |
| 实测与预览 | 真实边界、去重已有框、网格位移、锁区避让。提供设计时模拟移动顺序并复核边界 |
| 单页与多页电路组合 | 根据逐脚表识别芯片、接口、按键、信号阻容、供电及反馈支路，自动分区、保存、重开及复核 |
| 指示模板新绘 | 明确设计与库映射的新单页指示支路、1～8 路阵列，按设计逐脚验收，见[说明](references/new-drawing.md) |
| 跨页 | 两页端口语义实测、双向追脚、缺端口/作用域/缺页拦截；[固定指示模块保身份迁移](references/paging.md)，见[第四阶段验收](evals/stage4.md) |
| 局部写入 | 指定工程加框、标题、整块平移、同轴双标签信号改实线。见[操作边界](references/layout.md)和[第三阶段验收](evals/stage3.md) |

## 目录

```text
SKILL.md            触发词、流程、硬规则
references/         离线分析、外观规范、分块、人手画法、分页、线宽分级、验收清单
scripts/            groups / corrections / eda / capture / compare / islands / measure / pack / emit / lint / draw / build / paging
tests/              分组、纠正、快照、孤岛和排块的离线测试
evals/              测试案例
docs/               开发记录
```

## 安装

技能每次启动先运行 `python3 scripts/eda.py --check`。需要 Python 3.10 以上和[嘉立创 EDA 专业版桌面客户端](https://lceda.cn/page/download) 4.1.128 或更高版本。启动和写入前只检查本地安装，不访问官网下载页。CLI 缺失、版本无法核实或过低、可读取的 App 版本与 CLI 不一致、不支持无头模式时停止并提示用户。

默认按 .eprj3 完整路径[选择编辑会话](references/drawing.md#编辑会话)。目标已打开时实时编辑，未打开或新建时后台无头编辑。只关闭本次创建的后台会话。启动检查后，离线分析不再访问客户端或网络。

```bash
# 解压到宿主技能目录，已有同名版本时先另存，确保目标目录中没有旧版
unzip -n lceda-sch-bonsai-1.9.0.zip -d ~/.workbuddy/skills
chmod -R a-w ~/.workbuddy/skills/lceda-sch-bonsai
```

开发者在源码仓库运行 `python3 tools/package_release.py` 生成带完整性清单的独立发布包。已有同名包时保留原件，打包程序不会覆盖。

源码仓库中每次 `git commit` 自动递增版本号（patch 位）。克隆或换机器后在仓库根目录装一次钩子：

```bash
ln -sf ../../scripts/hooks/pre-commit .git/hooks/pre-commit
```

跳过自动递增用 `SKIP_VERSION_BUMP=1 git commit …`；本次提交手动改过 `version` 字段时保留手动值。

客户端路径不同时，设置环境变量：

```bash
export LCEDA_CLI="/你的路径/LCEDA-Pro"
```

## 运行

查接口在当前客户端版本里是否存在：

```bash
python3 scripts/eda.py
```

分组、纠正、快照、孤岛和排块的离线测试，不需要客户端：

```bash
python3 -m unittest discover -s tests
python3 tests/test_pack.py
node --test tests/test_*_js.js  # JS 替身测试需 Node.js
```

排块示例：

```bash
python3 scripts/pack.py
```

## 设计要点

- 宿主确认设计与来源库，组合模板从逐脚路径确定分组、相对摆法和坐标。
- 预演用库几何和文字宽度估计占位，验收用真实回读边界。
- 整页排块由程序算，同一份输入永远出同样的结果。
- 块内先画电路骨架和真实导线，再贴边界标签，最后写说明。
- 相关的器件放在一起，同构实例合并成一个块。
- 连接是否正确只认网表，图片只用来判断好不好看。

## 已知限制

- 工程接口只针对嘉立创 EDA 专业版桌面客户端。
- 4.1.128 已实测 BBox 和标题写入。无通用回滚保障。既有图局部整理限单页单单元、全接通、原网名与锁定范围明确、设计和工程库证据完整的测试工程。同一原理图内已验证固定模块跨页迁移。任意工程迁移、层次作用域、隐藏脚、任意复杂芯片、自动绕障和任意图元锁状态未验证。
- 已有图排版预览展示外框，可额外模拟移动。新绘预览展示符号示意、功能框与计划线宽，缺级时标记阻止构建。不能直接应用任意整页。[线宽分级、图例与验收](references/wire-width.md#执行与验收)为新绘强制步骤。分段依据由设计者提供，不自动计算 PCB 载流能力。
- 本版 335 项自动化测试通过（Python 299、独立排块 8、JavaScript 28）。电源图见[组合验收](evals/topology.md)。单路及八路客户端实测见[新版验收](evals/release.md)，早期跨页结果见[第四阶段验收](evals/stage4.md)。

## 许可证

MIT，见 [LICENSE](LICENSE)。
