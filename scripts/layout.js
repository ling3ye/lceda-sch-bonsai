// Shared invoke body. All coordinates are in the active sheet's frame.
const {target, fields, action, baseline} = __CLI__.args;
async function guard() {
    const project = await eda.dmt_Project.getCurrentProjectInfo();
    const page = await eda.dmt_Schematic.getCurrentSchematicPageInfo();
    const doc = await eda.dmt_SelectControl.getCurrentDocumentInfo();
    if (project?.uuid !== target.project || doc?.parentProjectUuid !== target.project ||
        page?.uuid !== target.page || doc?.uuid !== target.page ||
        page.parentSchematicUuid !== target.schematic) throw Error("目标切换");
}
await guard();
if (!(await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:15000}))?.ok)
    throw Error("画布未就绪");
await guard();
const pages = (await eda.dmt_Schematic.getAllSchematicPagesInfo()).map(p=>p.uuid);
const objects = {}, library = {};
for (const kind of ["Arc","Bus","Circle","Object","Polygon"])
    if ((await eda["sch_Primitive"+kind].getAll()).length) throw Error("不支持 "+kind);
for (const [kind, keys] of Object.entries(fields)) {
    for (const item of await eda["sch_Primitive"+kind].getAll()) {
        const row = {kind};
        for (const key of keys) row[key] = item["getState_"+key]() ?? null;
        const id = row.PrimitiveId;
        if (!id || objects[id]) throw Error("图元 ID 异常");
        if (["part","netport"].includes(row.ComponentType)) {
            row.pins = await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(id);
            if (!action && row.ComponentType === "part") {
                const sym = row.Symbol;
                const g = await eda.lib_Symbol.getGeometry(sym.uuid,'project',row.SubPartName);
                library[row.Designator] = g?.pins.map(p=>[p.pinNumber,p.pinName]);
            }
        }
        if (kind !== "Attribute" || row.ValueVisible || row.KeyVisible) {
            const b = await eda.sch_Primitive.getPrimitivesBBox([id]);
            row.box = b && [b.minX,b.minY,b.maxX,b.maxY];
        }
        objects[id] = row;
    }
}
await guard();
if (!action) {
    const netlist = JSON.parse(await eda.sch_Netlist.getNetlist("JLCEDA"));
    const pads = await (await eda.sch_ManufactureData.getNetlistFile("audit","PADS")).text();
    await guard();
    const view={target,pages,objects,netlist,pads,library};
    if (__CLI__.args.asciiResult)
        return JSON.stringify(view).replace(/[^\x00-\x7F]/g,c=>
            '\\u'+c.charCodeAt(0).toString(16).padStart(4,'0'));
    return view;
}
