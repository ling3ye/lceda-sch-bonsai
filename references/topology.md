# 从逐脚连接生成单页电源图

把[设计表](../evals/drawing/axp2101.json)和[库几何](../evals/drawing/axp-library.json)分开。小模型只整理连接证据、位号、器件映射和已知用途。禁止让模型填坐标、复制导线路径、凭通道号推脚号或交换库脚名。示例为排版夹具，参数不用于选型。

## 最短路径

启动检查通过后，从技能根目录执行以下离线命令。

```sh
python3 scripts/schematic.py recognize evals/drawing/axp2101.json evals/drawing/axp-library.json
python3 scripts/schematic.py preview evals/drawing/axp2101.json evals/drawing/axp-library.json --out out/pmic-demo
python3 scripts/schematic.py verify evals/drawing/axp2101.json evals/drawing/axp-library.json --after evals/drawing/axp-readback.json
```

1. 看 `pending` 和 `pending_reasons`。缺电容归属只查共网的那几脚。缺开关支路只查该脚、电感、输出去耦和取样路径。找不到证据时保留待定。只做识别时可停在这里。
2. 看 `groups` 的成员、引脚、依据、各行的器件及 `cross_nets`。一颗芯片只有一个实体。多路功能引用同一芯片的不同脚。同构电路共框对齐，保留每行实际值和支路差异。
3. 设计确认后运行 `preview`。核对 `plan.json` 中的逐脚表、功能分组、反馈标注和 `preview.svg`。宽度未定只允许预览。最后的 `verify` 命令只验证示例回读，不能拿它验收其他图。

## 逐脚表

| 字段 | 如何填写 |
|---|---|
| schema、project、confirmed | 使用 `topology-v1`、设计名、是否有明确的设计确认。预览与新绘需要布尔值 true |
| parts | 每个位号提供 kind、library、value。kind 使用 ic、inductor、capacitor、resistor、led、connector。阻容标称值与库 Value 一致 |
| nets | 每网列出全部 `位号.脚号`，每脚恰好一次。当前新绘要求全接通且每网至少两个端点。悬空、隐藏脚或多单元设计先人工处理 |
| power、ground | 明确供电网列表与一个地网。禁止仅因共享电源或地就把器件分给某个通道 |
| interfaces、owners | 按[网络归属](drawing.md#网络归属与命名)声明总线。可另附完整归属；默认用已确认的 nets |
| decoupling | 多个输入共网时给出去耦位号和所服务的芯片脚，例如 `"C1": "U1.23"`。检查电容确实接在该网和地之间。归属本身需要设计依据 |
| channels | 仅补充复用或未编号通道。提供 index、switch、input、feedback 和 label。前三个功能脚都用真实脚号，label 必须出现在反馈引脚名中。已有唯一编号三元组无需重填 |
| widths | 给出 source、version 和 levels。按实际使用的 signal、sense、power、ground、switch、output 指定 1～10 的整数。采样线比输出主干细。见[线宽规则](wire-width.md) |

库映射以 library 为键，包括来源 device 的名称、UUID、libraryUuid、symbol、footprint、otherProperty 以及 geometry 的 uuid、pins、bodyBBox。使用当前客户端读取的数据。引脚坐标和本体边界使用不同的 Y 方向，程序在放置时统一换算。不要手动翻转库数据。

## 六种模板怎样组合

| 模板 | 拓扑证据与画法 |
|---|---|
| series 串联 | 沿独立中间网找到限流电阻和 LED 阳极。水平对齐引脚，保留器件偏心与极性。同一原语也放开关电感及串联 RC |
| rail 挂轨 | 对地电容按供电脚分组。同网相邻列共用实线，异网输出独立。地轨在本地闭合 |
| divider 分压反馈 | 从输出经上臂到反馈中点，再经下臂到地。两阻竖排。直采和单串阻另走对应路径，0 Ω 仍保留两侧网络 |
| fanout 芯片扇出 | 按原符号两侧真实脚位引出，同侧标签对齐，相邻同源脚并轨。支持顶部接地焊盘 |
| array 重复阵列 | 规整编号的 LXn 或 SWn、VINn、FBn 先沿网找电感和输出电容，再验证回采。可带一条独立中间网的串联 RC 对地支路。按通道排序，给分压额外留高 |
| connector 接口 | 单侧排针放在入口，向内引线，信号保留端点网名，电源地使用符号 |

程序只组合支持的子图。当前页型适合单颗双侧引脚芯片、每通道一个输入去耦和一至两个输出电容、两排辅助电容、至多四个两脚接口和按剩余高度容纳的指示链。容量随真实尺寸和标签长度变化。复杂混合分支、未知接法、跨页端口和拥挤的长标签可能需要拆页或另行设计，不能删器件、缩写网名或降低检查标准来塞进图纸。

## 落图与复核

仅在用户授权新建独立工程后执行。名称和目录必须未使用。

```sh
python3 scripts/schematic.py build DESIGN.json LIB.json --name SchBeauty-Stage4-MyPMIC --journal out/pmic-run
python3 scripts/schematic.py verify DESIGN.json LIB.json --after out/pmic-run/reopened.json
```

先核对空白基线、库几何、每个真实脚端和显示等级。写入后逐脚比较 JLCEDA、PADS 与设计表，按 SVG 实际线段核对同网不同宽度，测量文字、符号、功能框与图例。关闭重开后再验一次，查看 final.png 和 result.json 的 reopened 字段。仅有 after.json 或 preview.svg 不算通过。失败保留 incomplete.json 和现场，禁止向原工程追加或重试。

通过表示此设计的连接与已实现的外观检查一致。电源选型、反馈阻值、轨电压与电流上限、PCB 线宽、DRC 和实物性能仍需独立验证。
