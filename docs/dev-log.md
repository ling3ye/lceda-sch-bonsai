# 开发记录

自 2026-12-23 起，每次开发在 [devlog/](devlog/) 新建一份日志，按本地时间命名为 `devlog_YYYYMMDD-HHMM.md`，使用 24 小时制。记录问题、改动依据、验证结果和未覆盖范围。下方保留 12 月 16 日至 22 日的历史正文。

首篇分卷见 [v1.9.0 多页新绘与电气审查](devlog/devlog_20261223-1903.md)。

## 2026-12-16 立项

建仓库骨架。第一条 commit。

| 文件 | 内容 |
|---|---|
| `SKILL.md` | 触发词、六步流程、四条硬规则 |
| `references/visual-spec.md` | 框、标题、网格、导线的取值 |
| `references/block-rules.md` | 怎么分块、块顺序、跨块连接 |
| `references/paging.md` | 什么时候分页、跨页端口 |
| `references/checklist.md` | 八项验收判据和证据等级 |
| `scripts/eda.py` | 命令行适配层，接口存在性查询 |
| `scripts/pack.py` | 瀑布流和按行两种排块算法 |
| `scripts/measure.py` `emit.py` `lint.py` | 占位，未实现 |
| `tests/test_pack.py` | 排块算法 5 项离线测试 |

实测结果：

- `python3 tests/test_pack.py` 5 项通过。
- `python3 scripts/eda.py` 在 JLCEDA Pro 4.1.128 上确认
  `SCH_PrimitiveRectangle.create`、`SCH_PrimitiveText.create`、
  `SCH_PrimitiveComponent.create`、`SCH_PrimitiveWire.create` 四个接口存在。

下一步要核实的三件事：

1. 读回原理图图元边界的接口。
2. 原理图有没有事务回滚。
3. 写文字接口（标为 beta）是否稳定。

## 2026-12-17 人手画法

对照 HackRF One 原理图（KiCad，5 页）和本技能画出的 AXP2101 V3 单页图，找出差距并改规则。

AXP2101 V3 实测：

- 399 根导线里 383 根是单段短线，每个器件左右各一根贴网络标签，器件之间没有导线。
- 430 条线段里 414 条水平，没有竖直结构；没有电源符号和地符号。
- 36 个框里 33 个宽 500，15 路同构输出各占一个框。
- 并排无源器件间距 240，参考值是 30。

HackRF One 实测：芯片引脚间距 0.1 inch，标签短线 0.3 inch，去耦电容间距 0.3 inch。

| 文件 | 内容 |
|---|---|
| `references/human-style.md` | 新增：画图顺序、块内连接、六种摆法、密度参考值、文字预算、反例 |
| `references/block-rules.md` | 相关器件同块、同构实例合并、框随电路、功能带 |
| `references/visual-spec.md` | 框不统一宽高、说明最多 2 行、块内真实导线、器件方向 |
| `references/paging.md` | 放不下时先合并、压缩、收紧，再分页 |
| `references/checklist.md` | 新增 6 项：孤岛、电源地符号、同构拆框、说明文字、器件方向、块密度 |
| `SKILL.md` | 新增“画法”一节，流程接入块内拓扑和功能带 |
| `scripts/pack.py` | 新增 bands 模式 |
| `tests/test_pack.py` | 新增 3 项，共 8 项通过 |

下一步：按新规则重画 AXP2101 V3 做对照；`measure.py`、`emit.py`、`lint.py` 仍未实现，新检查项待接入。

### 补充：BeagleBone Black 原理图（OrCAD，11 页）

对照 BBB 电源管理页（TPS65217C）、DDR3 页和以太网页，又学到四条，已写进 `references/human-style.md`：

- 芯片符号引脚按功能分组排序：输入与输出对侧相对，LX 脚和它的 VDCDC 反馈脚相邻，功率路径直线穿过芯片。只在自己画符号时适用，库符号不动。
- 电源轨的电压值写在线上（BBB 在 1.5 V 轨上直接写大字），不只写进标题。
- 反馈分压的上端直接挂在输出轨上；芯片多个电源脚共用一条本地轨。
- 说明规则放宽：不要求每块 2 行，改成标题下不放说明、单条不超过 4 行、紧贴它描述的电路（BBB 最长的注记 6 行，但就在它所描述的引脚旁边）。

同步更新：`references/visual-spec.md`、`references/checklist.md`（新增“轨上标注”检查项）、`SKILL.md`。

## 2026-12-17 第一、二阶段实现与验收

本次完成 docs/agent-iterations.md 第 01～06 轮，开发提示词一并纳入版本管理。保留已有规则，将详细绘图流程移到 references/drawing.md，主技能负责触发与分流。

第一阶段增加离线读图讲解、功能分组和工程内一次可撤销的归属纠正。宿主负责语义判断，groups.py 检查实体归属、遗漏和引脚，corrections.py 将覆盖绑定到工程、成员描述和逐脚连接。换工程拒绝复用，锁定成员变化时报告失效。新对话盲测发现归组后待定原因残留，已修复并加入回归。移除了技能参考中对验收答案的直接引用。

第二阶段增加指定会话当前页采集、三态快照比较和器件孤岛检查。所有客户端调用经 scripts/eda.py，处理非零退出、混杂输出、超时和会话歧义。采集前回显工程与页，读取前后校验身份。比较覆盖端点分区、作用域、原网名和器件属性，缺页或缺覆盖阻止验收。孤岛按同组同页信号网络检查真实线段和标签证据，跳过电源地及端口边界。

### 真实客户端验收

使用嘉立创 EDA 专业版 4.1.128.eafc08c8，HALF_OFFLINE。仅在 Documents 下新建独立 SchBeauty-Stage2 工程，原三个用户会话保持不变。工程默认生成 P1 与空 PCB1，复用唯一 P1，画入 J1 两脚接口、R7 1kΩ、D2 红色 LED 和 C3 100nF。核实库符号 D2.1 为阳极、D2.2 为阴极。

- 保存并等待画布一致及落盘后，关闭本次后台会话，再按工程路径重开回读。
- 真实读取 1 页、4 个器件、3 个网络、8 个引脚。与设计连接表、工程库符号及独立导出的 PADS 网表吻合。
- VCC 为 J1.1、R7.1、C3.1，N17 为 R7.2、D2.1，GND 为 J1.2、D2.2、C3.2。
- 同页临时改为两端 N17 标签，导出快照和图像后恢复实线。两版电气比较一致，各检查 1 条块内信号支路，实线版无提示，标签版提示 1 处。
- 真实 JSON 使用 pinInfoMap，原解析器读成零网，已兼容该字段。Wire.Line 返回独立线段四元组，原转换可能补出不存在的线，已按四元组拆段并增加回归。
- 新对话仅给测试会话、工程路径和 PADS 文件，实际执行只读采集，确认三网八脚无差异。所有本次创建的后台会话已关闭。

测试工程入口为 ~/Documents/LCEDA-Pro/projects/SchBeauty-Stage2/SchBeauty-Stage2.eprj3。截图、PADS、原始快照、工程库核对和报告保存在 ~/Documents/SchBeauty-Stage2-Acceptance/，这些本机产物不提交仓库。验收复现说明见 evals/stage2.md，专项核对脚本为 evals/verify_led.py。

### 测试与边界

逐个运行 tests/test_*.py，另运行 node --test tests/test_capture_js.js。共 72 项通过，其中采集 Python 14 项、比较 11 项、纠正 13 项、命令行 4 项、分组 9 项、孤岛 9 项、排块 8 项、JS 4 项。专项真实验收另将错误网络、脱离线端坐标及 NC 冲突注入副本，三项均被拒绝。

真实验收仅证明本次固定单页样例。J1、D2 无独立 Value 属性，专项以设计指定 Name 核对 2P、LED，原始快照保留缺项。通用采集不自动补齐隐藏脚、多单元、网络域及几何覆盖。多页、复杂器件、实际供电与亮度仍未实测。量尺寸、排版预览、通用写入和其余检查尚未实现，未推进第三阶段。

## 2026-12-17 第三阶段 07～11

从 b58fc65 开始。宿主选归属、阅读顺序和目标，Python 做测量、排块与核对。无模型服务。试用、反例、复现命令及覆盖见 [stage3](../evals/stage3.md)。未进入第 12 轮。

### 客户端与隔离

嘉立创 EDA 专业版 /Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro，4.1.128.eafc08c8，运行时 4.1.128。doctor 端点 JLCEDAPro99e5d1dc，connected 与 versionMatch 为 true，mode query 为 HALF_OFFLINE。所有 CLI 操作走 scripts/eda.py。先核实 --help、invoke、open、session、doc api，查询 API 参数及属性方法。在空白 headless 会话确认 getProjectsPaths 后 createProject 创建新 eprj3，按真实路径重开，核对 UUID、唯一 P1 及空页。未复制入口、未改原工程。当前有四个既有会话，含第二阶段，全部保留。本次后台会话已关闭。

### 开发和问题复现

- 07 逐个读取符号、可见属性、说明和线段，单列决定四边的 ID。改长两行说明后右边扩大 18.38916015625，客户端合并边界吻合。首个 Stage3 装置 C3 入参 270° 读回 90°，脚号相反，隔离。后续新工程改用 90° 创建并按脚号核对实际位置再接线。
- 08 调用已有 pack，统一 Y 轴，SVG 加移动、越界与锁区清单。功能带样例直接通过，窄页最大框本身超宽，未用第二种模式规避。
- 09 Stage3-Test 首次因图纸自动更新时间被严格核对拒绝并隔离。仅将 @Update Time 单列，几何仍严查。初始化还会延迟分配 UniqueId，过期基线在写前拦截，待分配完成后重新核对。两次加框调用仅一次实际创建，失败替身另测。
- 10 Stage3-Bench 的 Wire.modify 只传 line 会清空 Name，把 N17 拆成 $1N7 和 $1N8。已保存差异并隔离。新工程传原 net 和属性值。线段顺序与方向可能改变，按无向四元组多重集核对。电源地符号 done 新增 16 个不可见默认属性，仅接受指定键值并逐 ID 列出。可见对象按精确位移核对，范围外几何零差异。
- 11 仅自动整理已定位的双标签同轴信号，拒绝其他拓扑。确认随线隐藏 Relevance 为 []，对非空关联不处理。Stage3-Lab 完成首次闭环。Stage3-Negative 实接跨块 VCC 和第三端 R9.1，两个预演都阻止写入。导图发现负载说明贴近地符号，另建 Review 时下移 30。复跑三步后关闭重开，原始导图、独立 PADS、逐脚对照、可见几何全部核对。重开派生 ID 和部分隐藏属性会变，未宣称全文件一致。

写入使用画布接口，保存后等待 waitForAllDocsConsistent 及 SourceDocument.waitForPersistReady({projectId})，无 Source 写入。最终工程 ~/Documents/LCEDA-Pro/projects/SchBeauty-Stage3-Review/SchBeauty-Stage3-Review.eprj3。实测包 ~/Documents/SchBeauty-Stage3-Acceptance/。记录隔离原因和操作目录，不提交原始包。

### 回归和边界

五轮各跑 test_pack.py 8 项及对应新增测试。最终逐个运行 tests/test_*.py 共 100 项，node --test tests/test_*_js.js 共 9 项，合计 109 项通过。另复核第二、三阶段真实包和六个独立新对话。联合复测补充第二次加框回读证据。工程只有输入、指示和负载，U1 锁定来自离线样例。未验证任意工程隔离、通用事务、完整锁枚举、隐藏脚、多单元、多页或复杂绕障。实际操作仅限已确认独立工程与明确证据，通用覆盖不足时停止。

### 用户试用复核 · 双标签旧基线与当前实线工程

用户先要求使用 Review 双标签回读数据预演整理 N17，再要求只读核对当前工程。只有当前工程与双标签基线一致时，才允许在新的独立副本中执行；不一致须报告差异并停止。

离线预演使用 Review/move/after.json、Review/framed-plan.json 和 design.json。脚本确认 N17 仅含 R7.2、D2.1 两端，同组、同轴且路径无障碍，拟删除两段短线及两个标签、两个空 Relevance 属性，新增保留 N17 原名的水平实线。此步未调用客户端。

随后重新查询活动会话，未复用旧会话 ID。Review 当时没有活动会话，因此按明确路径打开本次专用 headless 会话，核对工程 UUID、唯一 P1 及客户端版本后采集。所有 CLI 调用经 eda.py，未保存或调用图元写接口。客户端仍为 4.1.128.eafc08c8，桥接版本匹配，HALF_OFFLINE。

| 核对项 | 双标签基线 | 当前工程 |
|---|---|---|
| N17 几何 | (630,490) 至 (660,490)、(700,490) 至 (730,490) 两段 | (630,490) 至 (730,490) 一条实线，回读线段方向相反但几何相同 |
| N17 可见标注 | X 为 645、715 的两处 | X 为 680 的一处 |
| 逐脚连接与器件属性 | R7.2、D2.1 同属 N17 | 比较一致，完整样例仍为 5 器件、3 网、10 脚 |
| 其他可见图元 | 原有位置、内容和样式 | 按宿主及属性内容核对无差异 |

原始对象 ID 比较另有派生属性删除和新增，以及图纸创建、更新时间变化，不能将这些数量当成电路改动数。当前快照确认 Review 已保留前次验收的实线结果。按用户条件，几何基线不一致即停止，未创建副本，未写入工程。本次只读后台会话已关闭，原四个活动会话保留。

本机证据位于仓库 out/review-check/current.json、differences.json 和 check.log，均为忽略的本机产物。结论为真实“基线不一致时停止”反例通过，本次未发现新的 bug；这一结果不代表整个技能不存在缺陷，也未执行新的副本整理正例。本次提交仅补充记录，未修改执行代码，未重复运行自动化测试。

## 2026-12-17 第四阶段 · 12～14 轮

起点实际 HEAD c1d1e15，git status 干净。按 agent-iterations 原文逐轮开发；没有使用既有 Review 作为双标签原件，没有修改既有工程。实际客户端仍为嘉立创 EDA 专业版 4.1.128.eafc08c8，doctor connected/versionMatch 均 true、HALF_OFFLINE。运行探测并重新列出四个已有活动会话，使用自己的新建后台会话。所有本次会话结束时关闭，已有四个保留。

| 轮次 | 代码与实际结果 | 证据等级与边界 |
|---|---|---|
| 12 | draw.py 从完整连接表和来源库几何算相对摆放、真实导线，build.py 在新工程创建与逐脚验收。4 器件、8 脚、3 网，保存/落盘、关闭后重开仍通过 | 真实新绘回读；缺极性、交换 LED 脚、漏脚、错误库、未知输入、异网穿脚/线端、符号本体穿线在预检拒绝。参数未知列待核 |
| 13 | 相同模板 1～8 路；18 器件、36 脚、10 网，八个独立中点，第六路 R12 使用 2kΩ 来源库器件。逐通道映射与重开逐脚一致 | 真实新绘回读；复用第二路中点拒绝；参数例外需独立库映射，拓扑例外拒绝。不能追加到任意已有工程 |
| 14 | paging.py 输出完整模块迁移清单、OUT/IN 端口映射、双向追脚与整工程离线对照。固定双页 CTRL/RETURN 探针真实新画，CTRL 为 J1.1/J2.1 | 部分完成：端口语义与完整/漏端口已真实验证；保身份迁移没有核实可用接口，保留预演不写迁移。同名异域、缺页等为离线验证，层次作用域未实测 |

关键修复不是绕过验收：初始化额外建页、open 后尚未加载、库详情 association.symbol 与搜索摘要结构不同，分别保留失败工程并修正；第一版真实导线穿过另一个接口脚，导致 VCC/GND 合网，PADS/JLCEDA 验收失败。现场 SchBeauty-Stage4-Single-Final 保留并标未完成，改镜像保留接口上下脚序，新增穿脚/线端和物理连通预检，在新工程通过。新绘验收还比较独立四元组线段的同网几何区间，允许客户端拆分/反向，不虚构记录间导线。Delivery 版收紧随通道数变化的轨端，重新新建、关闭、重开与真实导图核对。

跨页实测修正规则：同一原理图的默认作用域下，漏第二页 CTRL 端口时，PADS/JLCEDA 仍导出 J1.1 与 J2.1 同网。故不再宣称“同名导线绝不会跨页”。可追踪性验收仍要求两页都有方向正确且接实线的端口，漏一个拒绝；电气同网不能抵消。没有用删建器件代替保身份迁移，也没有把两页新画探针称为迁移实测。

新增 draw/build/paging、受限新绘与端口探针 JS、固定探针验收器、脱敏输入和测试；同步 SKILL、README、新绘/分页/绘图 references 与 evals。每轮执行 test_pack.py 8 项及相关测试；最终逐个 tests/test_*.py 141 项、node --test tests/test_*_js.js 16 项，共 157 项通过，其中新增 48 项。五个新对话独立盲测和真实包复测均通过，无源码或工程修改，无验收答案输入，实际默认模型 gpt-6.1-sol medium。题目、实际结论、复现命令、失败清单和限制见 [第四阶段验收](../evals/stage4.md)。

交付工程：

- `~/Documents/LCEDA-Pro/projects/SchBeauty-Stage4-Single-Delivery/SchBeauty-Stage4-Single-Delivery.eprj3`
- `~/Documents/LCEDA-Pro/projects/SchBeauty-Stage4-Eight-Delivery/SchBeauty-Stage4-Eight-Delivery.eprj3`
- `~/Documents/LCEDA-Pro/projects/SchBeauty-Stage4-Port-Delivery/SchBeauty-Stage4-Port-Delivery.eprj3`
- `~/Documents/LCEDA-Pro/projects/SchBeauty-Stage4-Port-Missing/SchBeauty-Stage4-Port-Missing.eprj3`

资料在 `~/Documents/SchBeauty-Stage4-Acceptance/`，真实图片与 PADS、设计/计划、写入前后、重开回读、失败隔离说明分别保留；开发 API 查询和原始日志在忽略的 out/stage4。没有通用事务回滚保障。未验证保身份迁移、层次/隔离域、隐藏脚、多单元、复杂器件、自动绕障及完整锁状态/文字碰撞；完整线宽图例与 PCB 规则未实现。

## 2026-12-17 第 14 轮补完

从 1bd26bb 干净工作区继续。客户端仍为 4.1.128.eafc08c8，HALF_OFFLINE，doctor 连接和版本匹配。没有直接迁移 API，改用同一新建项目的两份闭合图页记录流转移原图元。所有 EDA 调用和图页读写经 eda.py。先核实格式文档、保存与落盘屏障，再校验两份候选流，复查会话和原始字节后替换。只开放新建的固定指示支路，未扩展已有用户工程的写权限。

Move14A 暴露末条记录缺分隔符和原采集器未读取 netport 脚的问题。前者在写入前处理，后者导致验收中止，留存 out/m14a/move/incomplete.json。补采端口脚后另建 Move14B，验证成功。最终 SchBeauty-Stage4-Migration14 再次通过，新增了端口落点、页身份、迁移前后原始对象与 Channel ID 核对。两页文件各有 1 项默认画布警告和 1 项外部引用提示，无格式错误。具体结果见[第 14 轮补测](../evals/stage4.md)。

真实交付工程位于 ~/Documents/LCEDA-Pro/projects/SchBeauty-Stage4-Migration14/SchBeauty-Stage4-Migration14.eprj3。原图、两页截图及独立重开证据位于 ~/Documents/SchBeauty-Stage4-Acceptance/Migration14/。全量 168 项通过，含排块 8 项。仅关闭本次新建的后台会话。开始时有三个既有活动会话，结束检查时有两个，未对既有会话发出操作。

补测使用两个独立新对话。Move14B 的盲测覆盖正反向追脚和三类反例。交付工程由独立复测对话在允许读取设计与库映射后执行完整 verify_migration.py，退出码 0，确认 CTRL 接到 P2 的 R7.1。两次均只读回读包，客户端操作由开发对话完成。

## 2026-12-17 启动检查与无头会话写入限制

从 674979a 的干净工作区出发，本次只加启动前置检查和写入前的会话校验，不改绘图、排块、分页或迁移算法。目的：技能每次任务先核实客户端可执行、版本达到官方推荐且支持无头模式；自动打开、新建和写入只在 CLI 无头会话中进行，不再回退到可见窗口。

### 改动

| 文件 | 内容 |
|---|---|
| `scripts/eda.py` | 新增 `--check` 入口、`preflight()`、`recommended()`、`check_ready()`、`require_hidden()`；`_run()` 收紧为只允许 `open --headless true`（可带绝对 `--path`），拒绝 `activate` 和任意可见启动参数 |
| `scripts/build.py` `scripts/migrate.py` | 流程开始时调用 `check_ready()`；`build.py` 重开工程后核对返回会话 `headless` 为真且路径一致 |
| `scripts/eda.py` 写入入口 | `layout(action)`、`draw`、`provision`、`ports_probe`、`migration` 执行前调用 `require_hidden(session)` |
| `tests/test_eda.py` | 新增 7 项离线测试 |
| `evals/mock_client.py` | `--help` 输出带版本号行及 `open --headless`，配合启动检查 |
| `README.md` `SKILL.md` | 写明每次任务第一步运行 `--check`、失败即停、无头限定与只读例外 |

### 检查内容

- 可执行文件：`LCEDA_CLI` 环境变量优先；否则 macOS 用 `/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro`，不存在时在 PATH 里找 `lceda-pro`。找不到可执行文件直接报错。
- 版本：macOS 应用包同时读取 `Info.plist` 的 `CFBundleShortVersionString`，必须与 CLI `--help` 的 `JLCEDA Pro X.Y.Z` 一致；低于脚本记录的基线 `4.1.128`（2026-12-17 从官网下载页核实的版本）即拒绝。
- 官网推荐版本：`recommended()` 抓取 `https://lceda.cn/page/download`（6 秒超时，最多 2 MB），用正则提取 `data-url` 中的 `lceda-pro-{mac,windows,linux}-…-X.Y.Z` 版本号，取与基线的较大值；查询失败时在 stderr 提示“未核实官网更新”，退回基线版本。`check_ready()` 再比较本机版本是否达到推荐值。
- 能力：`--help` 必须包含 `invoke`、`session`、`open`，且 `open --help` 含 `--headless`。
- 无头会话：`require_hidden(session)` 要求 `session list` 恰好一条匹配记录，且 `status` 为 `alive`、`origin` 为 `cli`、`headless` 为 true；否则拒绝写入。只读采集不受此限，可继续复用明确指定的已有会话。

### 实测

- 本机 `python3 scripts/eda.py --check` 退出码 0：官网查询返回 HTTP 418，脚本在 stderr 提示后使用基线 4.1.128；检测到 App 与 CLI 均为 4.1.128，`open --help` 含 `--headless`，判定支持无头模式。
- 只读调用真实客户端 `session list`：返回 1 个既有用户会话，字段为 `origin: "user"`、`headless: false`，按 `require_hidden` 规则不能用于写入。未打开、新建或写入任何真实工程，未改既有会话。
- 自动化测试：逐个运行 `tests/test_*.py` 共 159 项通过（新增 `test_eda.py` 7 项，`test_capture.py` 2 项改为直接测试 `_execute`），`node --test tests/test_*_js.js` 16 项通过，合计 175 项。新增用例覆盖：CLI 缺失、版本过低、版本行无法识别、缺 `--headless`、App 与 CLI 版本不一致、官网出现更新版本时阻止 `open`、官网不可达退回基线、拒绝无头以外的一切 `open`/`activate` 参数、五类写入入口对 `headless=false`/字符串 `"true"`/`origin=user`/`status=closed` 的拒绝，以及合法会话放行。

### 边界

本次未在真实客户端上创建新的 CLI 无头会话，因此 `origin: "cli"` 与 `headless: true` 的实际返回只由单元测试的夹具覆盖，未做真实写入复验；官网在线比较到更新版本的路径同样只有单元测试（离线页面返回 418）。启动检查只查询版本和命令帮助，不打开工程、不上传设计数据。

## 2026-12-18 默认编辑模式、线宽强制与网络归属

起点 7863dac，工作区带未提交改动。本次四件事：按工程路径选择编辑会话、新绘强制线宽计划与图例、电源输入与反馈标注、网络归属与接口命名规则重写。仓库内没有本次真实客户端验收记录，`out/` 无新产物；下面只是代码、文档与离线测试的结论。

### 默认编辑模式

| 文件 | 内容 |
|---|---|
| `scripts/edit_session.py` | 新增。按完整 `.eprj3` 路径查 `session list`：唯一可见会话判为 `live` 并复用；无会话才 `open --headless true` 后台打开并等待初始化；多个会话、已有后台实例或模式不明即报错。`verify()` 核对会话、图页身份与当前文档，退出时先复核归属再关闭本次创建的后台会话。直接运行只查询，不打开不写入 |
| `scripts/emit.py` | `--apply` 改为可选参数，默认 `auto`；无 `--registration` 时经 `edit_session` 自动选择并复核会话，写前校验改走 `binding.verify`；`intent.json` 记录 session 与 mode，新增 `before.json`。旧版隔离测试仍可显式给会话与登记 |
| `scripts/eda.py` | `layout()` 增加 `binding` 参数，有 binding 时以 `binding.verify` 取代 `require_hidden` |
| `scripts/provision.js` | `setup` 支持按图页 UUID 过滤 |
| `references/drawing.md` `layout.md` `README.md` `SKILL.md` | 新增“编辑会话”与“默认编辑模式”：已打开则当前会话实时编辑，未打开或新建才后台无头；目标不唯一、已有其他后台实例、图页切换或基线改变即停，不自动换模式重试。局部写入范围由“独立测试工程”改为“用户指定工程” |

### 新绘线宽与图例强制

| 文件 | 内容 |
|---|---|
| `scripts/widths.py` | 新增。计划校验（十级递增 mm、段 ID 唯一、1～10 级、同网同功能同级、参考／已验证／待核三态、参考目标不得当已验证下限、待核须写原因）；非电气图例（24 条文字加 10 个实心矩形，高度等于等级）；`audit_legend` 逐条回读图例；逐段 `audit`；生成 `net-class.md`；`rendered()` 从导出 SVG 按线段 ID 取实际宽度，绕开 4.1.128 画布按组只返回第一段宽度的问题 |
| `scripts/draw.py` | 计划升为 schema 2，`widths` 覆盖全部网络才生成 `widthPlan` 与 `legend`；`audit` 要求线宽计划、图例回读与逐段一致；预览按等级画线宽，缺计划时标出 build blocked |
| `scripts/build.py` | 创建会话前拒绝缺级计划（缺地网也拒），核对导线与分段一一对应及图例 API，写出 `net-class.md` |
| `scripts/draw.js` | 非迁移夹具必须有 10 条示意条、24 条文字、每根导线 1～10 整数宽度；图例只用矩形与文字 |
| `scripts/migrate.py` | 回归夹具标记 `migrationFixture`，跳过线宽要求；迁移夹具不作新绘交付 |
| `evals/drawing/single-widths.json` | 新增带 `widths` 的固定模板样例 |
| `references/wire-width.md` `new-drawing.md` `checklist.md` `SKILL.md` `README.md` | 新增“执行与验收”：写前列分段计划、每页留图例区、逐段回读；缺定级依据只允许预览，禁止静默用默认值落图 |

### 电源输入与反馈标注

| 文件 | 内容 |
|---|---|
| `references/feedback.md` | 新增。一条说明只解释一个节点：VIN 写在输入脚或去耦电容旁（如 `VIN1 = VSYS`），FB 写在取样支路引出端（如 `AXP_DC1 → FB1 (U1.21) 反馈采样`）。禁止 VIN 与 FB 混写、无说明的采样短线、为标注虚造网络；跨电阻按两侧实际网络分别标注 |
| `scripts/check_feedback.py` | 新增。离线核对通道清单：混写、端点网名、库引脚名、标注框内恰好一次、反馈支路线端落在取样网。写前与回读各跑一次 |
| `evals/drawing/axp-feedback.json` | 新增 AXP2101 DC1～4 通道清单示例，坐标仅适用该图 |

### 网络归属与命名

| 文件 | 内容 |
|---|---|
| `references/drawing.md` | “按芯片归属命名网络”改写为“网络归属与命名”：先列接口、芯片、系统公共网络的归属表；USB-C 受电口默认 `USB_CC1`、`USB_CC2`、`USB_VBUS`，CC1 与 CC2 不合网；直连 PMIC 沿用接口名，串入保护芯片才出现 `TPS_OUT`；新增“可复制模块与总线”（私有总线按模块或实例加前缀，禁止裸 `I2C_SDA` 等）和“写前与回读检查” |
| `scripts/check_net_names.py` | 新增。按独立编制的 `owners.json` 逐端点核对设计 nets 或 JLCEDA v2；拦截裸通用总线名，私有接口须有模块前缀，共享须写明设计依据 |
| `evals/drawing/usb-c-names.json` `module-i2c.json` | 新增归属表示例 |
| `SKILL.md` | 增加接口隔离一节，触发词补 USB-C 前缀、VIN 输入标注、FB 反馈采样支路 |

### 测试

新增 `tests/test_edit_session.py` 6 项、`test_feedback.py` 6 项、`test_net_names.py` 8 项、`test_widths.py` 8 项，`test_draw_js.js` 新增 3 项。

- `python3 -m unittest discover -s tests` 179 项通过，不含 `test_pack.py` 自带运行器的 8 项。
- 逐个运行旧 `tests/test_*.py` 仍为 159 项通过。
- `node --test tests/test_*_js.js` 19 项通过。
- 合计 206 项（Python 187、JavaScript 19）。

### 边界与未验证

- 四个新测试文件没有 `__main__` 入口。`python3 tests/test_widths.py` 这类逐个运行会静默通过 0 项，按仓库既有习惯会漏掉这 28 项，必须用 `python3 -m unittest discover`。
- `emit.py` 的 `--apply` 自动会话路径、`eda.layout` 的 binding 分支、`build.py` 与 `draw.js` 的真实图例写入没有新增离线测试，现有 `test_emit.py` 与 `test_draw_js.js` 只覆盖夹具。
- 本次未附真实客户端验收包：没有实时编辑、线宽图例写入或反馈标注的真实回读记录。本机 `AXP2101-Linear-Test-V1` 的 `Schematic1_5` 在 12-18 08:43 有改动，但仓库内无对应日志，未据此宣称实测。
- `widths.rendered` 依赖 4.1.128 导出 SVG 的 `c_partid`、`data-group-id`、`id` 结构；`check_feedback` 的坐标与通道清单来自示例图，换工程须按实际库脚号和位置重建。
- 实时编辑直接改用户已打开的工程，没有通用回滚；失败保留现场，不重放、不关闭或重开用户窗口。

## 2026-12-18 标记版本 v1.0

给技能加版本号，标记当前 14 轮成果为首个正式版本。只改文档标识，不动脚本、规则和测试。

| 文件 | 改动点 |
|---|---|
| `SKILL.md` | frontmatter 新增 `version: "1.0"`（在 `name` 之后）；正文一级标题改为 `# sch-beauty v1.0` |
| `README.md` | 一级标题改为 `# sch-beauty v1.0`；「现状」段首加「当前版本 **v1.0**（2026-12-18）」 |

说明：版本号只写 `1.0`，未补第三位语义化版本；后续如需按 `major.minor.patch` 演进，可直接改成 `1.0.1` 这类格式，frontmatter 字段名不变。仓库内未新增 `plugin.json`，技能未安装到 `~/.workbuddy/skills/`，故没有其他清单需要同步。

展示写法统一为小写 `v` 前缀（`v1.0`），frontmatter 的 `version` 字段值保持纯数字 `"1.0"`，不加 `v`。

## 2026-12-21 提交自动递增版本号

按「两个 commit 分开提交」执行，并要求每次 `git commit` 自动递增版本号。为此新增 pre-commit 钩子，只递增 patch 位，不动 minor/major。

| 文件 | 改动点 |
|---|---|
| `scripts/bump_version.py` | 新增。读 `SKILL.md` frontmatter 的 `version`，patch 位加一（不足三位补 0，`1.0` → `1.0.1`），同步改 `SKILL.md` 与 `README.md` 的 `# sch-beauty vX.Y.Z` 标题和 README「当前版本 **vX.Y.Z**（日期）」，然后 `git add` 这两个文件进本次提交。支持 `--dry-run` |
| `scripts/hooks/pre-commit` | 新增。薄壳，只 `exec python3 scripts/bump_version.py`。仓库内跟踪，`.git/hooks/pre-commit` 用软链接指过来 |
| `README.md` | 「安装」节补钩子安装命令与跳过方式 |

跳过条件（任一命中即不动版本号）：

- 环境变量 `SKIP_VERSION_BUMP=1`；
- 工作区 `version` 与 HEAD 不一致 —— 视为手动改版，保留手动值（发 v1.1、v2.0 时不会被自动递增覆盖）；
- 合并提交、变基中、仓库尚无 HEAD、找不到 `SKILL.md` 或 frontmatter 无 `version` 字段。

已验证：当前 HEAD 无 `version` 字段时 dry-run 正确跳过；`python3 -m unittest discover -s tests` 185 项通过。

注意：钩子文件在仓库内跟踪，但 `.git/hooks/` 下的软链接是本机状态，换机器或重新 clone 后需重跑一次安装命令。

## 2026-12-22 技能改名 lceda-sch-bonsai

v1.1.0 发布前改名，用于参加[嘉立创 EDA AI 驱动硬件开发工具生态热身赛](https://oshwhub.com/activities/ai-hardware-tool-ecosystem)。前缀 `lceda-` 关联嘉立创 EDA CLI（官方域名 lceda.cn），后缀 `sch-bonsai` 取盆栽修剪造型之意：只改表达、不改连接。候选名经 GitHub 仓库搜索逐一核验，`sch-bonsai` 零命中（含模糊匹配）。

| 文件 | 改动点 |
|---|---|
| `SKILL.md` | frontmatter `name` 与一级标题改为 lceda-sch-bonsai |
| `README.md` | 一级标题、安装示例 zip 名改为新名；「现状」注明原名与改名日期 |
| `LICENSE` | 版权行改为 lceda-sch-bonsai contributors |
| `scripts/bump_version.py` | TITLE 正则匹配新名标题 |
| `scripts/provision.js` | 新建隔离测试工程的描述字符串改为新名 |
| `tests/test_eda.py` | 缺失 CLI 的 mock 路径改为新名 |
| `evals/reading.md`、`evals/stage2.md` | 试用与复现提示词的 `$sch-beauty` 调用改为 `$lceda-sch-bonsai` |

保留不改：本日志与 `docs/agent-iterations.md` 的历史记录、各阶段验收中的既成事实；`SchBeauty-Stage4-` 隔离测试工程命名空间（`build.py`、`eda.py`、`probe_ports.py` 守卫与本机真实验收工程绑定，改动会破坏验收复现）。本机目录与宿主技能软链接同步改名。版本号保持 1.1.0，本次提交用 `SKIP_VERSION_BUMP=1` 跳过自动递增。
