# 明确设计的新绘（第 12～13 轮）

仅支持一个明确输入、两脚接口、100nF 电容与 1～8 路电阻串联 LED 的单页模板。主机判断功能、设计连接和库选择，程序只计算与核对。用户题目「先告诉我还缺什么」先核对输入，不立即建工程。最小必要信息为完整逐脚连接表、来源库器件 ID/符号与真实引脚几何、LED 阳极/阴极脚号、输入端定义和明确参数；缺极性不得按常见习惯猜。

设计格式见 `evals/drawing/single.json`、`eight.json`，来源库几何见 `library.json`。这是虚构验收设计，不能当作用户的设计或工程库 UUID 来源。工程库 UUID 与来源库 UUID 不可互换。实测 mapping 只适用于当前客户端，写前重新读取全部库几何；失配即停。

```sh
python3 scripts/draw.py evals/drawing/single-widths.json evals/drawing/library.json --out out/my-preview
python3 scripts/draw.py evals/drawing/eight.json evals/drawing/library.json --out out/eight-preview
```

`plan.json` 含按通道的位号、参数、中点和逐脚网络映射；`preview.svg` 只是拓扑预览，红色线段代表器件，不是真实符号或文字边界。私网名互不相同，与共享轨和目标工程网络不冲突；目标清单可用 `--occupied` 传 `{ "refs": [], "nets": [] }`。实际写入只接受新空白单页工程，因此不会追加到已有目标。第六路等参数例外必须给匹配标称值的独立库映射，拓扑例外拒绝，不补齐。

授权新建后使用真实设计及已核实的库映射执行，以下参数为占位示例，每次换唯一名称和记录目录。

```sh
python3 scripts/build.py DESIGN.json LIBRARY.json \
  --name SchBeauty-Stage4-MyTest --journal out/my-test
```

唯一 EDA 入口是 eda.py。build.py 创建自己的后台会话，通过客户端新建工程，按实际落盘路径重新打开。只等待已创建工程初始化，不重复创建原理图。核对新 UUID、独占后台会话、唯一页、空白图元及基线后写。采用本版已实测的画布器件/导线 API，并用 Source 落盘屏障；不是 Source 器件写入测试。

程序从来源库几何计算器件锚点、姿态和原始引脚坐标，放置后先核对全部真实引脚再布线。写前检查异网引脚穿线、异网端点相交、零长度、正交和物理连通。电源地使用符号，共享轨为真实线；私网 R.2 到 D.1 为真实直线。未定级时只允许预览，build.py 在创建会话前拒绝缺级计划。每网填写 widths，含 level、source、version 和可选 current，示例为虚构数据。模板自动生成十级图例与 net-class.md，保存后核对导线宽度、图例示意条和文字。复杂同网分段按[执行与验收](wire-width.md#执行与验收)处理。未自动导入 PCB 规则。

保存后等待文档一致与 Source 落盘，回读后用明确设计、工程库引脚、真实锚点、JLCEDA v2 与 PADS 逐脚比对。记录 `before/after/receipt/registration/result`，失败记录 `incomplete.json` 并关闭本次会话；失败工程隔离，禁止连续重试。记录目录已存在即拒绝，不提供重复新绘恢复。原件和任何已有工程不写。

目前真实验证仅当前版本的固定单页两脚器件。隐藏脚、多单元、任意拓扑、自动绕障、通用碰撞/文字美化均未验证。不能用 verify_led.py 或 verify_layout.py 验收任意工程。
