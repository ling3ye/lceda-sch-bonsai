// 运行和客户端相同的拼接函数体。替身只检验调用顺序、守卫和失败路径。
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const AsyncFunction = (async () => {}).constructor;
const body = ["layout", "emit"].map(name =>
    fs.readFileSync(require.resolve("../scripts/" + name + ".js"), "utf8")).join("\n");
const invoke = new AsyncFunction("eda", "__CLI__", body);

function fixture() {
    const original = Object.freeze(["hand"]);
    const copy = [...original];
    const log = [];
    const target = {project:"test", page:"p", schematic:"sch"};
    const eda = {
        dmt_Project:{getCurrentProjectInfo:()=>({uuid:"test"})},
        dmt_Schematic:{
            getCurrentSchematicPageInfo:()=>({uuid:"p",parentSchematicUuid:"sch"}),
            getAllSchematicPagesInfo:()=>[{uuid:"p"}]
        },
        dmt_SelectControl:{getCurrentDocumentInfo:()=>({uuid:"p",parentProjectUuid:"test"})},
        sch_Document:{
            waitForAllDocsConsistent(){ log.push("ready"); return {ok:true}; },
            save(){ log.push("save"); return true; }
        },
        sch_SourceDocument:{waitForPersistReady({projectId}){
            assert.equal(projectId,"test");
            log.push("disk");
            return {ok:true,value:{pendingDocs:[]}};
        }},
        sch_Primitive:{getPrimitivesBBox:()=>({minX:0,minY:0,maxX:5,maxY:5})},
        sch_PrimitiveRectangle:{
            getAll:()=>copy.map(id=>({getState_PrimitiveId:()=>id})),
            create(){copy.push("rect"); return {getState_PrimitiveId:()=>"rect"};}
        },
        sch_PrimitiveText:{create(){
            copy.push("title");
            return {getState_PrimitiveId:()=>"title"};
        }}
    };
    for(const k of ["Arc","Bus","Circle","Object","Polygon"])
        eda["sch_Primitive"+k]={getAll:()=>[]};
    const args = {target,fields:{Rectangle:["PrimitiveId"]},
        baseline:{hand:{kind:"Rectangle",PrimitiveId:"hand",box:[0,0,5,5]}},
        action:{op:"frame",frame:[10,10,150,110],at:[20,80],title:"Lamp"}};
    return {original,copy,log,eda,args,run:()=>invoke(eda,{args})};
}

test("保存后等待画布与落盘",async()=>{
    const f=fixture();
    assert.deepEqual((await f.run()).created,["rect","title"]);
    assert.deepEqual(f.log,["ready","save","ready","disk"]);
});
test("标题失败仅污染副本，原件及手画框不变",async()=>{
    const f=fixture();
    f.eda.sch_PrimitiveText.create=()=>{throw Error("标题失败");};
    await assert.rejects(f.run(),/标题失败/);
    assert.deepEqual(f.original,["hand"]);
    assert.deepEqual(f.copy,["hand","rect"]);
    assert.deepEqual(f.log,["ready"]);
});
test("基线变化拒绝写入",async()=>{
    const f=fixture();
    f.args.baseline.hand.box[0]=1;
    await assert.rejects(f.run(),/过期/);
    assert.deepEqual(f.copy,["hand"]);
});
test("错误工程不调用画布",async()=>{
    const f=fixture();
    f.args.target.project="other";
    await assert.rejects(f.run(),/切换/);
    assert.deepEqual(f.log,[]);
});
test("未落盘时不返回成功",async()=>{
    const f=fixture();
    f.eda.sch_SourceDocument.waitForPersistReady=()=>({ok:true,value:{pendingDocs:["p"]}});
    await assert.rejects(f.run(),/落盘/);
});
