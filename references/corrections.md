# 工程内纠正

沿用[分组草案](grouping.md)的分析目录。在同一工程保留未覆盖的 draft.json、输入 source.json 和单独的 override.json。只读已有文件确认 project 和成员，跨会话无法识别工程时先索取分析目录，不能套用其他工程同名器件。无文件能力时只能展示建议，不声称已保存。

1. 将自然语言对应到唯一的位号和现有组 ID。用户指定的归属不证明电气方向。目标不唯一就列候选，让用户消歧。只移动指定实体，明确说锁组才加 `--lock`。给出变更前后、锁定范围和覆盖文件位置。
2. 再分析时输入未变就复用原草案。若换表，明确更新当前输入和未覆盖草案，保留可复用的 ID，先备份旧版本。不要将已应用的 analysis 回填为 draft。原有功能脚引用独立保留，复核受影响组的依据、关键脚和疑点，区分用户决定与拓扑证据。
3. 在分析目录执行下列相应命令，S 指技能的 scripts 绝对目录。正常输出包含 analysis、override 和 warnings。展示成员差异和警告，必要时附 JSON。失败时报告原因，不把旧输出当成最新结果。

```sh
python3 "$S/corrections.py" source.json draft.json override.json --move "$ref" "$group_id" --lock
python3 "$S/corrections.py" source.json draft.json override.json
python3 "$S/corrections.py" source.json draft.json override.json --undo
```

每个工程支持一次活动纠正。锁定固定目标组的实体集合，多出的新候选退回待定。输入按位号绑定器件描述和逐脚网名，顺序无关。受影响成员删除、描述或接线变化、目标 ID 消失时停止应用，指出失效项。其他器件变化给出警告，重新核对相关关系。撤销使覆盖失活，恢复当前未覆盖草案。要替换已有决定先明确撤销，不能自动清除。禁止写回通用规则或 EDA 工程。
