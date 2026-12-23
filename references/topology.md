# 按连接画单页或多页原理图

从项目资料和库脚位开始。不要按芯片型号选择模板，不要从 evals 复制接法、料号、数值或坐标。缺少必要的电气事实时只补查相关资料。已知连接和库时直接识别，换芯片沿用同一套步骤。

## 小模型执行顺序

1. 启动检查后留在项目目录。首次识别前根据项目资料整理[电气依据](electrical.md)。没有依据时只能预览。已有完整 `topology-v1` 和真实库映射时跳到第 3 步。只有明确料号时，使用下列查库入口。客户端可能联网查料，只传料号，不传电路。已有库或用户要求离线时跳过查库。

```sh
SCH="$SKILL_DIR/scripts/schematic.py"
python3 "$SCH" library C48914 C4190 C14663 --out .bonsai/source.json
```

输出包含器件、封装、参数和脚号到脚名的映射。若返回 `selection_required`，还没写文件。按资料选定符号，用返回的 `料号@uuid` 替换有歧义的参数，再查完整清单。库文件仍以料号为键。缺依据时不要任选第一项。

2. 在项目中写 `.bonsai/pins.json`。每件只写一次，pins 的键为库脚号，值为实际网名。资料确认的芯片或接口不接脚写 JSON null，仍需列出脚号。阻容默认取库 Value，其他默认取器件名称，必要时提供简短的显示值。顶层包含 project、power、ground、parts，按需列出其他字段。以下是一个器件条目。

```json
"R7": {"kind":"resistor","library":"C4190","pins":{"1":"VCC","2":"MEM_SDA"}}
```

```sh
python3 "$SCH" prepare .bonsai/pins.json .bonsai/source.json --out .bonsai/input
```

3. 保持同一份设计和库文件。下列命令在对话项目目录执行。若有待定分组，先执行 `python3 "$SCH" recognize "$SPEC" "$LIB" --summary` 查看 pending_reasons。按资料核对引脚、极性、参数、装配状态和网络归属。最多一次输入补正，不删件。无需修改 confirmed。

```sh
SCH="$SKILL_DIR/scripts/schematic.py"
SPEC=.bonsai/input/design.json
LIB=.bonsai/input/library.json
```

4. 同一工作区复用时先用 `status SPEC LIB`。若 nextAction 为 new-design，finished 属于历史轮次，按[新轮次规则](limits.md)使用 auto。多功能设计先按[分页规则](paging.md)用 sheet-check 核对页序、功能归属、跨页方向和空间。已授权新绘且未预览，直接用以下命令。缺电气要求、分段线宽或存在未核实项时不创建工程。文件名默认取项目目录名，可传 `--name`。

```sh
python3 "$SCH" auto "$SPEC" "$LIB"
```

5. 分步方式仅在需要单独预览时使用。只要求预览则只执行第一条。已有通过的预览并获新建授权时只执行第二条。若 nextAction 为 build，auto 也能复用已通过的预览。不得改程序报告。指定 --name 时两步须相同。

```sh
python3 "$SCH" preview "$SPEC" "$LIB" --out .bonsai/preview
python3 "$SCH" build "$SPEC" "$LIB" --project-dir "$PROJECT_DIR" --journal .bonsai/build
```

按[审查流程](panel.md)核对重开结果和 final.png。

## 项目输入

| 字段 | 内容 |
|---|---|
| project、power、ground | 项目名、主供电网数组、唯一地网。rails 可另列其他已确认电源网，例如独立的上拉电源或中间电源 |
| parts | 位号对应 kind、library、可选 value。支持 ic、connector、crystal、testpoint、switch、resistor、capacitor、inductor、led |
| pins 或 nets | prepare 输入在每件内写 pins，省略顶层 schema、nets。直接使用 topology-v1 则填顶层 nets，每网列出全部 位号.脚号，并给出每件 value |
| sheets、portSources | 见[功能分页](paging.md)。一次提交完整设计，页名与关键器件表达功能意图，跨页信号注明驱动端或双向 |
| noConnect | 直接输入 topology-v1 时用端点数组列出有意不接脚。prepare 从 null 自动生成。独立需求须有同样的清单 |
| interfaces、owners | 按[网络归属](drawing.md#网络归属与命名)声明总线。可另附完整归属，默认核对设计表中的 nets |
| decoupling | 共网电容需提供有依据的归属，例如 `{"C1":"U2.8"}`。程序复核此脚与电容的实际网络 |
| channels | 可选功能绑定。每项给 index、switch、input、feedback、label。示例 `{"index":1,"switch":"U2.3","input":"U2.6","feedback":"U2.4","label":"SENSE"}`。label 必须是实际反馈脚名或斜杠分隔的一项 |
| requirements | 可选输入自检，不能代替外部依据。parts 和 testpoints 分别是必需位号与测量网数组，dnp 是准确的空贴位号清单，connections 指定端点到网名，values 指定位号到参数。请从项目要求独立整理，不能从设计反抄来证明设计正确 |
| widths | source、version 和 levels。按用到的 signal、sense、power、ground、switch、output 指定 1～10 的整数。采样线细于输出主干。缺等级只能预览。见[线宽规则](wire-width.md) |

旧输入若有 profile，先把原设计的供电、通道和验收要求分别记录在 rails、channels、requirements 中，再移除 profile。历史双栏排版标识只用于复核旧图。新任务不填版式、引脚坐标、方向或导线路径。

## 怎样分组和排版

- 芯片按真实库引脚方向扇出。芯片实体只放一次，多条支路可引用同一芯片。共用一条信号的多个引脚可以共用一个偏置电阻。
- 按键支持两脚开关直接接控制脚与地，或控制脚对地电容、经电阻至独立中点再接开关到地。偏置电阻连接信号与电源或地。支持只有连接器端点的信号，如 USB-C 的两条 CC 下拉。连接器供电脚的电容用 decoupling 明确归属。电源间电阻保留两侧独立网名，显式 dnp 为 true 时保留 PCB 焊位并从 BOM 排除。
- 信号间的单个电阻或电容要求两侧均有芯片或接口端点。LED 需 A/C 极性、阳极与限流电阻的独立中点。对地电容按端点归属排列。
- 唯一的 SW 或 LX、VIN、FB 同编号组合可自动识别，也可均不带编号。其他脚名及复用功能按资料填写 channels。必须验证电感、输入去耦、输出电容、直采或串阻或分压取样的真实路径。可带独立 RC 吸收支路。详见[反馈标注](feedback.md)。
- 单脚测试点不参与支路度数判断。接口按真实脚序逐脚引出。按芯片外形、脚位、标签宽度和支路数量计算区块，在 A4 上避开图签与图例，重复支路换行、测试点和接口按实测外形换列，必要时把余下接口放入较短的续表。粗线按半线宽留白，文字可移至线端外，回读同时核对文字和宿主导线锚点。预检复核端点覆盖、实线、文字、间距与线宽。

要求单单元符号、全图每网至少两个端点。引脚必须接入网络或明确标记 NC。两端器件需水平引脚轴，接口及测试点需左右出脚。不同原理图之间跨域、任意模拟网络、多单元、复杂开关或空间不足时保留待定证据，不删件。核对通过说明设计与图纸一致，器件选型和实物性能需另行验证。
