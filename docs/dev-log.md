# 开发记录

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
