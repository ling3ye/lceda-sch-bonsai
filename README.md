# sch-beauty

支持[指定页只读采集、快照比较与器件孤岛检查](references/snapshots.md)，也支持离线讲解电路、按功能分组和在当前工程纠正归属。可直接[复制试用](evals/reading.md)。

绘图目标是通过**嘉立创 EDA 专业版 CLI（`LCEDA-Pro`）**操作工程，进行原理图绘制与排版美化：按功能分块、虚线框加左上角标题、按复杂度瀑布流排版、复杂时按功能分页。

CLI 调用统一由 `scripts/eda.py` 适配。新建原理图时按用户提供的电路设计绘制；美化已有原理图时只改表达，不改连接，前后网表必须逐脚一致。目前绘图执行适配尚未完成，详见下方状态表。

## 现状

2026-12-16 立项。第二阶段已增加只读与离线核对，绘图仍在开发：

| 部分 | 状态 |
|---|---|
| 离线分析 | 宿主读表、解释与分组，Python 校验及保存一次可撤销的工程纠正，见[复现步骤](evals/README.md) |
| 规则文档（`SKILL.md`、`references/`） | 已有初稿，含人手画法 |
| 排块算法（`scripts/pack.py`） | 已实现，瀑布流、按行、功能带三种模式，8 项离线测试通过 |
| EDA 适配层（`scripts/eda.py`） | 查询接口与活动会话，指定页只读 invoke。4.1.128 新建单页实测通过，见[验收记录](evals/stage2.md) |
| 快照比较与器件孤岛 | 已实测单页实线与双标签版本，见[样例与边界](evals/stage2.md) |
| 量尺寸、落图和其他检查 | 未实现 |

## 目录

```text
SKILL.md            触发词、流程、硬规则
references/         离线分析、外观规范、分块、人手画法、分页、线宽分级、验收清单
scripts/            groups / corrections / eda / capture / compare / islands / measure / pack / emit / lint
tests/              分组、纠正、快照、孤岛和排块的离线测试
evals/              测试案例
docs/               开发记录
```

## 安装

讲解只需要宿主 Agent。分组校验、纠正和排块需要 Python 3.10 以上。调用 EDA 时另需嘉立创 EDA 专业版桌面客户端。

```bash
git clone <仓库地址> ~/.workbuddy/skills/sch-beauty
```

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
python3 tests/test_pack.py
python3 tests/test_groups.py
python3 tests/test_corrections.py
python3 tests/test_group_cli.py
python3 tests/test_capture.py
python3 tests/test_compare.py
python3 tests/test_islands.py
node --test tests/test_capture_js.js  # 仅此测试需 Node.js
```

排块示例：

```bash
python3 scripts/pack.py
```

## 设计要点

- AI 只写排版计划，不写绝对坐标。
- 尺寸读回真实边界，不估算。
- 整页排块由程序算，同一份输入永远出同样的结果。
- 块内先画电路骨架和真实导线，再贴边界标签，最后写说明。
- 相关的器件放在一起，同构实例合并成一个块。
- 连接是否正确只认网表，图片只用来判断好不好看。

## 已知限制

- 工程接口只针对嘉立创 EDA 专业版桌面客户端。
- 读回原理图图元边界的接口、原理图的事务回滚、写文字接口的稳定性，三件事尚未在 4.1.128 上核实。

## 许可证

MIT，见 [LICENSE](LICENSE)。
