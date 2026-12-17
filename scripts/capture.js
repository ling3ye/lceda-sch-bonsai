// LCEDA-Pro invoke 的异步函数体。只查询已聚焦的图页。
const {expected, fields} = __CLI__.args;
async function identify() {
    const project = await eda.dmt_Project.getCurrentProjectInfo();
    const page = await eda.dmt_Schematic.getCurrentSchematicPageInfo();
    const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
    if (!project?.uuid || !page?.uuid || doc?.uuid !== page.uuid ||
        doc.parentProjectUuid !== project.uuid || !page.parentSchematicUuid)
        throw Error("当前焦点或工程归属无法确认");
    return {project: project.uuid, title: project.friendlyName || project.name,
            schematic: page.parentSchematicUuid, page: page.uuid, name: page.name};
}
const target = await identify();
if (!expected) return target;
async function check() {
    const now = await identify();
    for (const key of ["project", "schematic", "page"])
        if (now[key] !== expected[key]) throw Error("目标已切换");
}
await check();
if (!(await eda.sch_Document.waitForAllDocsConsistent({timeoutMs: 10000}))?.ok)
    throw Error("画布尚未就绪");
await check();
const missing = [];
function pick(obj, kind) {
    const row = {};
    for (const field of fields[kind]) {
        try { row[field] = obj["getState_" + field]() ?? null; }
        catch { missing.push(kind + "." + field); }
    }
    return row;
}
const pages = await eda.dmt_Schematic.getCurrentSchematicAllSchematicPagesInfo();
const components = [];
for (const c of await eda.sch_PrimitiveComponent.getAll()) {
    const row = pick(c, "Component");
    if (row.ComponentType === "part" && row.PrimitiveId) {
        try { row.pins = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(row.PrimitiveId); }
        catch { missing.push("pins " + row.Designator); }
    }
    components.push(row);
}
const wires = (await eda.sch_PrimitiveWire.getAll()).map(w => pick(w, "Wire"));
const wireIds = new Set(wires.map(w => w.PrimitiveId));
const attrs = (await eda.sch_PrimitiveAttribute.getAll()).map(a => pick(a, "Attribute"))
    .filter(a => wireIds.has(a.ParentPrimitiveId));
let netlist;
try { netlist = JSON.parse(await eda.sch_Netlist.getNetlist("JLCEDA")); }
catch { missing.push("JLCEDA 网表不可用"); }
await check();
return {target, pages: pages.map(p => p.uuid), components, wires, attrs, netlist, missing};
