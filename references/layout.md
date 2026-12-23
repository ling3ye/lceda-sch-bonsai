# 当前页局部整理

只读用户给的输入和技能脚本，不读评测答案、历史记录。以下从技能根目录运行，输出放在项目 .bonsai/ 下或工程外的新目录。离线输入禁止调用客户端。

## 量尺寸

已有几何包 RAW 和归属 PLAN 时直接执行下列命令。若缺输入，先按 snapshots.md 确认会话、回显路径与身份。经 eda.py 核实帮助及 layout.js 涉及的方法，保存 eda.invoke(S, {}) 返回的原始身份为 TARGET，用 `python3 scripts/measure.py --session S --target TARGET --raw RAW` 只读当前页。客户端 4.1.128 使用 getPrimitivesBBox，按 ID 逐项读。接口缺失、无效边界、未归属均停止，不凭字数补宽。

```sh
python3 scripts/measure.py --raw RAW --plan PLAN --out layout-plan.json
```

PLAN 绑定 project、page，groups 沿用分组 id、members。宿主按真实 ID 把组内导线、网络标识和说明放入 include，属性随宿主。跨组实线整根放 outside，不裁切，不重复归属。已有装饰框可放 outside。核对每条相关线和文字的归属再测量。报告 measured.content 内容、frame 外框和 edges 四边来源，用 RAW.objects 将 ID 还原为具体位号、文字或线。所有框均为 [左,下,右,上]，Y 向上，每单位 10 mil。padding 四周等量，titleHeight 是额外预留区，尚未创建的标题无实测宽度。

## 统一排版入口

```sh
python3 scripts/schematic.py layout RAW PLAN --out OUT
python3 scripts/schematic.py layout RAW PLAN --design DESIGN --out CHECKED
```

各自使用新目录。第二条在内存逐组调用与单项操作相同的移动预演，考虑 outside 及可见属性，按 order 模拟中间状态，再核对最终框。失败时检查 issues，不执行部分结果。预演通过仍需写入授权和每步当前基线。两者均不落图。

measured.content 记录内容，occupied 包括所有已绘装饰。include 中唯一包住全部内容的无填充矩形作为 existingFrame，直接复用其实测外沿，匹配 title 的标题随框移动。未包住全部内容的装饰不按已有外框复用。排版保留真实小数边界，只让位移落在 10 的整数倍上，避开锁区和保留区。gap 是最小净间距，同带左边界允许半个网格的误差。原位不动时跳过。自动模式执行 move 前再次计算完整预演，只允许 order 第一组及对应位移，移动后再采集基线。

## 只预览

```sh
python3 scripts/lint.py --dry-run --raw RAW --plan layout-plan.json --out moves.json --svg preview.svg
```

脚本重新测量并调用 pack。只展示模块外框，不移动工程。area 可用矩形，reserved 标题栏矩形列表，origin 可选排块左上角，gap 间隔。组内 locked=true 固定原框。[主审](panel.md)按阅读顺序给出 groups 和 band，默认省略 mode 或填 auto。程序依次预演 bands、rows 和 masonry，排除有问题的结果，再比较同带分列数、占用高度和总位移，平局按上述顺序。selection 记录选择依据。不要求用户选版。仅在已有明确布局约束时指定固定 mode。全部失败时只报告诊断，不执行移动。超宽、超高按单块与可用尺寸之差报告，另列位置越界量。不要以换行掩盖尺寸问题。依据 issues 和 moves 核对锁区、相对位置和位移。只给预览时到此停止。

## 单项预演、回读核对与受控执行

已有用户提供的单页几何包 RAW、归属 PLAN、独立设计 DESIGN 时，先按实际输入运行。仅有离线资料时不要要求会话。按任务只选一行，ID 替换为目标组。
```sh
python3 scripts/emit.py --raw RAW --plan PLAN --design DESIGN --group ID --op frame
python3 scripts/emit.py --raw RAW --plan PLAN --design DESIGN --group ID --op move --delta 20 0
python3 scripts/emit.py --raw RAW --plan PLAN --design DESIGN --group ID --op route --net N17
```
默认只预演。若给出实际回读包，追加 `--after AFTER` 离线复核，逐个测试不同输入。报告原图元、范围外、网表及失败的具体脚或图元，把 ID 翻译给人看。两份相同回读只能证明观测一致。缺回读不得声称真实写入，切勿自行生成回读。

- frame 取原位内容边界、组 title，仅加虚线框与标题。重复执行用同一基线和同一操作目录核实归属，禁止重建或清除手画框。新计划须把回读的新框和标题 ID 加入 include。
- move 使用 EDA 位移，一个网格 10。组 locked 或全局 locks 中列出的 ID 不动。必须有已确认的完整归属、锁定范围和真实锚点，跨边界实线、共享实体、碰撞均停止。未给出的主控不能假定存在。范围外原有对象不动。
- route 仅一条已确认命名的同组两端默认样式信号。先核对第 06 轮孤岛，再按原锚点直连，双标签随旧线删除，新线上保留一个同名标注。仅同轴、空走廊、两段无分支短线。存在其他端点、约束、非空关联或引用不确定时只建议人工复核。

## 写入门槛

仅用于已确认路径的用户指定工程，且客户端与桥接版本、当前编辑器、模式、方法文档均已核对。身份冲突、手改入口文件、未确认锁定范围、基线过期一律不写。4.1.128 本次未查到所有图元的通用锁状态，必须按已核实的分组和对象锁清单执行。不得以空清单代表未知。确认无其他编辑者、自动后台编辑或未保存更改。

1. 用 eda.py 查询 session list、doctor、mode query、invoke --help 和 doc api，核对 layout.js、emit.js 所用的类、方法与返回值。按[编辑会话](drawing.md#编辑会话)选择实时或后台模式。等待自动 ID 生成后重新采集。仅旧版隔离测试流程需要 REG，不得自行设定隔离身份。把**创建时已独立记录**的路径 path、target 身份对象、原工程 original_project UUID、created_for_test 真值保存在独立记录 REG。它是操作记录，不能代替实际确认。
2. DESIGN 必须来自独立确认的完整单页设计。parts 以位号索引，含 unit、value、source（Value 或明确指定 Name）、pins（脚号和脚名二元数组）。nets 按显式原名索引，含 role（signal、power、ground）和 pins（位号.脚号数组）。仅支持单单元、全接通、无隐藏脚、无端口、所有网络有名、无其他关联引用的简单设计。逐项核对设计、工程库全部脚、JLCEDA v2、PADS 和实际线端。只在此已核实范围生成比较视图，禁止修改原始快照 coverage。多页、复杂库、未确认锁与引用只给建议。
3. 核对预演清单。已授权执行时默认追加 `--apply --journal JOB`，按 raw.path 和 raw.target 自动选择并复核会话。旧版独立测试可显式使用 `--apply S --registration REG --journal JOB`，JOB 是项目 .bonsai/ 下或工程外本次操作专用的新目录路径。脚本重读身份、对象及网表，在同一 invoke 内再查当前页和图元。保存后等待 waitForAllDocsConsistent 和 waitForPersistReady，再采集到 JOB/after.json，核对成功才有 result.json。以 receipt.created 记录新对象。复用相同输入和 JOB 会核对现状后跳过写入，重开若派生 ID 变化会保守拒绝。下一项操作使用新的回读基线、已更新的归属及新的 JOB。
4. 没有通用事务回滚。报错、超时、未完成目录、incomplete.json 或差异时，报告证据和目标路径，停止写入，不换目录绕过或重放操作。超时不代表执行已停止。成功后核实实际落盘并在同一会话回读，仅关闭自己创建的后台会话。只把图用于观感判断。
