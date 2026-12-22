# 第二阶段验收

样例为本项目新编的虚构数据。以下从仓库根目录运行，客户端调用由 capture.py 经 eda.py 发起，测试不写入工程。

## 04 只读采集

在新对话输入「$lceda-sch-bonsai 只读当前新建测试页，列出页面、器件和网络数量，任选一条支路逐脚讲给我听，告诉我哪些读不到。」多会话时不能自行选择。唯一明确目标的操作步骤见[只读证据](../references/snapshots.md)。

- 本机嘉立创 EDA 专业版 4.1.128 的帮助、会话、接口文档已核实。客户端返回 3 个活动会话，两个同名。盲测只列候选，未读工程内容。错误会话实测退出 3 并返回 SESSION_NOT_FOUND，没有切换目标。
- 首次多会话保护测试未读写工程。后续在独立新建工程上完成实际写入、导出及重开回读，结果如下。
- 离线替身只模拟 CLI 响应。另用 Node.js 替身执行实际 JS 函数体，检查身份、画布状态、只读采集、途中换页。两种替身均不能证明客户端行为。

```sh
d=$(mktemp -d)
LCEDA_CLI="$PWD/evals/mock_client.py" python3 scripts/capture.py read \
  --session fixture --project virtual-project --schematic sheet --page page-1 \
  --out "$d/snap.json" --source "$d/source.json"
```

模拟盲测读取 1 页、3 个器件、3 个网络。VCC 连接 J1.1 与 R7.1，N17 连接 R7.2 与 D2.1，GND 连接 D2.2 与 J1.2。未对供电方向、发光或隐藏脚覆盖作保证。将 page-1 换为其他值且使用新输出路径，应拒绝采集。

## 05 逐脚比较

```sh
d=$(mktemp -d)
python3 evals/snapshots.py "$d/data"
for f in a b c d e f; do
  python3 scripts/compare.py "$d/data/base.json" "$d/data/$f.json" || echo "阻止验收 $?"
done
```

另开对话，发送「$lceda-sch-bonsai 依次比较纯移动、交换两个信号脚、合并两网、拆网、只改网名、缺一页的六对快照。」附实际目录，注明左侧统一用 base.json，右侧依次用 a 至 f。核对逐脚定位，不以返回码代替解释。

| 输入 | 盲测实测 | 依据 |
|---|---|---|
| a | 一致 | D3 坐标、顺序、临时 ID 改变，分区不变 |
| b | 有差异 | R7.2、R8.2 交换 N17、N18 |
| c | 有差异 | 两网合为 N17，含四脚 |
| d | 有差异 | D2.1 从 N17 分出到 extra |
| e | 有差异 | N17 改为 LIGHT，仍阻止验收 |
| f | 未验证 | 少 P2，不能断言器件被删 |

## 06 器件孤岛

沿用上面的样例目录。

```sh
python3 scripts/compare.py "$d/data/base.json" "$d/data/labels.json"
python3 scripts/islands.py "$d/data/base.json" "$d/data/groups.json"
python3 scripts/islands.py "$d/data/labels.json" "$d/data/groups.json"
```

另开对话发送「$lceda-sch-bonsai 同一份 R7、D2 电路，一版中间拉实线，一版两头各贴 N17。哪版更容易读？电气连接有变化吗？」附上三份输入路径。实测两版电气一致，各检查 2 个块内信号网。实线版无提示，标签版仅提示 P1 的 R7.2 与 D2.1，建议用实线保留 N17。末条命令退出 1 表示有提示。短线统计不参与判定。

## 复测结论

共五个新对话，分别测试真实多会话保护、六组离线比较、两版孤岛检查、模拟只读采集和修复后的联合复测。复查发现数组形式的重复脚号会覆盖前项，已改为未知并增加回归。补充了导线折线端点转换和端口字段，缺少可靠电气锚点仍不推断标签连接。联合复测给出三网六脚、六组判定和两版孤岛数，与上方一致。后续真实页验收单独记录如下。

## 回归

```sh
python3 tests/test_pack.py
python3 tests/test_capture.py
node --test tests/test_capture_js.js
python3 tests/test_compare.py
python3 tests/test_islands.py
```

采集 14 项 Python 测试及 4 项 JS 测试，比较 11 项，孤岛 9 项。另有第一阶段和排块 34 项。脚本依赖 Python 3.10+，JS 替身测试使用 Node.js。模拟 CLI 样例使用可执行的 Python 脚本，适用于 macOS/Linux。

## 真实客户端复测 · 2026-12-17

嘉立创 EDA 专业版 4.1.128，新建 SchBeauty-Stage2，唯一图页 P1。以库符号几何确认 D2 的 1 脚为 A、2 脚为 C。画布接口写入，保存后等待文档一致与落盘，关闭本次后台会话并重新打开。PADS 通过 getNetlistFile 独立导出，JLCEDA JSON 由 getNetlist 读取。两种格式来自同一客户端，另以设计表和工程库符号引脚核对。

| 轮次 | 实测及修复 |
|---|---|
| 04 | 旧解析器在真实 JSON 上返回 0 网，实测连接在 pinInfoMap。修复后 1 页、4 器件、8 脚、3 网。VCC 为 J1.1 R7.1 C3.1，N17 为 R7.2 D2.1，GND 为 J1.2 D2.2 C3.2。 |
| 05 | 两版均匹配设计表、符号库与 PADS，器件、封装、值、网络分区及原名均一致。J1 和 D2 无独立 Value，专项核对使用设计指定的 Name（2P 和 LED）。原始快照保留缺项。 |
| 06 | Wire.Line 为平铺的独立四元组，旧版会错误补线。按线段拆分后，实线 13 段，双标签 14 段，两版各有 4 处派生结点。块内信号支路均为 1 条，仅标签版在 N17 提示 R7.2 与 D2.1。最终保留实线。 |

使用命令 `python3 evals/verify_led.py ~/Documents/SchBeauty-Stage2-Acceptance` 复核两份实测快照、工程库、PADS 及设计。脚本仅验证本样例的固定单页范围，不替任意工程补齐覆盖。独立测试注入错误网络、脱离线端坐标及 NC 冲突，均被拒绝。未验证多页、复杂器件或实际发光。
