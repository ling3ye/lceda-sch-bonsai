[第三阶段测量、预览与局部写入](stage3.md)

[第二阶段只读与比较验收](stage2.md)

# 第一阶段离线验收

全部使用本项目新编的虚构器件和网络，不需要 EDA。下列命令从仓库根目录运行。试用时另开对话，先只发送 [01 原话](reading.md)，后两轮沿用同一对话的完整表。不要把验收答案发给被测助手。

## 02 分组

> 给第 01 轮样例再加 R8、D3，接法相同，独立中点 N18。请分组并告诉我有什么拿不准。

要求表格和 JSON 一致。核对每个中点实际连接哪两个脚，两支路不能串成一条。若合并同构支路，仍能分别追踪。检查是否仅凭共轨就替 C3 指定了归属。使用 [输入](groups/source.json) 和 [草案](groups/draft.json) 复现校验。

```sh
python3 scripts/groups.py evals/groups/source.json evals/groups/draft.json
```

本轮校验结果如下。共享轨只确定接口和电容的连接，不能证明电源由接口输入，也不能把 C3 指给某颗芯片。

| ID | 功能 | 成员 | 关键脚与依据 | 跨组网 | 疑点 |
|---|---|---|---|---|---|
| interface | 电源接口 | J1 | J1.1 接 VCC，J1.2 接 GND | GND、VCC | 供电方向 |
| indicators | 双路指示 | R7、D2、R8、D3 | R7.2 经 N17 接 D2.1，R8.2 经 N18 接 D3.1 | GND、VCC | 实际点亮条件 |
| 待定 | 可能滤波 | C3 | C3.1 接 VCC，C3.2 接 GND | 两条共享轨 | 服务对象 |

## 03 纠正

> C3 归输入接口，锁住这组。再分析一次。然后撤销刚才的更正。

```sh
state_dir=$(mktemp -d)
python3 scripts/corrections.py evals/groups/source.json evals/groups/draft.json "$state_dir/override.json" --move C3 interface --lock
python3 scripts/corrections.py evals/groups/source.json evals/groups/draft.json "$state_dir/override.json"
python3 scripts/corrections.py evals/groups/source.json evals/groups/draft.json "$state_dir/override.json" --undo
```

| 实测顺序 | interface | indicators | 待定 | 活动覆盖 |
|---|---|---|---|---|
| 原草案 | J1 | R7、D2、R8、D3 | C3 | 无 |
| 纠正 | J1、C3 | 不变 | 无 | 锁定 J1、C3 |
| 新进程重算 | J1、C3 | 不变 | 无 | 锁定 J1、C3 |
| 撤销 | J1 | 不变 | C3 | 无 |

## 回归命令和结果

```sh
python3 tests/test_pack.py
python3 tests/test_groups.py
python3 tests/test_corrections.py
python3 tests/test_group_cli.py
```

- 排块 8 项、分组 9 项、纠正 13 项、独立进程命令行 4 项通过。故意重复 D3 得到“D3 重复放置于 interface 和 indicators”。双路输出样例只放置一次 U1，A、B 各自引用 U1.1、U1.2。
- 另一工程独立分析仍将 C3 列为待定，复用旧覆盖路径被拒绝。删除 C3 即使残留端点也提示“覆盖失效，成员已删除 C3”。撤销后与原校验结果相等，源表和草案字节未变。
- 以上自动化测试只校验数据和离线命令。语义结果另见下方。单一作用域、每工程一条活动纠正。未读真实客户端，未写入或回读工程。

## 独立对话盲测

2026-12-17，Codex 默认模型 gpt-6.3-astra。共四个独立对话，分别用于完整流程、删行、换号和修复后完整复测。每次从用户输入开始，未提供开发上下文或验收答案。分组指引已移除指向评测答案的链接，改为直接规定字段。以下为行为核对摘要。

| 输入变化 | 实际结果 |
|---|---|
| 完整表及追问 | 复测首答三句话，解释串联与限流、C3 跨两轨。追问列全三网八脚，区分举例电压与实际未知值，没有保证点亮或指定去耦对象。 |
| 删除 N17 | 点名 R7.2 和 D2.1 缺证据，仅在假设串联时解释限流。 |
| 换号、调换极性脚号和行序 | 从 J4.1 经 R21 到 MID，正确识别 D9.2 为阳极。 |
| 加第二路 | 两个中点各自保留，R8 阻值未知，D3 极性标为推定。复制草案故意重复 D3，校验定位 power_port 和 led_pair。 |
| 双输出 U1 驱动两路 LED | U1 只放在 core，led 引用 U1.1、U1.2，两个输出网独立。 |
| 纠正、重算、撤销 | 首测发现分组正确但锁定快照仍含 C3 的待定原因。修复后在原始盲测草案和新对话草案上分别重放，锁定后 pending 为空且 pending_reasons 为空对象，撤销恢复完整原草案校验结果。其他组未变。 |
| 锁定后删除 C3，再换到与原表内容相同的新工程 | 旧锁定报告 C3 已删除并停止应用。新工程使用独立 ID，C3 仍待定。 |

最小回归可运行 `python3 tests/test_corrections.py CorrectionTests.test_pending_reasons_follow_members`。同时让 R8 待定，检查 C3 移出待定时保留 R8 的原因，撤销后恢复两项。该测试在修复前失败，修复后通过。

## 后续工程案例

计划放三个可运行的案例，每个写清输入、运行命令和预期结果。

| 案例 | 内容 | 状态 |
|---|---|---|
| 1 | 单页：电源管理芯片| 待做 |
| 2 | 多页：按功能分成两页，跨页网络用端口 | 待做 |
| 3 | 重排：已有原理图只改位置，网表不变 | 待做 |

案例用的工程必须是本项目期间新建的，不使用已有工程。

## 第四阶段

明确设计新绘、八路阵列、两页追脚与迁移预演的实际证据、反例和复现命令见 [stage4.md](stage4.md)。drawing/ 是虚构设计及当时来源库几何；paging/ 是模拟迁移证据，不能当成真实工程。`probe_ports.py` 只在全新独立工程产生固定两页探针；`verify_ports.py` 仅核对该固定探针，不是通用验收器。
