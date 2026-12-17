"""Fixed two-connector port probe only. Not an arbitrary project verifier."""
import json
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from groups import require,read
from evidence import pads
from paging import trace
from draw import on_segment, line_union


def bundle(raw):
    require(raw['netlist']['projectId']==raw['target']['project'] and raw['netlist']['version']=='2.0.0', '工程或网表版本不符')
    pages={p['uuid'] for p in raw['pages']}
    require(len(pages)==len(raw['pages'])==2 and {p['parentSchematicUuid'] for p in raw['pages']}=={raw['target']['schematic']}, '仅固定同原理图两页')
    require({v['page'] for v in raw['views']}==pages and len(raw['views'])==2, '缺页采集')
    partnames,netpins=pads(raw['pads'])
    require(set(partnames)=={'J1','J2'} and netpins=={'CTRL':{'J1.1','J2.1'},'RETURN':{'J1.2','J2.2'}}, '固定探针 PADS 分区不符')
    exported={}
    for c in raw['netlist']['components'].values():
        ref=c['props']['Designator'];require(ref not in exported,'网表重复位号')
        exported[ref]={n:p['net'] for n,p in c['pinInfoMap'].items()}
    require(exported=={'J1':{'1':'CTRL','2':'RETURN'},'J2':{'1':'CTRL','2':'RETURN'}}, '固定探针 JLCEDA 分区不符')
    scope=raw['target']['schematic'];views={}
    for v in raw['views']:
        parts={};objects={};ports=[]
        actual_lines=[dict(net=w['net'],line=w['line'][i:i+4]) for w in v['wires'] for i in range(0,len(w['line']),4)]
        expected_lines=[dict(net='CTRL',line=[220,405,300,405]),dict(net='RETURN',line=[220,395,250,395,250,350])]
        require(all(len(w['line'])%4==0 for w in v['wires']) and line_union(actual_lines)==line_union(expected_lines), '固定探针真实导线几何不符')
        for c in v['components']:
            if c['type']=='sheet':continue
            require(c['type'] in ('part','netflag','netport'), '未知符号')
            owner=c.get('ref') if c['type']=='part' else c['name']
            objects[c['id']]=dict(kind='Component',owner=owner)
            if c['type']=='part':
                require(c['ref'] in exported and c['ref'] not in parts and len(c['pins'])==2, '器件或引脚异常')
                ps={}
                for p in c['pins']:
                    n=p['pinNumber'];net=exported[c['ref']][n];xy=[p['x'],p['y']]
                    require(any(w['net']==net and any(on_segment(xy,l[i:i+2],l[i+2:i+4]) for i in range(0,len(l),4)) for w in v['wires'] for l in [w['line']]),'器件锚点脱线')
                    ps[n]=dict(net=net,scope=scope,xy=xy)
                parts[c['ref']]=dict(id=c['id'],value=c['name'],pins=ps)
            elif c['type']=='netport':
                require(c['name']==c['net']=='CTRL' and len(c['pins'])==1, '端口名称或脚异常')
                p=c['pins'][0];xy=[p['x'],p['y']]
                require(xy==[c['x'],c['y']] and p['pinType'] in ('IN','OUT') and c['symbol']['name']=='Netport-'+p['pinType'], '端口方向或锚点未核实')
                wire=any(w['net']=='CTRL' and any(xy==l[i:i+2] for i in range(0,len(l),2)) for w in v['wires'] for l in [w['line']])
                endpoint='J1.1' if any(k['ref']=='J1' for k in v['components'] if k['type']=='part') else 'J2.1'
                ports.append(dict(id=c['id'],name='CTRL',scope=scope,direction=p['pinType'],endpoint=endpoint,wire_verified=wire))
        for w in v['wires']:objects[w['id']]=dict(kind='Wire',owner=w['net'],net=w['net'],scope=scope)
        require(len(parts)==1,'固定每页一个接口')
        views[v['page']]=dict(parts=parts,objects=objects,ports=ports)
    return dict(project=raw['target']['project'],expected_pages=sorted(pages),collected_pages=sorted(pages),pages=views,evidence_level='client-readback',semantics=dict(scope=scope,source='4.1.128 同原理图两页专用探针；仅此实际 PADS/JLCEDA 分区，不推断隔离层次语义'),nets=[dict(scope=scope,name=n,pins=sorted(ps),role='signal' if n=='CTRL' else 'ground') for n,ps in netpins.items()])


def signal(b):return dict(name='CTRL',scope=b['semantics']['scope'],source='J1.1',sink='J2.1')
if __name__=='__main__':
    p=Path(sys.argv[1]);b=bundle(read(p));s=signal(b)
    if len(sys.argv)>2:
        out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True)
        (out/'bundle.json').write_text(json.dumps(b,ensure_ascii=False,indent=2));(out/'signal.json').write_text(json.dumps(s,ensure_ascii=False,indent=2))
    print(json.dumps(trace(b,s),ensure_ascii=False,indent=2))
