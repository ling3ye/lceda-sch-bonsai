// The adapter binds the complete sheet list to a reviewed, newly created project.
const expectedPages=action.pages || [target.page];
if (!expectedPages.includes(target.page) || pages.length!==expectedPages.length ||
    !expectedPages.every(id=>pages.includes(id)) ||
    Object.values(objects).some(r=>!(r.ComponentType==='sheet' ||
      (r.kind==='Attribute' && objects[(r.ParentPrimitiveId||'').split('-')[0]]?.ComponentType==='sheet'))))
    throw Error('新绘需要空白单页');
if (JSON.stringify(objects)!==JSON.stringify(baseline)) throw Error('基线过期');
const p=typeof action.plan==="string" ? JSON.parse(action.plan) : action.plan, created=[], upperLabels=new Map();
if (!p.migrationFixture && (p.legend?.bars?.length!==10 || p.legend?.texts?.length!==24 ||
    p.wires.some(w=>!Number.isInteger(w.width)||w.width<1||w.width>10)))
    throw Error('缺完整线宽等级或图例');
if (p.schema===3 && (!p.appearance?.frame || !p.appearance?.labels?.length || !p.legend?.box))
    throw Error('缺功能框或标题');
// Validate every source library mapping before any mutation.
const sources = new Map();
for (const item of p.parts) {
    const key=JSON.stringify([item.device.libraryUuid,item.device.uuid]);
    if (!sources.has(key)) {
        const d=await eda.lib_Device.get(item.device.uuid,item.device.libraryUuid);
        const sym=d?.association?.symbol;
        const g=sym && await eda.lib_Symbol.getGeometry(sym.uuid,sym.libraryUuid);
        sources.set(key,{d,sym,g});
    }
    const {d,sym,g}=sources.get(key);
    const expected=item.device.otherProperty || {};
    if (expected['Supplier Part'] && expected['Supplier Part']!==d?.property?.otherProperty?.['Supplier Part'] ||
        item.role==='inductor' && expected.Value && expected.Value!==d?.property?.otherProperty?.Value)
        throw Error('器件料号或参数与复核依据不符 '+item.ref);
    if (p.schema===4 && (d?.association?.footprint?.uuid!==item.device.footprint.uuid ||
        d?.subPartNames?.length!==1 || d.subPartNames[0]!==item.device.symbol.name+'.1' ||
        (['resistor','capacitor'].includes(item.role) && d.property?.otherProperty?.Value!==item.value)))
        throw Error('库封装、单元或标称值过期 '+item.ref);
    if (!g || d.name!==item.device.name || sym.uuid!==item.device.symbol.uuid ||
        JSON.stringify(g.pins)!==JSON.stringify(item.geometry.pins) ||
        JSON.stringify(g.bodyBBox)!==JSON.stringify(item.geometry.bodyBBox)) throw Error('库映射过期 '+item.ref);
}
for (const item of p.parts) {
    await guard();
    const part=(await eda.sch_PrimitiveComponent.create(item.device,...item.at,undefined,item.rotation,item.mirror,true,true)).toAsync();
    part.setState_Designator(item.ref);
    if (item.dnp) part.setState_AddIntoBom(false);
    if (['resistor','capacitor'].includes(item.role))
        part.setState_OtherProperty({...part.getState_OtherProperty(),Value:item.value});
    else part.setState_Name(item.value);
    if (!await part.done()) throw Error('器件写入失败 '+item.ref);
    const id=part.getState_PrimitiveId();created.push(id);
    upperLabels.set(id,"Designator");
    const pins=await eda.sch_PrimitiveComponent.getAllPinsByPrimitiveId(id);
    for (const number of item.noConnect || []) {
        await guard();
        const pin=pins.find(q=>q.pinNumber===number);
        if (!pin) throw Error('NC 脚不存在 '+item.ref+'.'+number);
        pin.noConnected=true;
        if (!await pin.done()) throw Error('NC 写入失败 '+item.ref+'.'+number);
    }
    for (const pin of pins) if (JSON.stringify([pin.x,pin.y])!==JSON.stringify(item.pins[pin.pinNumber]))
        throw Error('锚点差异 '+item.ref+'.'+pin.pinNumber);
}
// One physical branch gets one name attribute. Separate calls for each arm
// of a T can resurrect duplicate visible names after closing and reopening.
function connectedWires(wires) {
    const batches=[];
    for (const w of wires) {
        const nodes=new Set();
        for(let i=0;i<w.line.length;i+=2) nodes.add(w.line[i]+','+w.line[i+1]);
        const group={net:w.net,width:w.width,line:[w.line],nodes};
        for(let i=batches.length-1;i>=0;i--) {
            const old=batches[i];
            if(old.net!==w.net || old.width!==w.width ||
                    ![...old.nodes].some(point=>nodes.has(point))) continue;
            batches.splice(i,1);
            group.line.push(...old.line);
            old.nodes.forEach(point=>nodes.add(point));
        }
        batches.push(group);
    }
    return batches;
}
const attached = new Set();
for (const w of p.schema===4 ? connectedWires(p.wires) : p.wires) {
    await guard();
    // A separately weighted continuation inherits the existing electrical net.
    // Repeating its name would create another persisted Name on the same host.
    const nodes = w.nodes ? [...w.nodes].map(x=>w.net+'@'+x) : [];
    const inherit = nodes.some(x=>attached.has(x));
    const wire=await eda.sch_PrimitiveWire.create(w.line,inherit?undefined:w.net,undefined,w.width??undefined,0);
    // The return value is a provisional fragment (its own net can be blank).
    // Validate the actual merged group from getAll below.
    nodes.forEach(x=>attached.add(x));
    if (!wire) throw Error('导线创建失败');created.push(wire.getState_PrimitiveId());
}
for (const [kind,name,x,y] of p.flags) {
    await guard();const flag=await eda.sch_PrimitiveComponent.createNetFlag(kind,name,x,y,0,false);
    if (!flag) throw Error('电源地标识失败');created.push(flag.getState_PrimitiveId());
    if (kind==='Power') upperLabels.set(flag.getState_PrimitiveId(),'Name');
}
const portIds=new Set();
for (const {direction,net,at} of p.ports || []) {
    await guard();
    const port=await eda.sch_PrimitiveComponent.createNetPort(direction,net,...at,0,false);
    if (!port) throw Error('跨页端口写入失败 '+net);
    portIds.add(port.getState_PrimitiveId());
    created.push(port.getState_PrimitiveId());
}
if (p.schema===4) {
    const parts = new Map(p.parts.map((part,i)=>[created[i],part]));
    const nets = new Map();
    const labels = p.appearance.names.map((pos,i)=>[...(p.appearance.anchors?.[i] || pos),pos]);
    const expectedNodes=new Set(attached), observed=new Map();
    if (!(await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:15000}))?.ok)
        throw Error("导线未就绪");
    await guard();
    for (const w of await eda.sch_PrimitiveWire.getAll()) {
        const n=w.getState_Net(), line=w.getState_Line();
        for (let i=0;i<line.length;i+=2) {
            const key=line[i]+','+line[i+1];
            observed.set(key,n);
            expectedNodes.delete(n+'@'+key);
        }
        const hit=labels.findIndex(([net,x,y])=>{
            if (net!==n) return false;
            for (let i=0;i<line.length;i+=4) {
                if ((x-line[i])*(x-line[i+2])<=0 && (y-line[i+1])*(y-line[i+3])<=0) return true;
            }
            return false;
        });
        const pos=hit>=0 ? labels.splice(hit,1)[0][3] : null;
        nets.set(w.getState_PrimitiveId(),{value:n,valueVisible:!!pos,
            ...(pos?{x:pos[1],y:pos[2],fontSize:7,rotation:0}: {})});
    }
    if (expectedNodes.size) throw Error('合并后线端或网名不符 '+expectedNodes.size+' '+
        [...expectedNodes].slice(0,6).map(k=>k+'='+observed.get(k.split('@')[1])));
    if(labels.length) throw Error('标签未落线 '+labels[0]);
    for (const attr of await eda.sch_PrimitiveAttribute.getAll()) {
        const host=attr.getState_ParentPrimitiveId(), key=attr.getState_Key();
        const part=parts.get(host);
        let opts;
        if (portIds.has(host) && key==='Name') {
            opts={valueVisible:false};
        } else if (nets.has(host) && key==='Name') {
            opts=nets.get(host);
            // Merged T branches may carry several Name attributes.
            nets.set(host,{value:opts.value,valueVisible:false});
            if(attr.getState_Value()!==opts.value) throw Error('网名不符');
        } else if (part && ['Designator','Name','Value'].includes(key) && attr.getState_ValueVisible()) {
            const ref=key==='Designator';
            const xy=part.attrs[ref?0:1];
            opts={x:xy[0],y:xy[1],fontSize:8,rotation:0,bold:ref};
        } else if (key==='Name' && upperLabels.get(host)==='Name' && attr.getState_ValueVisible()) {
            const body=await eda.sch_Primitive.getPrimitivesBBox([host]);
            opts={y:Math.ceil(body.maxY)+2,fontSize:7};
        }
        if (!opts) continue;
        await guard();
        if (!await eda.sch_PrimitiveAttribute.modify(attr.getState_PrimitiveId(),opts))
            throw Error('属性定位失败 '+host);
    }
    for (const [l,b,r,t] of [...Object.values(p.appearance.frames),p.legend.box]) {
        await guard();
        if (!await eda.sch_PrimitiveRectangle.create(l,t,r-l,t-b,0,0,'#397584',undefined,1,1))
            throw Error('模块外框创建失败');
    }
    for (const [x,y,text,size,color] of p.appearance.labels) {
        await guard();
        if (!await eda.sch_PrimitiveText.create(x,y,text,0,color,'Arial',size,true,false,false,1))
            throw Error('说明文字失败');
    }
} else if (p.appearance && !p.migrationFixture) {
    // Only the two continuous rails have flags. Keep explicit names and hide repeated ink.
    const rails = new Set(p.flags.map(([,name])=>name));
    const railIds = new Map();
    for (const wire of await eda.sch_PrimitiveWire.getAll()) {
        if (rails.has(wire.getState_Net()))
            railIds.set(wire.getState_PrimitiveId(),wire.getState_Net());
    }
    for (const attr of await eda.sch_PrimitiveAttribute.getAll()) {
        const host=attr.getState_ParentPrimitiveId();
        if (upperLabels.get(host)===attr.getState_Key() && attr.getState_ValueVisible()) {
            const id=attr.getState_PrimitiveId();
            const body=await eda.sch_Primitive.getPrimitivesBBox([host]);
            const text=await eda.sch_Primitive.getPrimitivesBBox([id]);
            const dy=Math.ceil(body.maxY+2-text.minY);
            if (dy>0 && text.minY>=body.minY) {
                await guard();
                if (!await eda.sch_PrimitiveAttribute.modify(id,{y:attr.getState_Y()+dy}))
                    throw Error('位号或轨名避让失败');
            }
        }
        const net=railIds.get(host);
        if (!net || attr.getState_Key()!=='Name' || !attr.getState_ValueVisible()) continue;
        if (net!==attr.getState_Value()) throw Error('电源轨网名不一致');
        await guard();
        if (!await eda.sch_PrimitiveAttribute.modify(attr.getState_PrimitiveId(),
                {value:net,valueVisible:false})) throw Error('隐藏重复轨名失败');
    }
    for (const [l,b,r,t] of [p.appearance.frame,p.legend.box]) {
        await guard();
        if (!await eda.sch_PrimitiveRectangle.create(l,t,r-l,t-b,0,0,'#397584',undefined,1,1))
            throw Error('功能框创建失败');
    }
    for (const [x,y,text,size,color] of p.appearance.labels) {
        await guard();
        if (!await eda.sch_PrimitiveText.create(x,y,text,0,color,'Arial',size,true,false,false,1))
            throw Error('功能文字创建失败');
    }
}
if (!p.migrationFixture) {
    const color='#17665D';
    for (const [x,y,w,h] of p.legend.bars) {
        await guard();
        if (!await eda.sch_PrimitiveRectangle.create(x,y,w,h,0,0,color,color,1,0,'Solid'))
            throw Error('线宽示意绘制失败');
    }
    for (const [x,y,text,size] of p.legend.texts) {
        await guard();
        if (!await eda.sch_PrimitiveText.create(x,y,text,0,color,'Arial',size,size>=12,false,false,1))
            throw Error('线宽图例文字失败');
    }
}
await guard();
if (!await eda.sch_Document.save()) throw Error('保存失败');
const ready=await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:30000});
const disk=await eda.sch_SourceDocument.waitForPersistReady({projectId:target.project});
if (!ready?.ok || !disk?.ok || disk.value?.notApplicable || disk.value?.pendingDocs?.length!==0 || disk.value?.pendingManifest) throw Error('一致或落盘失败');
await guard();return {created,ready,disk};
