# 明确设计的新绘

组合电路走[逐件输入和拓扑识别](topology.md)。本节说明指示支路的专用输入。

## 指示模板（第 12～13 轮）

仅支持一个明确输入、两脚接口、100nF 电容与 1～8 路电阻串联 LED 的单页模板。主机判断功能、设计连接和库选择，程序只计算与核对。用户题目「先告诉我还缺什么」先核对输入，不立即建工程。最小必要信息为完整逐脚连接表、来源库器件 ID/符号与真实引脚几何、LED 阳极/阴极脚号、输入端定义和明确参数；缺极性不得按常见习惯猜。

指示支路同样需要[独立电气依据](electrical.md)。工程库 UUID 与来源库 UUID 不可互换。实测 mapping 只适用于当前客户端，写前重新读取全部库几何；失配即停。

```sh
python3 "$SKILL_DIR/scripts/schematic.py" preview DESIGN.json LIBRARY.json --out .bonsai/preview
```

`plan.json` 含按通道的位号、参数、中点和逐脚网络映射；`preview.svg` 只是拓扑预览，器件以示意符号绘制，真实文字与符号边界由回读确认。私网名互不相同，与共享轨和目标工程网络不冲突；目标清单可用 `--occupied` 传 `{ "refs": [], "nets": [] }`。实际写入只接受新空白单页工程，因此不会追加到已有目标。第六路等参数例外必须给匹配标称值的独立库映射，拓扑例外拒绝，不补齐。

独立确认的设计连接表 `nets` 是固定模板默认的归属依据，另有完整归属表时放在 SPEC 的 `owners` 中。接口声明随归属表提供。计划 schema 3 按 `design.nets[网名].pins` 记录端点。程序在写前和回读时自动做全覆盖归属检查。模板按最高符号确定阵列间距，绘制标题、通道号及功能列名，保留支路标签，仅隐藏带电源地标识的公共轨重复名称。文字和符号重叠、出框、重复轨名、缺位号或参数均阻止通过。不能对旧图直接应用此显示策略。

授权新建后，使用真实设计及已核实的库映射。SKILL_DIR 指向本技能根目录。以下从对话项目目录执行，DESIGN.json、LIBRARY.json 为占位文件。已完成预览时沿用原 OUT，不再预览。

新绘获授权且尚未预览时直接执行 `auto DESIGN.json LIBRARY.json`。下方命令仅适用于已有通过的预览，[程序复算](panel.md)会自动使用登记的报告。

```sh
PROJECT_DIR="$(pwd -P)"
python3 "$SKILL_DIR/scripts/schematic.py" build DESIGN.json LIBRARY.json \
  --project-dir "$PROJECT_DIR" --journal .bonsai/build
```

`--project-dir` 是工程本身的目录，可新建或已有 docs/ 等资料。省略时取进程当前目录。默认文件为 `目录名.eprj3`，输入须放在同一项目根目录或其 .bonsai/ 内。可在 preview 和 build 同时用 `--name` 指定文件名主体，支持中文、数字、空格、下划线及连字符。项目里已存在工程索引、sch/、pcb/、panel/ 等设计内容时拒绝新建。禁止用其他目录重试。

build 在目标目录独占创建空的 folder 格式索引，通过 eda.py 按绝对路径后台打开，让客户端初始化文档。不调用 createProject 或查询默认工程根目录。等索引落盘后，核对磁盘原理图和图页 UUID、独占后台会话、唯一页、空白图元及基线后写。采用本版已实测的画布器件/导线 API，并用 Source 落盘屏障；不是 Source 器件写入测试。

程序从来源库几何计算器件锚点、姿态和原始引脚坐标，放置后先核对全部真实引脚再布线。写前检查异网引脚穿线、异网端点相交、零长度、正交和物理连通。电源地使用符号，共享轨为真实线；私网 R.2 到 D.1 为真实直线。未定级时只允许预览，build.py 在创建会话前拒绝缺级计划。每网填写 widths，含 level、source、version 和可选 current，示例为虚构数据。模板自动生成十级图例与 net-class.md，保存后核对导线宽度、图例示意条和文字。复杂同网分段按[执行与验收](wire-width.md#执行与验收)处理。未自动导入 PCB 规则。

保存后等待文档一致与 Source 落盘，回读后用明确设计、工程库引脚、真实锚点、JLCEDA v2 与 PADS 逐脚比对。记录 `before/after/receipt/registration/result`，失败记录 `incomplete.json` 并关闭本次会话；失败工程隔离，禁止连续重试。后续编辑使用 registration.json 的 path 和 target，日志可放在 .bonsai/edit 等独立目录。记录目录已存在即拒绝，不提供重复新绘恢复。原件和任何已有工程不写。

本节实测限单页两脚器件。隐藏脚、多单元、任意拓扑、自动绕障、通用碰撞/文字美化均未验证。不能用 verify_led.py 或 verify_layout.py 验收任意工程。


离线复核用 `python3 "$SKILL_DIR/scripts/schematic.py" verify DESIGN.json LIBRARY.json --after JOB/after.json`，输入必须与生成时一致。
