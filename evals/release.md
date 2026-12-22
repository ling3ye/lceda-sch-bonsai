# 指示电路与排版验收

2026-12-22，嘉立创 EDA 专业版 4.1.128，macOS，后台无头会话。使用虚构设计和已核实库映射。每个样例都从空白工程开始，创建可编辑图元、保存、等待文档一致和落盘、回读、关闭，随后重新打开并再次回读。图像用来观察排版，逐脚连接由设计、库引脚、画布、JLCEDA 与 PADS 核对。

![八路 LED 的客户端重开导出](drawing/eight.png)

| 样例 | 器件 / 引脚 / 网络 | 文字边界核查 | 重开结果 |
|---|---|---|---|
| 单路 | 4 / 8 / 3 | 38 项 | 一致，导线上可见 N17 |
| 八路 | 18 / 36 / 10 | 81 项 | 一致，导线上可见 N17～N24，第六路 R12 为 2kΩ |

早期八路回读中，VCC 和 GND 在导线上各显示 11 次。新版仅隐藏这两条连续公共轨上的导线名称，保留电源地符号与电气网名。首次测试发现连接器位号和电源名与自身符号各重叠 0.5 单位。调整为按实测边界留出间隔后，在新的测试工程通过。完整失败现场留在本机，未随技能分发。

## 离线复现

从技能根目录运行。输出目录必须尚不存在。eight-readback.json 来自八路重开包，仅保留验收所需字段，已替换工程、图页和图元标识、移除路径及隐藏属性。只能做离线回归，不能用作写入基线、真实客户端身份或用户设计。

```sh
python3 scripts/schematic.py preview evals/drawing/eight-widths.json evals/drawing/library.json --out out/demo
python3 scripts/schematic.py verify evals/drawing/eight-widths.json evals/drawing/library.json --after evals/drawing/eight-readback.json
python3 scripts/schematic.py layout evals/layout/page.json evals/layout/module.json --design evals/layout/design.json --out out/moves
python3 -m unittest discover -s tests
python3 tests/test_pack.py
node --test tests/test_*_js.js
```

移动样例已有单个框，按其实际占用 319.5 × 249 排版。原起点得到 [-20, 30]，先在内存模拟移动，再核对目标边界。对同一页的 x=400～600、y=560～660，每轴步进 10，共 231 个起点测试整格位移。仅覆盖一个可动组，不能当作复杂整页成功率。

## 范围

- 单页 1～8 路两脚器件指示模板。真实写入测了 1 路与 8 路，其余数量由确定性模板生成。未验证小模型对任意原理图的独立完成率。
- 碰撞检查使用客户端回读的可见位号、参数、说明、图例、符号、导线。库符号内部脚名和脚号按库定义保留，未对内部字形逐个做碰撞判定。超长文字可能在回读时才被拒绝。
- 只对已有图的指定分组生成移动预演。预演结果受输入快照和操作顺序限制，不能批量写回整页。
- 旧阶段记录反映当时的命令和样例。无完整线宽的旧设计只允许预览。旧版回读包缺新版外观或线宽证据时不能通过当前新绘验收。
