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
