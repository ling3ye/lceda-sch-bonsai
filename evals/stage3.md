# 第三阶段验收

从仓库根目录执行。输入均为本项目新建的电路或脱敏的几何样例。离线命令不写客户端。完整实测材料在本机文稿目录，不提交会话、绝对路径配置、原始工程或网表到仓库。

## 07 和 08

```sh
d=$(mktemp -d)
p=evals/layout
python3 scripts/measure.py --raw "$p/objects.json" --plan "$p/groups.json" --out "$d/layout-plan.json"
python3 scripts/lint.py --dry-run --raw "$p/mock.json" --plan "$p/bands.json" --out "$d/moves.json" --svg "$d/preview.svg"
python3 tests/test_layout.py
```

- objects 保留实测边界，ID 重编。R12345678 符号回读 270°，位号和 Name 各 90°。短说明时左、下由说明决定，右为 Name 属性，顶为 VCC。加长两行文字后，右边由 1010 变为 1028.38916015625，来源变为说明。两次内容框分别为 [900,350,1010,538] 和 [900,350,1028.38916015625,538]，两次均用整组 getPrimitivesBBox 交叉核对。后者外框 [880,330,1048.38916015625,588]。删除旋转位号 box 或说明边界均阻止排版。跨组实线放 outside，框仅包组内明确归属内容。
- mock 和 bands 是用于相对位置的虚构样例，不能当作真实 U1 电路。选择 bands 使输入、保护上下同列，间隔 30，主控位移为零。重复预览一致。将 area 右边从 1110 改为 360，宽度只剩 300，指示框宽 318.5，超宽 18.5，实际右侧越界 38.5，换行不能解决。自动化测试另缩窄至差 12，检查标题栏、锁区和高度。SVG 仅画外框。实机页另跑同一预览流程，未将排块结果写入。

## 09～11

```sh
p=evals/layout
python3 scripts/emit.py --raw "$p/page.json" --plan "$p/module.json" --design "$p/design.json" --group indicator --op move --delta 20 0
python3 scripts/emit.py --raw "$p/page.json" --plan "$p/module.json" --design "$p/design.json" --group indicator --op route --net N17
python3 tests/test_emit.py
python3 tests/test_route.py
node --test tests/test_emit_js.js
```

page 为重编 ID 并精简属性的离线输入。两个操作独立预演。框标题正例见 test_frame，标题失败替身运行真实 JS 函数体，另测未完成操作目录阻止重试。已有框不能再套一层。真实回读离线复核如下。

```sh
a="$HOME/Documents/SchBeauty-Stage3-Acceptance"
r="$a/Review"
python3 scripts/emit.py --raw "$r/stable.json" --plan "$r/plan.json" --design "$a/design.json" --group indicator --op frame --after "$r/second.json"
python3 evals/verify_layout.py "$a"
```

专项脚本核对三步实际回读、重复操作、PADS、重开和两个独立工程反例。重新写入只能在另建的独立测试工程，按[操作说明](../references/layout.md)用新身份、新 ID 和实际基线，不能重放本机记录。

| 轮次 | 实际结果 | 反例 |
|---|---|---|
| 09 | 原位新增虚线框 [502,360,820.5,608] 和 LED indicator 标题 (522,588)。第二次同目录调用无写入，另行读回与首次相同，手画框保留 | 模拟标题失败，副本仅留下框，原件不变，未完成记录阻止重试 |
| 10 | 20 个可见图元或属性右移 20。框、说明、标签、引脚和所有线段相对位置一致。范围外零变化 | 真实 VCC 线跨块接 R7.1，写前拒绝。另测锁、共享、碰撞、锚点缺失和漏移说明 |
| 11 | 两根 N17 短线和随附标签替换为 (630,490) 到 (730,490) 单段，一处同名标注。孤岛 1 → 0 | 真实增加 R9.1 后列出三个端点并拒绝。另测额外引用、障碍、分支、自动名和改名 |

Review 为独立单页，5 器件、3 网、10 脚，在原四器件设计上加一颗跨 VCC/GND 的测试负载。J1、D2 按独立设计取 Name，其余取 Value。两版均与工程库、PADS、JLCEDA、独立设计和锚点一致。仅适用于已核实的单页单单元全接通样例。导图只验证观感。重开比较保留可见属性宿主、样式、几何和重复数量，忽略派生属性 ID 和图纸时间，不断言隐藏元数据字节相同。

## 独立盲测

2026-12-17 共六个全新对话。只发送各轮题目和输入路径，禁止修改源码或工程。前两次分别验证边界与缺说明、同带锁定与窄页。后三次分别提供实际加框、移动和改线前后包。只给首次加框回读时，助手明确拒绝推断第二次幂等。联合复测增加第二次真实回读，正确区分观察结果与亲自写入，确认一框一标题、移动后保护范围、同名实线及两个反例。助手还指出真实页没有 U1，主控锁定仅在离线排版样例验证。真实写入由开发对话在隔离环境完成。

复测时从 docs/agent-iterations.md 复制对应试用题，不发此页。用 objects/groups、mock/bands 和对应实测输入。只给必要文件，不发 result.json、报告、开发记录或评测答案。
