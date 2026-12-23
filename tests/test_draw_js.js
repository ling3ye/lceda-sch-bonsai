const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const invoke=new (async()=>{}).constructor('eda','__CLI__',['layout','draw'].map(n=>fs.readFileSync(require.resolve('../scripts/'+n+'.js'),'utf8')).join('\n'));
function fixture(){
 const log=[], pins=[{pinNumber:'1',x:10,y:20},{pinNumber:'2',x:50,y:20}],geometry={pins:[{pinNumber:'1',x:-20,y:0},{pinNumber:'2',x:20,y:0}]};
 const args={target:{project:'new',schematic:'sch',page:'p'},fields:{},baseline:{},action:{plan:{parts:[{ref:'R7',role:'resistor',at:[30,20],rotation:0,mirror:false,value:'1k',device:{uuid:'d',libraryUuid:'lib',name:'1k device',symbol:{uuid:'sym'}},geometry,pins:{'1':[10,20],'2':[50,20]}}],wires:[{net:'N17',line:[50,20,90,20],width:null}],flags:[]}}};
 args.action.plan.wires[0].width=2;
 args.action.plan.legend={bars:Array(10).fill([0,0,10,2]),texts:Array(24).fill([0,0,'test',7])};
 const part={toAsync(){return this},setState_Designator(){},setState_OtherProperty(){},getState_OtherProperty(){return {}},done(){return this},getState_PrimitiveId(){return 'r'}};
 const eda={dmt_Project:{getCurrentProjectInfo:()=>({uuid:'new'})},dmt_Schematic:{getCurrentSchematicPageInfo:()=>({uuid:'p',parentSchematicUuid:'sch'}),getAllSchematicPagesInfo:()=>[{uuid:'p'}]},dmt_SelectControl:{getCurrentDocumentInfo:()=>({uuid:'p',parentProjectUuid:'new'})},sch_Document:{waitForAllDocsConsistent(){log.push('ready');return {ok:true}},save(){log.push('save');return true}},sch_SourceDocument:{waitForPersistReady(){log.push('disk');return {ok:true,value:{pendingDocs:[],pendingManifest:false}}}},lib_Device:{get:()=>({name:'1k device',association:{symbol:{uuid:'sym',libraryUuid:'lib'}}})},lib_Symbol:{getGeometry:()=>geometry},sch_PrimitiveComponent:{create(){log.push('part');return part},getAllPinsByPrimitiveId:()=>pins},sch_PrimitiveWire:{create(){log.push('wire');return {getState_PrimitiveId:()=> 'w'}}}};
 eda.sch_PrimitiveText={create:()=>true};
 eda.sch_PrimitiveRectangle={create:()=>true};
 for(const kind of ['Arc','Bus','Circle','Object','Polygon'])eda['sch_Primitive'+kind]={getAll:()=>[]};
 return {log,pins,geometry,args,eda,run:()=>invoke(eda,{args})};
}
test('new build saves and drains both barriers',async()=>{const f=fixture();assert.deepEqual((await f.run()).created,['r','w']);assert.deepEqual(f.log,['ready','part','wire','save','ready','disk']);});
test('stale source mapping writes nothing',async()=>{const f=fixture();f.eda.lib_Symbol.getGeometry=()=>({pins:[]});await assert.rejects(f.run(),/库映射过期/);assert.deepEqual(f.log,['ready']);});
test('wrong placed pin stops before wire creation',async()=>{const f=fixture();f.pins[0].x=11;await assert.rejects(f.run(),/锚点差异/);assert.deepEqual(f.log,['ready','part']);});
test('page baseline mismatch writes nothing',async()=>{const f=fixture();f.args.baseline.changed=true;await assert.rejects(f.run(),/基线过期/);assert.deepEqual(f.log,['ready']);});
test('multi-page target refuses builder',async()=>{const f=fixture();f.eda.dmt_Schematic.getAllSchematicPagesInfo=()=>[{uuid:'p'},{uuid:'p2'}];await assert.rejects(f.run(),/空白单页/);assert.deepEqual(f.log,['ready']);});
test('pending manifest blocks successful receipt',async()=>{const f=fixture();f.eda.sch_SourceDocument.waitForPersistReady=()=>({ok:true,value:{pendingDocs:[],pendingManifest:true}});await assert.rejects(f.run(),/落盘失败/);});
test('wire failure stops; does not retry or delete partial scene',async()=>{const f=fixture();f.eda.sch_PrimitiveWire.create=()=>{f.log.push('wire-failed');throw Error('failure')};await assert.rejects(f.run(),/failure/);assert.deepEqual(f.log,['ready','part','wire-failed']);});

test('no default widths on new drawings',async()=>{const f=fixture();f.args.action.plan.wires[0].width=null;await assert.rejects(f.run(),/线宽/);assert.deepEqual(f.log,['ready']);});
test('legend is mandatory',async()=>{const f=fixture();delete f.args.action.plan.legend;await assert.rejects(f.run(),/图例/);});
test('legend uses only graphics',async()=>{const f=fixture();let bars=0,texts=0;f.eda.sch_PrimitiveRectangle.create=()=>++bars;f.eda.sch_PrimitiveText.create=()=>++texts;await f.run();assert.equal(bars,10);assert.equal(texts,24);});

test('generated wire levels and legend reach the graphics APIs unchanged', async () => {
    const {execFileSync} = require('node:child_process');
    const {resolve} = require('node:path');
    const generated = JSON.parse(execFileSync('python3', ['-c', `
import json
from unittest.mock import patch
patch("guard.require_inputs").start()
from draw import plan
from groups import read
from pathlib import Path
data = Path('../evals/drawing')
print(json.dumps(plan(read(data/'single-widths.json'), read(data/'library.json'))))
`], {cwd: resolve(__dirname, '../scripts'), encoding: 'utf8'}));
    const f = fixture();
    const {legend, wires} = generated;
    const expected = structuredClone({legend, wires});
    Object.assign(f.args.action.plan, {legend, wires});
    const bars = [], texts = [], lines = [];
    f.eda.sch_PrimitiveRectangle.create = (...args) => bars.push(args);
    f.eda.sch_PrimitiveText.create = (...args) => texts.push(args);
    f.eda.sch_PrimitiveWire.create = (...args) => {
        const id = lines.push(args);
        return {getState_PrimitiveId: () => 'w' + id};
    };
    await f.run();
    const color = '#17665D';
    assert.deepEqual(lines, expected.wires.map(w => [w.line, w.net, undefined, w.width, 0]));
    assert.deepEqual(bars, expected.legend.bars.map(([x,y,w,h]) =>
        [x,y,w,h,0,0,color,color,1,0,'Solid']));
    assert.deepEqual(texts, expected.legend.texts.map(([x,y,text,size]) =>
        [x,y,text,0,color,'Arial',size,size>=12,false,false,1]));
});

for (const [kind, error] of [['Rectangle', /示意绘制失败/], ['Text', /图例文字失败/]]) {
    test('failed legend ' + kind + ' stops before save without retry', async () => {
        const f = fixture();
        let bars = 0, texts = 0;
        f.eda.sch_PrimitiveRectangle.create = async () => ++bars !== 3 || kind !== 'Rectangle';
        f.eda.sch_PrimitiveText.create = async () => ++texts !== 3 || kind !== 'Text';
        await assert.rejects(f.run(), error);
        assert.deepEqual([bars, texts], kind === 'Rectangle' ? [3, 0] : [10, 3]);
        assert.deepEqual(f.log, ['ready', 'part', 'wire']);
    });
}

test('给位号留间距，只隐藏带标识公共轨的导线名称', async () => {
    const f=fixture(), p=f.args.action.plan, changes=[];
    p.schema=3;
    p.appearance={frame:[10,10,80,80],labels:[[12,70,'指示',10,'#173F52']]};
    p.legend.box=[90,10,160,80];
    p.flags=[['Power','VCC',10,20]];
    f.eda.sch_PrimitiveComponent.createNetFlag=()=>({getState_PrimitiveId:()=>'power'});
    const wire=(id,name)=>({getState_Net:()=>name,getState_PrimitiveId:()=>id});
    f.eda.sch_PrimitiveWire.getAll=()=>[wire('rail','VCC'),wire('w','N17')];
    const attr=(id,host,key,value)=>({
        getState_ParentPrimitiveId:()=>host,getState_PrimitiveId:()=>id,
        getState_Key:()=>key,getState_Value:()=>value,getState_ValueVisible:()=>true,getState_Y:()=>30
    });
    f.eda.sch_Primitive={getPrimitivesBBox:([id])=>id==='r'?{minY:15,maxY:30.5}:{minY:30,maxY:38}};
    f.eda.sch_PrimitiveAttribute={
        getAll:()=>[attr('ref','r','Designator','R7'),attr('a','rail','Name','VCC'),attr('b','w','Name','N17')],
        modify:(id,props)=>changes.push([id,props])
    };
    await f.run();
    assert.deepEqual(changes,[['ref',{y:33}],['a',{value:'VCC',valueVisible:false}]]);
});

test('当前计划缺功能框时零写入',async()=>{
    const f=fixture();
    f.args.action.plan.schema=3;
    await assert.rejects(f.run(),/功能框/);
    assert.deepEqual(f.log,['ready']);
});

function junctionFixture(badNet=false) {
    const f=fixture(), calls=[], p=f.args.action.plan;
    p.schema=4;
    p.parts[0].device.footprint={uuid:'foot'};
    p.parts[0].device.symbol.name='res';
    f.eda.lib_Device.get=()=>({name:'1k device',subPartNames:['res.1'],
        association:{symbol:{uuid:'sym',libraryUuid:'lib'},footprint:{uuid:'foot'}},
        property:{otherProperty:{Value:'1k'}}});
    p.legend.box=[10,10,440,150];
    p.appearance={names:[['N17',50,20]],frames:{a:[10,10,100,100]},labels:[]};
    p.wires=[
        {net:'N17',line:[50,20,70,20],width:3},
        {net:'N17',line:[70,20,90,20],width:3},
        {net:'N17',line:[70,20,70,40],width:1},
    ];
    f.eda.sch_PrimitiveWire={
        create:(line,net,color,width)=>{
            calls.push({line,net,width});
            return {getState_PrimitiveId:()=> 'w'};
        },
        getAll:()=>[{
            getState_Line:()=>p.wires.flatMap(w=>w.line),
            getState_Net:()=>badNet?'BAD':'N17',
            getState_PrimitiveId:()=> 'w'
        }]
    };
    f.eda.sch_PrimitiveAttribute={getAll:()=>[]};
    return {...f,calls};
}

test('同网等宽合并，细支路继承网络，所有端点回读通过才保存',async()=>{
    const f=junctionFixture();
    await f.run();
    assert.deepEqual(f.calls.map(c=>[c.line.length,c.net,c.width]),[[2,'N17',3],[1,undefined,1]]);
    assert.ok(f.log.includes('save'));
});
test('合并后网名不符时在保存前停止',async()=>{
    const f=junctionFixture(true);
    await assert.rejects(f.run(),/合并后/);
    assert.ok(!f.log.includes('save'));
});

test('DNP keeps the component and excludes it from BOM',async()=>{
    const f=fixture();
    f.args.action.plan.parts[0].dnp=true;
    const original=f.eda.sch_PrimitiveComponent.create;
    const settings=[];
    f.eda.sch_PrimitiveComponent.create=()=>Object.assign(original(),{
        setState_AddIntoBom(value){settings.push(value);}
    });
    assert.deepEqual((await f.run()).created,['r','w']);
    assert.deepEqual(settings,[false]);
});

test('料号与复核时不同，写入前中止', async () => {
    const f=fixture();
    f.args.action.plan.parts[0].device.otherProperty={'Supplier Part':'C123'};
    await assert.rejects(f.run(), /料号/);
    assert.deepEqual(f.log,['ready']);
});
