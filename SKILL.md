---
name: sch-beauty
description: "通过嘉立创 EDA 专业版 CLI 操作工程，进行原理图绘制与排版美化：按功能分块、添加模块框和标题、瀑布流排版及分页。用户要求使用嘉立创 EDA 专业版 CLI 绘制原理图，或提到原理图美化、原理图排版、原理图分块、模块框、瀑布流排版、原理图分页、schematic beautify、schematic layout 时使用。美化已有原理图时只改表达，不改连接。"
---

# sch-beauty

本技能主要通过**嘉立创 EDA 专业版 CLI（`LCEDA-Pro`）**操作工程，完成原理图绘制与排版美化。绘图结果应落到嘉立创 EDA 专业版原理图中。

核心分工：**AI 写排版计划，程序做几何计算。** AI 不直接写绝对坐标。

## CLI 调用方式

- 通过 `scripts/eda.py` 统一调用 CLI，使用 `LCEDA_CLI` 环境变量指定客户端可执行文件路径。
- 先查询当前客户端的 CLI 帮助和 API 文档，再使用已确认存在的接口绘制和调整原理图。
- 当前代码仍是开发骨架：API 查询已实现，`invoke` 执行适配、量尺寸、落图和检查尚未完成。执行绘图前先核实并补齐所需能力，不能把计划文件或接口查询成功视为已完成绘图。
- 下述流程面向已有原理图的排版美化；新建原理图时，器件与连接以用户提供的电路设计为准，完成绘制后再应用排版规则。

## 不可变量

1. 美化已有原理图时，前后网表必须逐脚一致。不一致就是 bug，不是风格问题。
2. 美化时只改位置、分页、框和文字。不换器件、不改连接、不改极性。
3. 调任何接口前先确认它在当前客户端版本里存在（`scripts/eda.py` 的 `has_api`）。
4. 写工程文件前先向用户确认路径。

## 流程

1. **读基线**：读出「位号 + 引脚号 → 网络」、器件值和封装，存成基线。
2. **写计划**：把分块、块内相对坐标、块顺序、页分配写进 `layout-plan.json`。
   规则见 [分块规则](references/block-rules.md) 和 [分页规则](references/paging.md)。
3. **预演**：运行 `scripts/lint.py --plan layout-plan.json --dry-run`，把所有问题一次报全。
4. **量尺寸**：运行 `scripts/measure.py`，读回每块真实边界，不估算。
5. **排块**：运行 `scripts/pack.py`，按瀑布流算出每块在纸上的位置。
6. **落图**：运行 `scripts/emit.py` 画框、写标题、平移块。
7. **验收**：运行 `scripts/lint.py`，逐项对照 [验收清单](references/checklist.md)；
   再导出图片，人工看一遍。

外观的具体数值见 [外观规范](references/visual-spec.md)。

## 什么时候不要用

- 纯 PCB 布线、选型计算、SPICE 仿真。
- 用户只想审查不想改图：只输出清单，不落图。

## 目录

| 路径 | 内容 |
|---|---|
| `references/` | 外观规范、分块、分页、验收清单 |
| `scripts/eda.py` | 唯一调用嘉立创 EDA 接口的地方 |
| `scripts/measure.py` | 读回每块真实边界 |
| `scripts/pack.py` | 瀑布流排块，纯函数，可离线测试 |
| `scripts/emit.py` | 画框、写标题、平移块 |
| `scripts/lint.py` | 检查 |
| `evals/` | 测试案例 |
| `docs/` | 开发记录 |
