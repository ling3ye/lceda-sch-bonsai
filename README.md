# sch-beauty

通过**嘉立创 EDA 专业版 CLI（`LCEDA-Pro`）**操作工程，进行原理图绘制与排版美化：按功能分块、虚线框加左上角标题、按复杂度瀑布流排版、复杂时按功能分页。

CLI 调用统一由 `scripts/eda.py` 适配。新建原理图时按用户提供的电路设计绘制；美化已有原理图时只改表达，不改连接，前后网表必须逐脚一致。目前绘图执行适配尚未完成，详见下方状态表。

## 现状

2026-12-16 立项。目前只有骨架：

| 部分 | 状态 |
|---|---|
| 规则文档（`SKILL.md`、`references/`） | 已有初稿 |
| 排块算法（`scripts/pack.py`） | 已实现，5 项离线测试通过 |
| EDA 适配层（`scripts/eda.py`） | 能查接口是否存在；执行代码的部分未实现 |
| 量尺寸、落图、检查 | 未实现 |

## 目录

```text
SKILL.md            触发词、流程、硬规则
references/         外观规范、分块、分页、线宽分级、验收清单
scripts/            eda / measure / pack / emit / lint
tests/              排块算法的离线测试
evals/              测试案例
docs/               开发记录
```

## 安装

需要 Python 3.10 以上，以及嘉立创 EDA 专业版桌面客户端。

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

排块算法的离线测试，不需要客户端：

```bash
python3 tests/test_pack.py
```

排块示例：

```bash
python3 scripts/pack.py
```

## 设计要点

- AI 只写排版计划，不写绝对坐标。
- 尺寸读回真实边界，不估算。
- 整页排块由程序算，同一份输入永远出同样的结果。
- 连接是否正确只认网表，图片只用来判断好不好看。

## 已知限制

- 只针对嘉立创 EDA 专业版桌面客户端。
- 读回原理图图元边界的接口、原理图的事务回滚、写文字接口的稳定性，三件事尚未在 4.1.128 上核实。

## 许可证

MIT，见 [LICENSE](LICENSE)。
