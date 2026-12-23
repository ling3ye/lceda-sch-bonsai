const {target:t,op,port,expected} = __CLI__.args;
async function guard() {
    const doc=await eda.dmt_SelectControl.getCurrentDocumentInfo();
    if(doc?.uuid!==t.page || doc.parentProjectUuid!==t.project ||
       (await eda.dmt_Schematic.getCurrentSchematicPageInfo())?.parentSchematicUuid!==t.schematic)
        throw Error('目标切换');
}
if(!await eda.dmt_Project.waitForReady(t.project) ||
   (await eda.dmt_Project.getCurrentProjectInfo())?.uuid!==t.project) throw Error('工程切换');
const pages=await eda.dmt_Schematic.getAllSchematicPagesInfo();
if(pages.length!==expected.length || pages.some(p=>!expected.includes(p.uuid) ||
    p.parentSchematicUuid!==t.schematic)) throw Error('页清单变化');
if(op==='focus'){
    const tab=await eda.dmt_EditorControl.openDocument(t.page);
    if(!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab)) throw Error('未就绪');
    await guard();
    return true;
}
await guard();
if(op==='image' || op==='vectors'){
    const file=op==='vectors' ? await eda.sch_ManufactureData.getSvgFile('audit')
        : await eda.sch_ManufactureData.getPngFile('migration',{width:2000});
    const data=new Uint8Array(await file.arrayBuffer());
    let s='';
    for(let i=0;i<data.length;i+=8192)s+=String.fromCharCode(...data.slice(i,i+8192));
    return btoa(s);
}
let id;
if(op==='new' && pages.length===1){
    id=await eda.dmt_Schematic.createSchematicPage(t.schematic);
    if(!id || !await eda.dmt_Project.waitForReady(t.project)) throw Error('创建页失败');
} else if(op==='port' && pages.length===2){
    const c=await eda.sch_PrimitiveComponent.createNetPort(port.direction,port.name,...port.at,0,false);
    id=c.getState_PrimitiveId();
    if(!id) throw Error('端口失败');
} else throw Error('操作不符');
if(op==='port'){
    await guard();
    if(!await eda.sch_Document.save()) throw Error('保存失败');
}
const ready=await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:30000});
const disk=await eda.sch_SourceDocument.waitForPersistReady({projectId:t.project});
if(!ready?.ok || !disk?.ok || disk.value?.notApplicable || disk.value?.pendingDocs?.length!==0 ||
   disk.value.pendingManifest) throw Error('落盘未确认 '+JSON.stringify(disk));
return {id,ready,disk};
