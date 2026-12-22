const a=__CLI__.args;
if (a.op==='roots') return await eda.sys_FileSystem.getProjectsPaths();
if (a.op==='create') {
    if (await eda.dmt_Project.getCurrentProjectInfo()) throw Error('需要无工程后台会话');
    const roots=await eda.sys_FileSystem.getProjectsPaths();
    const project=await eda.dmt_Project.createProject(a.name,a.name,undefined,undefined,'lceda-sch-bonsai isolated test',undefined,'eprj3');
    if (!project) throw Error('新建失败');return {project,roots};
}
if (a.op==='probe') return {project:(await eda.dmt_Project.getCurrentProjectInfo())?.uuid, pages:await eda.dmt_Schematic.getAllSchematicPagesInfo()};
if (!await eda.dmt_Project.waitForReady(a.project)) throw Error('工程未就绪');
const p=await eda.dmt_Project.getCurrentProjectInfo();
if (p?.uuid!==a.project) throw Error('工程身份不符');
const pages=(await eda.dmt_Schematic.getAllSchematicPagesInfo()).filter(page=>!a.page || page.uuid===a.page);
if (a.op==='setup') {
    if (pages.length!==1) throw Error('需要唯一默认图页，初始化未稳定');
    const tab=await eda.dmt_EditorControl.openDocument(pages[0].uuid);
    if (!tab || !await eda.dmt_EditorControl.waitForDocumentReady(tab)) throw Error('图页未就绪');
    return {project:p.uuid,title:p.friendlyName||p.name,schematic:pages[0].parentSchematicUuid,page:pages[0].uuid,name:pages[0].name};
}
throw Error('未知操作');
