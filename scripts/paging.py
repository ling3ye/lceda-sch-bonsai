"""Two-page scoped signal tracing and migration manifest preview. No EDA writes.
Input is an explicit whole-project evidence bundle, not a screenshot or partial-page capture.
"""
import argparse
import json
from copy import deepcopy
from pathlib import Path
from groups import read, require
from islands import point


def index(bundle):
    require(bundle['project'] and bundle['expected_pages'] and len(set(bundle['expected_pages']))==len(bundle['expected_pages']), '缺工程或页清单')
    require(set(bundle['pages'])==set(bundle['expected_pages'])==set(bundle['collected_pages']), '缺页，整工程未验证')
    require(bundle['evidence_level'] in ('simulation','client-readback'), '缺证据等级')
    pins={};objects={};refs=set()
    for page,view in bundle['pages'].items():
        for ref,part in view['parts'].items():
            require(ref not in refs and part['pins'], '位号重复或缺脚')
            refs.add(ref)
            for n,p in part['pins'].items():
                key=ref+'.'+n
                require(key not in pins and p['scope'] and p['net'], '端点或作用域缺失')
                pins[key]=dict(page=page,**p)
        for key,obj in view['objects'].items():
            require(key not in objects and obj.get('kind') and obj.get('owner'), '图元范围冲突或归属缺失')
            objects[key]=dict(page=page,**obj)
    expected={}
    for net in bundle['nets']:
        k=(net['scope'],net['name']);require(k not in expected and net['pins'], '网络身份冲突')
        require(len(net['pins'])==len(set(net['pins'])), '网络重复脚')
        expected[k]=set(net['pins'])
    actual={}
    for endpoint,p in pins.items():actual.setdefault((p['scope'],p['net']),set()).add(endpoint)
    require(actual==expected, '逐脚分区与整工程网表不一致')
    return pins,objects


def trace(bundle, signal):
    pins,_=index(bundle)
    source,sink=signal['source'],signal['sink']
    require(source in pins and sink in pins and source!=sink, '源脚或目标脚缺失')
    a,b=pins[source],pins[sink]
    identity=(signal['scope'],signal['name'])
    require(a['page']!=b['page'] and len(bundle['pages'])==2, '仅支持两页之间一条信号')
    require(all((p['scope'],p['net'])==identity for p in [a,b]), '同名异域或网络身份不符')
    endpoints={k for k,p in pins.items() if (p['scope'],p['net'])==identity}
    require(endpoints=={source,sink}, '跨页信号含额外端点')
    portmap=[]
    for endpoint,direction in [(source,'OUT'),(sink,'IN')]:
        p=pins[endpoint];view=bundle['pages'][p['page']]
        ports=[q for q in view['ports'] if q['name']==signal['name']]
        require(len(ports)==1, p['page']+' 缺端口或端口重复')
        q=ports[0]
        require(q['id'] in view['objects'] and view['objects'][q['id']]['kind']=='Component', '端口实际图元缺失')
        require(q['scope']==signal['scope'], '同名异域端口')
        require(q['direction']==direction and q['endpoint']==endpoint and q.get('wire_verified') is True, '端口方向或真实线端未确认')
        portmap.append(dict(page=p['page'],endpoint=endpoint,port=q['id'],direction=direction))
    require(bundle.get('semantics',{}).get('scope')==signal['scope'] and bundle['semantics'].get('source'), '跨页作用域语义未验证')
    return dict(status='一致',evidence_level=bundle['evidence_level'],scope=signal['scope'],net=signal['name'],forward=[source,sink],reverse=[sink,source],ports=portmap)


def preview(bundle, request):
    pins,objects=index(bundle)
    source,dest=request['from'],request['to']
    require(source in bundle['pages'] and dest not in bundle['pages'] and dest and len(bundle['pages'])==1, '仅从完整单页迁移到新页')
    members=request['members'];require(members and len(members)==len(set(members)), '空模块或成员重复')
    require(set(members)<=set(bundle['pages'][source]['parts']), '模块成员不存在')
    selected={k for k,v in objects.items() if v['owner'] in members or v['owner']==request['group']}
    require(selected==set(request['objects']) and len(selected)==len(request['objects']), '迁移对象遗漏或额外对象')
    require(not any(objects[k].get('locked') or objects[k]['page']!=source for k in selected), '锁定或跨页对象')
    require(all(any(objects[k]['owner']==m and objects[k]['kind']=='Component' for k in selected) for m in members), '成员图元缺失')
    inside={k for k in pins if k.split('.')[0] in members}
    crossings=[]
    for n in bundle['nets']:
        ps=set(n['pins'])
        if ps&inside and ps-inside:
            require(n['role'] in ('signal','power','ground'), '网络角色未知')
            if n['role']=='signal':crossings.append(n)
            else:require(n.get('global_verified') and n.get('symbol_evidence'), '共享轨作用域或符号未验证')
    sig=request['signal']
    require(len(crossings)==1 and (crossings[0]['scope'],crossings[0]['name'])==(sig['scope'],sig['name']), '必须恰好一条明确跨页信号')
    require(sig['sink'] in inside and sig['source'] not in inside and set(crossings[0]['pins'])=={sig['source'],sig['sink']}, '方向、边界或端点不符')
    require(request.get('boundary_wire') and request['boundary_wire'] in selected, '缺切断边界实线的归属与端口落点')
    boundary=objects[request['boundary_wire']]
    require(boundary['kind']=='Wire' and boundary.get('net')==sig['name'] and boundary.get('scope')==sig['scope'], '边界线网络不符')
    require(len(request.get('port_positions',[]))==2 and all(point(p) for p in request['port_positions']), '缺两页端口坐标')
    return dict(status='仅预演，未执行迁移',evidence_level=bundle['evidence_level'],objects=[dict(id=k,from_page=source,to_page=dest) for k in sorted(selected)],members=members,ports=[dict(page=source,direction='OUT',endpoint=sig['source'],at=request['port_positions'][0],name=sig['name'],scope=sig['scope']),dict(page=dest,direction='IN',endpoint=sig['sink'],at=request['port_positions'][1],name=sig['name'],scope=sig['scope'])],unchanged=sorted(set(objects)-selected),blocked=['离线预演不能直接应用，真实迁移仅限 migrate.py 新建的独立指示支路'],expected_page_changes={m:[source,dest] for m in members})


def compare_project(before,after,request):
    """Semantic whole-project comparison; explicit page changes never hide electrical changes."""
    intent=preview(before,request)
    require(before['project']==after['project'] and before['evidence_level']==after['evidence_level'],
            '工程或证据等级变化')
    a,ao=index(before);b,bo=index(after)
    require(set(after['pages'])=={request['from'],request['to']}, '页清单变化')
    for page,v in before['pages'].items():
        require(v.get('uuid')==after['pages'][page].get('uuid'), '源页身份变化')
    for port in intent['ports']:
        entries=after['pages'][port['page']]['ports']
        require(len(entries)==1, '缺端口或额外端口')
        if after['evidence_level']=='client-readback':
            require(entries[0].get('at')==port['at'], '端口落点变化')
    require(set(a)==set(b), '整工程端点变化')
    changes=[]
    for pin,p in a.items():
        q=b[pin]
        require((p['net'],p['scope'])==(q['net'],q['scope']), '连接或作用域变化 '+pin)
        expected=request['to'] if pin.split('.')[0] in request['members'] else p['page']
        require(q['page']==expected, '非预期页归属 '+pin)
        if p['page']!=q['page']:changes.append(pin)
    require(set(ao)<=set(bo), '原对象身份丢失')
    added=set(bo)-set(ao)
    port_ids={p['id'] for v in after['pages'].values() for p in v['ports']}
    require(added==port_ids and len(port_ids)==2, '非预期新增对象')
    moved=set(request['objects'])
    for key,obj in ao.items():
        expected=deepcopy(obj)
        if key in moved:expected['page']=request['to']
        require(bo[key]==expected, '原对象、范围外或身份变化 '+key)
    for page,v in before['pages'].items():
        for ref,p in v['parts'].items():
            dest=request['to'] if ref in request['members'] else page
            require(after['pages'][dest]['parts'].get(ref)==p, '器件属性或身份变化 '+ref)
    return dict(trace=trace(after,request['signal']),expected_page_changes=changes,outside_changes=0)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('op',choices=['trace','preview','compare']);p.add_argument('bundle',type=Path);p.add_argument('request',type=Path);p.add_argument('--after',type=Path)
    a=p.parse_args();b,r=read(a.bundle),read(a.request)
    result=compare_project(b,read(a.after),r) if a.op=='compare' else trace(b,r) if a.op=='trace' else preview(b,r)
    print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':
    try:main()
    except (ValueError,KeyError,TypeError) as e:raise SystemExit('未验证，阻止验收：'+str(e))
