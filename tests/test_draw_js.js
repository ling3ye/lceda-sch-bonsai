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
        [x,y,text,0,color,'Arial',size,false,false,false,1]));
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
