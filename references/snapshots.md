# 只读证据与离线核对

以下命令在技能根目录运行，数据路径用绝对路径。按任务选一节，离线比较和检查不启动客户端。只使用用户指定的输入，不读开发记录、评测或答案。报告脚本实际输出及覆盖范围。

## 读当前测试页

只经 capture.py → eda.py 调用客户端。禁止另写 invoke、打开工程、切页、导出到工程、自动选第一个或按名称猜测试页。

1. `python3 scripts/capture.py list` 只列活动会话。无会话、多个目标未指定、指定会话不匹配或无法确认是用户本次新建的测试工程时，报告未验证和所需最小信息，停止。不替换成别的页或样例。可另行接受离线表。
2. 对明确的会话执行 `python3 scripts/capture.py identify --session S`。先向用户回显工程路径、工程及原理图 UUID、页名与页 UUID，说明只覆盖当前焦点图页。与请求不符就停止。
3. 在工程外新建分析目录，执行 `python3 scripts/capture.py read --session S --project P --schematic H --page A --out SNAP --source SOURCE`，大写参数替换为上步值或新文件路径。使用会话和三个 UUID 绑定目标。SOURCE 仅是可确认端点的局部投影，失败时检查 SNAP，不能用空表推断未接。
4. 报告实际页、器件、已匹配网络数量和缺失项，按[讲解](reading.md)逐脚追踪可确认的支路。需要分组时用 SOURCE 和[分组规则](grouping.md)，不要把隐藏脚、自动命名、全工程范围视为已覆盖。对照用户另行提供的独立网表和客户端显示，未对照明确说未验证。

## 比较快照

`python3 scripts/compare.py BEFORE AFTER`。多对按指定顺序逐个执行，不因非零退出中止后续。返回 0 一致、1 有差异、2 未验证。逐项指出具体脚、网名、域或器件属性和缺失范围。后两种均阻止验收。原网名也要一致，不能以连接一致证明设计正确。缺少输入请索取快照，禁止自行生成预期答案。

## 检查器件孤岛

对每版运行 `python3 scripts/islands.py SNAP GROUPS`，两版另跑 compare.py。GROUPS 是同工程的分组结果（有覆盖时取 analysis），实体归属决定块边界。报告 checked、findings、missing、skipped，给出位号、网名、具体画法。退出 0 无提示、1 有提示、2 未验证。仅已证实的块内同页标签连接计入提示，不用短线数量代替。遇到部分未验证仍报告有证据的项目。

## 数据约定

- JSON 的 project 是稳定工程标识，pages 是覆盖页 ID 数组。coverage 中 pages、parts、pins、units、hidden、nc、ports、nets 只有独立确认完整时才可为 true。单页采集默认保守留空，不能手改通过。sources、missing、limitations 记录来源、字段缺项和范围限制。4.1.128 的 JLCEDA v2 实测用 components[*].pinInfoMap，兼容旧 pins。接口与 LED 未必有 Value，Name 单列，只有独立设计依据允许用其说明规格。
- parts 数组每项含 ref、unit、page、device（稳定库身份）、value、footprint 和 pins。pins 以脚号字符串为键，含 name、state、net、xy。connected 必须引用 nets 键，open 为明确未接，nc 为显式不连接，unknown 不得判通过。ports 是带 page、name、net 的数组。nets 以局部 ID 索引，含 scope、kind（named 或 auto）、name、role（signal、power 或 ground）。按端点集合匹配自动网，禁止按名字跨域合并。
- 离线 geometry.complete 和 pages 确认覆盖。wires、junctions、labels 均按 page、net 区分，导线 points 是有序折线点数组，结点和标签用 xy，标签另有 name。坐标精确相等；线端相接或明确结点才连通。端口边界和电源地不评分。4.1.128 导线按独立四元组拆段，结点按线端与引脚数量派生。只认同名宿主线上可见的 Name 属性。任意偏移的文本、其他标签类型和未覆盖页仍未验证。单页专项验收见 [实测记录](../evals/stage2.md)，不能将其覆盖结论泛化。
