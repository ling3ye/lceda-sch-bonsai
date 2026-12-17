// Appended to layout.js in the same invoke. Compare again without another CLI roundtrip.
function same(a,b) {
    if (a===b) return true;
    if (!a || !b || typeof a!=="object" || typeof b!=="object") return false;
    const keys=Object.keys(a);
    return keys.length===Object.keys(b).length && keys.every(k=>same(a[k],b[k]));
}
if (!same(objects,baseline) || !same(pages,[target.page])) throw Error("基线过期");
await guard();
const created=[];
if (action.op==="frame") {
    const [x,y,right,top]=action.frame;
    const rect=await eda.sch_PrimitiveRectangle.create(x,top,right-x,top-y,0,0,"#397584",undefined,1,1);
    created.push(rect.getState_PrimitiveId());
    await guard();
    const text=await eda.sch_PrimitiveText.create(...action.at,action.title,0,"#205563","Arial",14,true);
    created.push(text.getState_PrimitiveId());
} else if (action.op==="move") {
    for (const [id,props] of Object.entries(action.changes)) {
        await guard();
        const kind=objects[id].kind;
        const api=eda["sch_Primitive"+kind];
        if (kind==="Component") {
            const part=(await api.get(id)).toAsync();
            part.setState_X(props.x);
            part.setState_Y(props.y);
            if (!await part.done()) throw Error("器件平移失败 "+id);
        } else if (kind==="Attribute") {
            const attr=await api.get(id);
            if (("value" in props && attr.getState_Value()!==props.value) || attr.getState_X()!==props.x || attr.getState_Y()!==props.y)
                if (!await api.modify(id,props)) throw Error("属性平移失败 "+id);
        } else if (!await api.modify(id,props)) throw Error("平移失败 "+id);
    }
} else if (action.op==="route") {
    if (!await eda.sch_PrimitiveWire.delete(action.delete)) throw Error("删除短线失败");
    await guard();
    const wire=await eda.sch_PrimitiveWire.create(action.line,action.net);
    created.push(wire.getState_PrimitiveId());
} else throw Error("未知操作");
await guard();
if (!await eda.sch_Document.save()) throw Error("保存失败");
const ready=await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:30000});
if (!ready?.ok) throw Error("画布未就绪");
const disk=await eda.sch_SourceDocument.waitForPersistReady({projectId:target.project});
if (!disk?.ok || disk.value?.notApplicable || disk.value?.pendingDocs?.length !== 0 || disk.value?.pendingManifest) throw Error("落盘未确认 "+JSON.stringify(disk));
await guard();
return {created,ready,disk};
