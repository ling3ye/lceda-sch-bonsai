# 分页规则

## 什么时候分页

分页是功能决定，不是放不下才分。

- 同一个功能的块留在同一页。
- 一页放不下时，按顺序处理：合并同构实例、压缩说明文字、收紧框内边距，仍放不下才分页。
- 准备分页前，先报告是哪几块超界、差多少，不要悄悄挪到下一页。
- 页名用这一页的主要功能，例如“P1 电源与主控”。

## 跨页连接

- 同一个网络出现在多页时，每一页都要放端口；客户端同名导线是否合并取决于实际作用域，见下方实测修正。
- 端口方向按真实信号方向标：输入、输出、双向。

## 每页都要满足

- 页面右下角标题栏区域不放器件、框和文字。
- 每页至少有一个功能块，不留空白页。

## 第 14 轮实际边界与命令

已实现 `scripts/paging.py` 的整工程范围/逐脚分区校验、单个完整模块的对象迁移预演、OUT → IN 端口映射、跨页信号双向追脚及迁移后离线对照。输入必须提供工程身份、完整期望页与已采集页、逐脚网络和作用域、对象归属、端口方向及真实接线证据；不从截图补全。

```sh
python3 scripts/paging.py preview evals/paging/before.json evals/paging/request.json
python3 scripts/paging.py trace evals/paging/after.json evals/paging/signal.json
python3 scripts/paging.py compare evals/paging/before.json evals/paging/request.json --after evals/paging/after.json
```

`signal.json` 是 `request.json` 的同一条 signal 定义。以上 before/after 是模拟，不能宣称迁移已发生。输出保留证据等级。完整模块必须包含器件、线、文字及附属符号，锁定、遗漏、第二条跨界信号、未知共享轨、非新目标页都阻止预演。模块外对象、原器件身份与属性、逐脚连接和作用域必须保持，仅指定成员的页归属可变化。真实执行范围见下文。禁止删建器件替代保身份迁移。

本机 4.1.128 两页专用探针实测：`createNetPort('OUT'/'IN', name, x, y)` 的 Name 是端口名；创建后 Net 与 Name 均为 CTRL，工程库符号名 Netport-OUT/IN、脚类型 OUT/IN，连接锚点为传入坐标。实际导线连接到两个端口的脚，PADS 与 JLCEDA 均读到 J1.1 ↔ J2.1。

**修正前文的绝对表述**：该版同一原理图默认作用域里，即使第二页漏 CTRL 端口，同名导线仍被导出为一个网络。因此“只靠同名不会跨页”不是已成立的客户端事实。技能仍要求两页都有方向正确且接实线的端口，漏一个即阻止可追踪性验收，电气同网不能抵消。层次/隔离域同名网络尚未真实验证；不得把此探针的作用域结论扩展到多个原理图、Board 或层次工程。同名异域输入在离线核对中被拒绝，缺页也被拒绝。

## 真实迁移的受限入口

仅适用于用户授权在新建独立工程复现固定指示模块。信号方向由测试设计明确给定，J1.1 为外部控制输入的接入点，信号由 P1 送到 P2 的 R7.1。R7 和 D2 串联，两侧各有本地 GND 符号。已存在的两段 CTRL 引线分别属于接口和指示模块。无须切割实线。对其他工程、其他拓扑、跨边界连续实线、未知共享轨或层次作用域，仅提供预演。用户只要求预览时用上面的离线命令。

先核实 easyeda-cli 当前帮助、文档和模式。以下命令在 4.1.128 半离线环境运行，每次换未使用的工程名和记录目录。

```sh
python3 scripts/migrate.py --name SchBeauty-Stage4-MyMove --journal out/my-move
python3 evals/verify_migration.py out/my-move
```

1. 脚本只接受新建工程名。先在 P1 画出固定设计，保存并重开，复核来源库、逐脚分区、实际锚点和设计表。保留 stable.json、original.png、before.json、request.json 和 preview.json。预演列明移动对象、留在 P1 的对象、两页端口及坐标。
2. 按 UUID 新建同一原理图的空白 P2，关闭专用会话。eda.py 在磁盘上按图元 ID 转移 COMPONENT、WIRE 及其 ATTR 和 LINE，保留原库依赖和 Unique ID。两页均通过客户端 format validate 后，重新核对磁盘基线和活动会话再替换。原始两页保存在记录目录。两次文件替换没有跨文件事务保障。
3. 重开核对原对象，再通过客户端在 P1 和 P2 分别添加 OUT 和 IN，保存并等画布一致及落盘。两页分别采集后再关闭重开，核对整个原理图的 JLCEDA 和 PADS、器件身份与原有属性、实际端口脚和线端。Channel ID 随页归属变化，独立检查。派生属性按宿主和内容比较，图纸时间不参与电路对象比较。
4. 失败保留未完成记录和工程，禁止在现场连续重试。上面的专用复核器从原始回读重建证据。旧的 verify_ports.py 只用于 J1/J2 端口探针。两者均不适用任意工程。
