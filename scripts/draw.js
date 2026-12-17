// Appended to layout.js; only a fresh, single-page isolated project is accepted.
if (pages.length!==1 || pages[0]!==target.page ||
    Object.values(objects).some(r=>!(r.ComponentType==='sheet' ||
      (r.kind==='Attribute' && objects[(r.ParentPrimitiveId||'').split('-')[0]]?.ComponentType==='sheet'))))
    throw Error('新绘需要空白单页');
if (JSON.stringify(objects)!==JSON.stringify(baseline)) throw Error('基线过期');
const p=action.plan, created=[];
// Validate every source library mapping before any mutation.
for (const item of p.parts) {
    const d=await eda.lib_Device.get(item.device.uuid,item.device.libraryUuid);
    const sym=d?.association?.symbol;
    const g=sym && await eda.lib_Symbol.getGeometry(sym.uuid,sym.libraryUuid);
    if (!g || d.name!==item.device.name || sym.uuid!==item.device.symbol.uuid ||
        JSON.stringify(g.pins)!==JSON.stringify(item.geometry.pins) ||
        JSON.stringify(g.bodyBBox)!==JSON.stringify(item.geometry.bodyBBox)) throw Error('库映射过期 '+item.ref);
}
for (const item of p.parts) {
    await guard();
    const part=(await eda.sch_PrimitiveComponent.create(item.device,...item.at,undefined,item.rotation,item.mirror,true,true)).toAsync();
    part.setState_Designator(item.ref);
    if (['resistor','capacitor'].includes(item.role))
        part.setState_OtherProperty({...part.getState_OtherProperty(),Value:item.value});
    else part.setState_Name(item.value);
    if (!await part.done()) throw Error('器件写入失败 '+item.ref);
    const id=part.getState_PrimitiveId();created.push(id);
    const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(id);
    for (const pin of pins) if (JSON.stringify([pin.x,pin.y])!==JSON.stringify(item.pins[pin.pinNumber]))
        throw Error('锚点差异 '+item.ref+'.'+pin.pinNumber);
}
for (const w of p.wires) {
    await guard();
    const wire=await eda.sch_PrimitiveWire.create(w.line,w.net,undefined,w.width??undefined,0);
    if (!wire) throw Error('导线创建失败');created.push(wire.getState_PrimitiveId());
}
for (const [kind,name,x,y] of p.flags) {
    await guard();const flag=await eda.sch_PrimitiveComponent.createNetFlag(kind,name,x,y,0,false);
    if (!flag) throw Error('电源地标识失败');created.push(flag.getState_PrimitiveId());
}
await guard();
if (!await eda.sch_Document.save()) throw Error('保存失败');
const ready=await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:30000});
const disk=await eda.sch_SourceDocument.waitForPersistReady({projectId:target.project});
if (!ready?.ok || !disk?.ok || disk.value?.notApplicable || disk.value?.pendingDocs?.length!==0 || disk.value?.pendingManifest) throw Error('一致或落盘失败');
await guard();return {created,ready,disk};
