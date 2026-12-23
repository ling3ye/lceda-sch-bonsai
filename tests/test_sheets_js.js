const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const create = new (async()=>{}).constructor('eda', '__CLI__',
    fs.readFileSync(require.resolve('../scripts/new_sheets.js'), 'utf8'));

function fixture() {
    const target = {project:'new', schematic:'root', page:'a', name:'P1'};
    const names = ['P01 电源', 'P02 控制', 'P03 接口'];
    const pages = [{uuid:'a', name:'P1', parentSchematicUuid:'root'}];
    const writes = [];
    const eda = {
        dmt_Project:{waitForReady:()=>true,getCurrentProjectInfo:()=>({uuid:'new'})},
        dmt_SelectControl:{getCurrentDocumentInfo:()=>({uuid:'a'})},
        dmt_Schematic:{
            getAllSchematicPagesInfo:()=>pages,
            createSchematicPage(parentSchematicUuid) {
                const uuid = String(pages.length+1);
                pages.push({uuid, parentSchematicUuid});
                writes.push(uuid);
                return uuid;
            },
            modifySchematicPageName(id, name) {
                pages.find(p=>p.uuid===id).name = name;
                writes.push(name);
                return true;
            }
        },
        sch_PrimitiveComponent:{getAll:()=>[]},
        sch_PrimitiveWire:{getAll:()=>[]},
        sch_SourceDocument:{waitForPersistReady:()=>({ok:true,value:{pendingDocs:[]}})}
    };
    return {eda, names, pages, writes, run:()=>create(eda,{args:{target,names}})};
}

test('reuses the initial page and verifies every document title in the same schematic', async()=>{
    const f=fixture(), targets=await f.run();
    assert.deepEqual(targets.map(t=>t.name),f.names);
    assert.deepEqual(targets.map(t=>t.page),['a','2','3']);
    assert.ok(targets.every(t=>t.schematic==='root'));
});

test('a foreign document or occupied original sheet prevents all mutations', async()=>{
    const f=fixture();
    f.pages[0].parentSchematicUuid='elsewhere';
    await assert.rejects(f.run(),/图页清单/);
    f.pages[0].parentSchematicUuid='root';
    f.eda.sch_PrimitiveWire.getAll=()=>[{}];
    await assert.rejects(f.run(),/非空/);
    assert.deepEqual(f.writes,[]);
});

test('does not proceed past an unconfirmed rename or pending manifest', async()=>{
    const f=fixture();
    f.eda.dmt_Schematic.modifySchematicPageName=()=>true;
    await assert.rejects(f.run(),/名称变化/);
    assert.equal(f.pages.length,1);
    const g=fixture();
    g.eda.sch_SourceDocument.waitForPersistReady=()=>({ok:true,value:{pendingDocs:[], pendingManifest:true}});
    await assert.rejects(g.run(),/落盘/);
});
