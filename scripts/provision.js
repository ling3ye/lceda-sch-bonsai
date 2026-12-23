const a=__CLI__.args;
if (a.op==='probe') return {project:(await eda.dmt_Project.getCurrentProjectInfo())?.uuid, pages:await eda.dmt_Schematic.getAllSchematicPagesInfo()};
if (!await eda.dmt_Project.waitForReady(a.project)) throw Error('工程未就绪');
const p=await eda.dmt_Project.getCurrentProjectInfo();
if (p?.uuid!==a.project) throw Error('工程身份不符');
const pages=(await eda.dmt_Schematic.getAllSchematicPagesInfo()).filter(page=>!a.page || page.uuid===a.page);
if (a.op==='setup') {
    if (pages.length!==1) throw Error('需要唯一默认图页，初始化未稳定');
    const tab=await eda.dmt_EditorControl.openDocument(pages[0].uuid);
    if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab)) throw Error('图页未就绪');
    if (a.fresh) {
        const disk=await eda.sch_SourceDocument.waitForPersistReady({projectId:p.uuid});
        if (!disk?.ok || disk.value?.notApplicable || disk.value?.pendingDocs?.length!==0 || disk.value.pendingManifest)
            throw Error('新建工程未落盘');
    }
    return {project:p.uuid,title:p.friendlyName||p.name,schematic:pages[0].parentSchematicUuid,page:pages[0].uuid,name:pages[0].name};
}
throw Error('未知操作');
