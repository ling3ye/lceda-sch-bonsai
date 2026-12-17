# 离线功能分组

宿主把当前器件表和逐脚连接整理为 UTF-8 JSON，保留原值、极性、位号和网络名。仅支持单一明确作用域。多页同名网或同脚冲突时先澄清，不合并。缺少真实工程 ID 时为当前分析生成独立的 project（例如 uuid4），同一工程沿用，切换工程必须换 ID。不要按内容或文件名识别工程。

- source.json 包含 project、parts 和 nets，后两项是以位号、网名为键的对象。parts 的值是器件描述，nets 的值是“位号.脚号”列表，脚号按文本保留。没列出的脚不能作为已知端点。
- draft.json 包含同一 project、组对象数组 groups 和待定位号数组 pending。每组包含字符串 id、function、evidence 和字符串数组 members、pins、doubts。先沿独立中间网追踪支路，再按[分块规则](block-rules.md)归并同构功能，逐条保留各支路的引脚对与网名。只共享电源或地不足以归属，放进 pending，并用顶层 pending_reasons 对象逐个记录待定位号和原因。接法相同只沿用拓扑，未给出的参数标未知，推定的引脚映射写明依据。器件在 members 和 pending 合计恰好一次。多路芯片只在主组放一次，各功能通过 pins 引用实际脚，可有只引用引脚的组。
- id 选稳定功能标识，不用行号，重算复用原 ID。function 写用途，evidence 写可以复核的连接，doubts 列不确定项，无则空列表。功能名和归属是判断，不能冒充原始事实。

每个工程用独立的本地分析目录，向用户给出目录和 project 供跨对话复用。示例路径中 scripts 相对技能根目录，数据文件相对分析目录，实际执行使用绝对路径。首次分组保留 source.json 和 draft.json，后续重算必读[工程内纠正](corrections.md)，不能跳过已有覆盖。首次校验运行：

```sh
python3 scripts/groups.py source.json draft.json
```

失败时纠正结构或报告缺项，不能为了通过补造端点。程序按器件归属和功能脚引用计算 cross_nets，待定算组外。校验不证明功能、支路解释或设计正确。回复先给表（ID、功能、成员、关键脚、跨组网、依据、疑点），另列待定及原因，再附校验后的 JSON 或可打开的结果文件。不给坐标。不能运行时标注未校验。
