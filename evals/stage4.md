# 第四阶段验收 · 2026-12-17

使用当前宿主进行语义判断与库映射确认，程序执行可复现几何与逐脚校验，没有第二套模型服务。样例是虚构指示支路，不是性能或选型建议。本次未修改既有第二/第三阶段工程或用户工程。HEAD 起点 c1d1e15，起始工作区干净。

客户端嘉立创 EDA 专业版 4.1.128.eafc08c8，路径 `/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro`；doctor connected/versionMatch 为 true，HALF_OFFLINE，端点 JLCEDAPro99e5d1dc。本次重新查询四个既有活动会话，均保留。所有 EDA 调用经 eda.py；先查询当前帮助和 API，未复制入口文件或复用旧会话。新建自己的后台会话和全新工程，按实际路径重开，确认 UUID、单页与空白基线。采用已实测画布创建接口，保存后等 waitForAllDocsConsistent 和 Source waitForPersistReady；不声称实测了 Source 器件创建。

## 第 12 轮

正例输入 `drawing/single.json` 和 `drawing/library.json`：J1 输入定义明确、C3=100nF、R7=1kΩ、D2.1=A / D2.2=C。4 器件、8 脚、3 网。程序按真实符号引脚偏移、旋转与镜像算摆放和导线；写入后核对原始锚点。独立设计、工程库脚号/脚名、JLCEDA v2、PADS、实际导线几何均一致。关闭会话后重新打开，结果仍一致，实际图元可编辑。导图仅证明观感。

```sh
python3 scripts/draw.py evals/drawing/single.json evals/drawing/library.json --out out/single-preview
python3 scripts/build.py evals/drawing/single.json evals/drawing/library.json \
  --name SchBeauty-Stage4-NewSingle --journal out/new-single
# 已有证据包，离线复核，不写 EDA：
python3 scripts/draw.py evals/drawing/single.json evals/drawing/library.json \
  --out out/verify-single --after ~/Documents/SchBeauty-Stage4-Acceptance/Single-Delivery/reopened.json
```

缺极性时只问设计方确认哪脚阳极/阴极，不按库常识代用户确认。交换连接表中 D2.1/D2.2 在写前拒绝。其他反例：漏脚、错误库极性/身份、无输入、目标重名、未知参数库映射、零长度/斜线、跨异网脚或线端、穿符号本体、物理孤岛、基线变化、落盘未排空。未知电压、电流与 PCB 线宽列待核；显示线宽默认值不是已验证电流等级。有来源与版本的显示线宽计划可写回核对，但完整图例和 PCB 规则未实现。

## 第 13 轮

`drawing/eight.json`：18 器件、36 脚、10 网。八路中点 N17～N24 独立，共享 VCC/GND 为真实轨；第六路 R12=2kΩ 使用 `0603WAF2001T5E` 独立库映射，其余为 1kΩ。逐通道映射在 plan/result 中，不只比较总数量。写入与重开后均与设计逐脚一致。目标重名预检与空白单页写入约束同时生效，不支持往任意已有工程追加。

```sh
python3 scripts/draw.py evals/drawing/eight.json evals/drawing/library.json --out out/eight-preview
python3 scripts/draw.py evals/drawing/reused-mid.json evals/drawing/library.json --out out/rejected
# 上条应非零退出：第六路错误复用第二路 N18，且与连接表 N22 不符。
python3 scripts/build.py evals/drawing/eight.json evals/drawing/library.json \
  --name SchBeauty-Stage4-NewEight --journal out/new-eight
```

参数例外必须匹配已确认的来源库标称值，不能只把 1kΩ 器件 Value 改成 2kΩ。拓扑例外需新设计，不补齐。仅支持 1～8 路、固定两脚器件模板；不是任意阵列自动绘图。

## 第 14 轮

**首版 1bd26bb 的范围**　对象/端口映射预演、两页完整范围检查、按作用域双向追脚、整工程离线比较已实现。两页 CTRL/RETURN 专用探针真实新画并回读，固定 J1/J2 共 4 脚；CTRL=J1.1/J2.1，RETURN=J1.2/J2.2。OUT/IN 的 Name、Net、工程库符号与脚类型、实际锚点和实线均核实。PADS/JLCEDA 分区一致。

实测漏第二页端口时，默认同原理图内 CTRL 仍在网表合并。因此修正 paging.md 的“无端口不能跨页”绝对说法。trace 仍明确拒绝缺端口，连接一致不能替代可追踪性验收。同名异域、缺页、错误方向、额外端点、未知端口接线与作用域语义的拦截为离线验证；层次/隔离域没有真实验证。

首版当时没有核实到能迁移单个完整模块并保留器件身份的接口。未用删建器件冒充迁移，**未进行真实模块跨页迁移**。模拟 before/after 不证明真实写入；只保留迁移预演，明确未验证。

```sh
python3 scripts/paging.py preview evals/paging/before.json evals/paging/request.json
python3 scripts/paging.py compare evals/paging/before.json evals/paging/request.json --after evals/paging/after.json
python3 evals/verify_ports.py ~/Documents/SchBeauty-Stage4-Acceptance/Ports/after.json out/ports-trace
python3 scripts/paging.py trace out/ports-trace/bundle.json out/ports-trace/signal.json
# 新建独立探针，不能用旧名称或旧记录目录：
python3 evals/probe_ports.py --name SchBeauty-Stage4-NewPorts --journal out/new-ports
python3 evals/probe_ports.py --name SchBeauty-Stage4-NewMissing --journal out/new-missing --omit-second
```

verify_ports.py 仅适用这个固定两接口探针；verify_led.py 和 verify_layout.py 仍是旧阶段固定验收器。都不能作为任意工程通用验收器。paging.py 的输入为显式证据包，simulation 保持 simulation，不凭手写 wire_verified 推断客户端实测。

## 自测、盲测与故障修复

每轮运行 test_pack.py（8 项）和相关新增测试。最终逐个执行 tests/test_*.py：141 项，Node tests/test_*_js.js：16 项，全部通过。新增 Python 41 项、JS 7 项，共新增 48 项；合计 157 项。

五个没有开发上下文的新对话只收到题目和必要输入，禁止改源码/工程与读取开发记录。前三个分别检验缺极性、八路/复用中点、跨页模拟/漏端口/同名异域/缺页。第四个复测真实单路包、交换 LED 脚号、完整与漏端口真实两页包。第五个复测最终八路重开包及两页重开包，明确区分计划导线条目和实际 Wire 对象。全部正确区分亲自写入、真实回读包与模拟结果；未泄露结果文件或验收答案。默认模型由新对话选择，实际为 gpt-6.1-sol medium。对话 ID：01a2839c-ae00-7013-a41b-5734ecf70b0c、01a2839e-9933-7ba2-8600-1466ed52f2d3、01a2839e-cc5f-7753-83c2-aa81ab3042e9、01a283a0-f5d9-79a3-a7fa-b4c44b9fff5f、01a283a5-a320-7e11-ab3d-3c259af7ec70。

真实故障均保留现场并换新工程复测：

| 现场 | 原因与处理 |
|---|---|
| SchBeauty-Stage4-Single | 新工程会异步初始化默认原理图，额外显式创建导致两份。隔离，后续只等待默认页，不重复创建。 |
| SchBeauty-Stage4-Single-Verified | CLI open 返回后数据尚未加载，立即 waitForReady 返回 false。隔离，改为有界只读探测身份/页，再调用屏障。 |
| SchBeauty-Stage4-Single-Retest | LIB_Device.get 详情用 association.symbol，而搜索摘要用 symbol。写前失败无器件，按真实详情修复。 |
| SchBeauty-Stage4-Single-Final | 旋转接口让 VCC 线经过另一引脚，实测 J1.1/J1.2/C3/R7 电源侧合到 GND。隔离，改镜像保留脚的上下顺序，并加异网引脚/线端与物理连通预检。新工程通过。 |

Single-Pass 与 Eight 是较早通过版；Delivery 收紧随通道数变化的轨端，独立新建并重开复核。实际导线比较使用每个四元组独立线段，再按同网同轴区间归一，容许客户端拆分/方向变化；另检查真实连通，不将记录空隙补线。这个新绘验收不替代已有整理流程对重复线段数量的保护。

## 本机交付

工程根目录 `~/Documents/LCEDA-Pro/projects/`：

- 单路：`SchBeauty-Stage4-Single-Delivery/SchBeauty-Stage4-Single-Delivery.eprj3`
- 八路：`SchBeauty-Stage4-Eight-Delivery/SchBeauty-Stage4-Eight-Delivery.eprj3`
- 两页探针：`SchBeauty-Stage4-Port-Delivery/SchBeauty-Stage4-Port-Delivery.eprj3`
- 漏端口反例：`SchBeauty-Stage4-Port-Missing/SchBeauty-Stage4-Port-Missing.eprj3`

验收资料 `~/Documents/SchBeauty-Stage4-Acceptance/`，含 Single-Delivery、Eight-Delivery 的计划、预览、写入前后、重开、真实 PNG、PADS；Ports/Ports-Missing 包含双页真实证据及专项核对。Quarantine 存失败说明与指向原工程的路径，原现场完整保留。本机 API 文档查询在仓库 out/stage4，忽略产物不进 git。

首版局限包括保身份迁移未验证、通用多页/层次作用域、隐藏脚、多单元、复杂器件、自动绕障、完整锁枚举、完整文字碰撞与线宽图例/PCB 规则仍未实现或未验证。新绘只接受空白独立单页，缺关键设计信息不能套用样例。

## 第 14 轮补测 · 保留原图元的真实迁移

本节更新首版结论。4.1.128.eafc08c8 半离线模式，新建 SchBeauty-Stage4-Migration14。由客户端建立 P1 基线，明确外部驱动由 J1.1 接入。CTRL 在同页两端已有独立引线。迁移前后及重开均有 3 个器件、6 个引脚、3 个网络。

| 核对项 | 迁移前 | 保存并重开后 |
|---|---|---|
| 接口 J1 | P1，gge1 | P1，gge1 |
| 电阻 R7 | P1，gge2 | P2，gge2 |
| LED D2 | P1，gge3 | P2，gge3 |
| CTRL | J1.1、R7.1 | J1.1 经 P1 OUT、P2 IN 接 R7.1 |
| N17 | R7.2、D2.1 | 原实线整体迁至 P2 |
| GND | J1.2、D2.2 | 两页保留本地地符号，原端点不变 |

6 个主图元连同线段和属性共迁移 70 条记录。范围外 4 个主图元及其属性无可见或电气差异。器件 PrimitiveId 和 UniqueId 保持，R7 和 D2 的 Channel ID 从 $1I3、$1I4 变为 $2I1、$2I2。图纸时间、派生属性 ID 不作字节比较。两页格式校验各零错误，有默认画布缺省警告 COMPANION_MISSING 和单文件无法核实外部原理图引用的提示 REF_UNVERIFIABLE。重开按实际工程、原理图和页 UUID 核对归属。

```sh
python3 scripts/migrate.py --name SchBeauty-Stage4-AnotherMove --journal out/another-move
python3 evals/verify_migration.py ~/Documents/SchBeauty-Stage4-Acceptance/Migration14
python3 tests/test_migration.py
python3 tests/test_paging.py
```

第一条只在已授权新建的测试范围内使用，每次换名和目录。第二条只读已有原始回读包。专项验收仅适用这套固定设计。真实写入不接收外部工程路径。按[分页说明](../references/paging.md)检查限制。两次替换无法保证跨文件原子性。

本轮补充 11 项回归，全部 Python 152 项及 JavaScript 16 项通过。独立对话 01a28462-e470-71b0-a567-ad48b92ab103 复核 Move14B 原始包，正确追到 R7.1。分别对写后和重开数据模拟漏端口、同名异域、缺页，6 次均拒绝。

补测使用两个独立新对话。Move14B 的盲测覆盖正反向追脚和三类反例。交付工程由独立复测对话在允许读取设计与库映射后执行完整 verify_migration.py，退出码 0，确认 CTRL 接到 P2 的 R7.1。两次均只读回读包，客户端操作由开发对话完成。
