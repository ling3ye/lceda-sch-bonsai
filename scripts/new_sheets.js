// Only the default page of this build's fresh project may be expanded.
const {target, names} = __CLI__.args;
const ids = [target.page];
async function check(count) {
    if (!await eda.dmt_Project.waitForReady(target.project) ||
        (await eda.dmt_Project.getCurrentProjectInfo())?.uuid!==target.project)
        throw Error('工程身份变化');
    const rows = await eda.dmt_Schematic.getAllSchematicPagesInfo();
    if (rows.length!==ids.length || ids.some((id,i)=>!rows.some(r=>
        r.uuid===id && r.parentSchematicUuid===target.schematic &&
        (i>=count || r.name===names[i])))) throw Error('图页清单或名称变化 '+JSON.stringify(rows));
}
await check(0);
if ((await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!==target.page ||
    (await eda.sch_PrimitiveComponent.getAll()).some(c=>c.getState_ComponentType()!=='sheet') ||
    (await eda.sch_PrimitiveWire.getAll()).length) throw Error('默认页非空或已切换');
for (let i=0;i<names.length;i++) {
    if (i) {
        const id = await eda.dmt_Schematic.createSchematicPage(target.schematic);
        if (!id || ids.includes(id)) throw Error('新建图页失败');
        ids.push(id);
        await check(i);
    }
    if (!await eda.dmt_Schematic.modifySchematicPageName(ids[i],names[i]))
        throw Error('图页命名失败 '+names[i]);
    await check(i+1);
}
const disk=await eda.sch_SourceDocument.waitForPersistReady({projectId:target.project});
if (!disk?.ok || disk.value?.notApplicable || disk.value?.pendingDocs?.length!==0 || disk.value.pendingManifest)
    throw Error('分页未落盘');
return ids.map((page,i)=>({...target,page,name:names[i]}));
