// Dedicated capability probe. Only empty, newly registered stage-4 projects.
const a=__CLI__.args, target=a.target;
async function guard(page) {
    if ((await eda.dmt_Project.getCurrentProjectInfo())?.uuid!==target.project) throw Error('工程切换');
    if (page && (await eda.dmt_SelectControl.getCurrentDocumentInfo())?.uuid!==page) throw Error('页切换');
}
await guard();
let pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();
if (pages.length!==1 || pages[0].uuid!==target.page) throw Error('需要新单页');
if ((await eda.sch_PrimitiveComponent.getAll()).some(p=>p.getState_ComponentType()!=='sheet') ||
    (await eda.sch_PrimitiveWire.getAll()).length) throw Error('图页非空');
const second=await eda.dmt_Schematic.createSchematicPage(target.schematic);
if (!second || !await eda.dmt_Project.waitForReady(target.project)) throw Error('新页失败');
pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();
if (pages.length!==2 || !pages.some(p=>p.uuid===second && p.parentSchematicUuid===target.schematic)) throw Error('页范围');
const views=[];
for (const [index,page] of [target.page,second].entries()) {
    await guard();
    const tab=await eda.dmt_EditorControl.openDocument(page);
    if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab)) throw Error('图页未就绪');
    await guard(page);
    const c=(await eda.sch_PrimitiveComponent.create(a.device,200,400,undefined,0,true,true,true)).toAsync();
    c.setState_Designator('J'+(index+1));c.setState_Name('2P');await c.done();
    const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(c.getState_PrimitiveId());
    if (!pins.some(p=>p.pinNumber==='1'&&p.x===220&&p.y===405) || !pins.some(p=>p.pinNumber==='2'&&p.x===220&&p.y===395)) throw Error('引脚不符');
    await eda.sch_PrimitiveWire.create([220,405,300,405],'CTRL');
    await eda.sch_PrimitiveWire.create([220,395,250,395,250,350],'RETURN');
    await eda.sch_PrimitiveComponent.createNetFlag('Ground','RETURN',250,350,0,false);
    if (index===0 || !a.omitSecond)
        await eda.sch_PrimitiveComponent.createNetPort(index===0?'OUT':'IN','CTRL',300,405,0,false);
    if (!await eda.sch_Document.save()) throw Error('保存失败');
    if (!(await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:30000}))?.ok) throw Error('文档未一致');
    await guard(page);
    const components=[];
    for (const p of await eda.sch_PrimitiveComponent.getAll()) {
        const row={id:p.getState_PrimitiveId(),type:p.getState_ComponentType(),ref:p.getState_Designator(),name:p.getState_Name(),net:p.getState_Net(),symbol:p.getState_Symbol(),x:p.getState_X(),y:p.getState_Y()};
        if (row.type!=='sheet')row.pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(row.id);
        components.push(row);
    }
    views.push({page,components,wires:(await eda.sch_PrimitiveWire.getAll()).map(p=>({id:p.getState_PrimitiveId(),net:p.getState_Net(),line:p.getState_Line()}))});
}
const ready=await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:30000});
const disk=await eda.sch_SourceDocument.waitForPersistReady({projectId:target.project});
if (!ready?.ok || !disk?.ok || disk.value?.notApplicable || disk.value?.pendingDocs?.length!==0 || disk.value?.pendingManifest) throw Error('落盘未确认');
await guard(second);
return {target,pages,views,netlist:JSON.parse(await eda.sch_Netlist.getNetlist('JLCEDA')),pads:await (await eda.sch_ManufactureData.getNetlistFile('ports','PADS')).text(),ready,disk};
