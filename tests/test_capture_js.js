// 用内存替身运行实际 invoke 函数体，不启动客户端。
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const AsyncFunction = (async () => {}).constructor;
const invoke = new AsyncFunction("eda", "__CLI__", fs.readFileSync(
    require.resolve("../scripts/capture.js"), "utf8"));

const expected = {project: "p", page: "a", schematic: "s"};
const args = {expected, fields: {Component: ["PrimitiveId", "ComponentType", "Designator"]}};
function client() {
    let page = "a";
    return {
        switchPage() { page = "b"; },
        dmt_Project: {getCurrentProjectInfo: () => ({uuid: "p"})},
        dmt_SelectControl: {getCurrentDocumentInfo: () => ({uuid: page, parentProjectUuid: "p"})},
        dmt_Schematic: {
            getCurrentSchematicPageInfo: () => ({uuid: page, parentSchematicUuid: "s"}),
            getCurrentSchematicAllSchematicPagesInfo: () => [{uuid: "a"}]
        },
        sch_Document: {waitForAllDocsConsistent: () => ({ok: true})},
        sch_PrimitiveComponent: {
            getAll: () => [{getState_ComponentType: () => "part", getState_PrimitiveId: () => "id",
                            getState_Designator: () => "J1"}],
            getAllPinsByPrimitiveId: () => [{pinNumber: "1"}]
        },
        sch_PrimitiveWire: {getAll: () => []},
        sch_PrimitiveAttribute: {getAll: () => []},
        sch_Netlist: {getNetlist: () => '{"components":[]}'}
    };
}

test("仅回显不采集", async () => {
    const c = client();
    delete c.sch_Document;
    assert.equal((await invoke(c, {args: {}})).page, "a");
});
test("只读采集", async () => {
    const output = await invoke(client(), {args});
    assert.equal(output.components[0].pins[0].pinNumber, "1");
});
test("网表读取时切换图页", async () => {
    const c = client();
    c.sch_Netlist.getNetlist = () => { c.switchPage(); return "{}"; };
    await assert.rejects(invoke(c, {args}), /切换/);
});
test("画布未就绪", async () => {
    const c = client();
    c.sch_Document.waitForAllDocsConsistent = () => ({ok: false});
    await assert.rejects(invoke(c, {args}), /尚未就绪/);
});
