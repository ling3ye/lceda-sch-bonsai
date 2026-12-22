"""Round 14. A single externally driven indicator group in a fresh test project."""
import argparse
import base64
import time
from contextlib import contextmanager
from pathlib import Path
from copy import deepcopy

import eda
from build import _build
from draw import plan
from emit import isolated
from evidence import verified, pads
from groups import read, require
from measure import collect, dump, parent
from paging import preview, compare_project

ROOT = Path(__file__).resolve().parents[1]
NETS = {'CTRL':['J1.1','R7.1'], 'N17':['R7.2','D2.1'], 'GND':['J1.2','D2.2']}


def fixture():
    files = ROOT/'evals/drawing'
    p = plan(read(files/'single.json'),read(files/'library.json'))
    p['parts'] = [r for r in p['parts'] if r['ref'] != 'C3']
    # Preserve the historical migration fixture's anchors independently of sheet styling.
    for part in p['parts']:
        dy = (740 if part['role']=='connector' else 700 if part['role']=='resistor' else 710) - part['at'][1]
        part['at'][1] += dy
        for xy in part['pins'].values():
            xy[1] += dy
    del p['design']['parts']['C3']
    p['design']['nets'] = {n:dict(pins=ps,role='ground' if n=='GND' else 'signal')
                           for n,ps in NETS.items()}
    p['wires'] = [dict(net=n,line=line) for n,line in [
        ('CTRL',[220,745,300,745]),('GND',[220,735,250,735,250,680]),
        ('CTRL',[370,700,430,700]),('N17',[470,700,530,700]),
        ('GND',[570,700,610,700,610,650])]]
    p['flags'] = [['Ground','GND',250,680],['Ground','GND',610,650]]
    return dict(migrationFixture=True, **{k:p[k] for k in ('design','parts','wires','flags')})


def seed(name,folder):
    def check(raw,p):
        verified(raw,p['design'])
        return dict(nets=NETS)
    return _build(fixture(),name,folder,check)


@contextmanager
def opened(reg, count):
    path = Path(reg['path'])
    require(not any(r['path'] and Path(r['path']).resolve()==path for r in eda.sessions()),'工程已打开')
    sid = eda.query(['open','--path',str(path),'--headless','true'])['sessionId']
    try:
        isolated(sid,reg,reg)
        deadline = time.monotonic()+30
        while True:
            state = eda.provision(sid,dict(op='probe'))
            if state.get('project')==reg['target']['project'] and len(state.get('pages') or [])==count:
                break
            require(time.monotonic()<deadline,'工程未就绪')
            time.sleep(.5)
        yield sid
    finally:
        require(eda.query(['session','close','--session',sid,'--destroy'])['status']=='closed','未关闭')


def operation(sid,t,pages,op,**opts):
    return eda.migration(sid,dict(target=t,expected=pages,op=op,**opts))


def prepare(reg, folder):
    t = reg['target']
    with opened(reg,1) as sid:
        operation(sid,t,[t['page']],'focus')
        raw = collect(sid,t)
        verified(raw,fixture()['design'])
        dump(raw,folder/'stable.json')
        (folder/'original.png').write_bytes(base64.b64decode(operation(sid,t,[t['page']],'image')))
        b,req = manifest(raw)
        dump(b,folder/'before.json')
        dump(req,folder/'request.json')
        report = preview(b,req)
        dump(report,folder/'preview.json')
        print(report,flush=True)
        isolated(sid,raw,reg)
        now = collect(sid,t)
        require(all(now[k]==raw[k] for k in ('objects','netlist','library','pages')), '迁移基线过期')
        initial = eda.source_page(reg)
        receipt = operation(sid,t,[t['page']],'new')
        dump(receipt,folder/'page.json')
        second = dict(t,page=receipt['id'],name='P2')
        pages = [t['page'],second['page']]
        operation(sid,second,pages,'focus')
        blank = collect(sid,second)
        require(not evidence_page_ids(blank), '新页非空')
        dump(blank,folder/'blank.json')
        return b,req,[t,second],initial


def manifest(raw):
    b = evidence([raw])
    objects = b['pages']['P1']['objects']
    require(len(objects)==10 and not b['pages']['P1']['ports'], '模块范围异常')
    expected=fixture()
    for item in expected['parts']:
        part=b['pages']['P1']['parts'][item['ref']]
        require({n:v['xy'] for n,v in part['pins'].items()}==item['pins'], '锚点变化')
    from draw import line_union
    actual=[]
    for obj in objects.values():
        if obj['kind']=='Wire':
            line=obj['raw']['Line']
            actual.extend(dict(net=obj['net'],line=line[i:i+4]) for i in range(0,len(line),4))
    require(line_union(actual)==line_union(expected['wires']), '基线导线变化')
    require(sorted([o['raw']['X'],o['raw']['Y']] for o in objects.values()
                   if o['raw'].get('ComponentType')=='netflag')==[[250,680],[610,650]],'地符号缺失')
    selected = [k for k,v in objects.items() if v['owner']!='J1']
    boundary, = [k for k in selected if objects[k].get('net')=='CTRL']
    req = dict(group='indicator',members=['R7','D2'],objects=selected,
               signal=dict(scope=raw['target']['schematic'],name='CTRL',source='J1.1',sink='R7.1'),
               boundary_wire=boundary,port_positions=[[300,745],[370,700]],to='P2')
    req['from'] = 'P1'
    return b,req


def evidence(rows):
    t = rows[0]['target']
    scope = t['schematic']
    ids = {r['target']['page'] for r in rows}
    views = {}
    exported = None
    for raw in rows:
        page = raw['target']['name']
        require(page not in views and set(raw['pages'])==ids and len(raw['pages'])==len(rows)
                and raw['target']['project']==t['project'] and raw['target']['schematic']==scope
                and raw['path']==rows[0]['path'], '缺页或工程身份变化')
        nl = raw['netlist']
        require(nl['projectId']==t['project'] and nl['version']=='2.0.0','网表身份异常')
        packages,nets = pads(raw['pads'])
        require(nets=={n:set(ps) for n,ps in NETS.items()} and set(packages)=={'J1','R7','D2'},'PADS 差异')
        components = nl['components']
        if exported is None:
            exported=components
        require(exported==components, '两页导出的整工程网表不一致')
        pinmap = {c['props']['Designator']+'.'+num:p['net'] for c in components.values()
                  for num,p in c['pinInfoMap'].items()}
        require(len(components)==3 and pinmap=={p:n for n,ps in NETS.items() for p in ps},'JLCEDA 差异')
        objects,parts,ports = {},{},[]
        source = raw['objects']
        for k,o in source.items():
            kind = o.get('ComponentType')
            if kind=='sheet' or o['kind']=='Attribute':
                continue
            if kind=='part':
                ref = o['Designator']
                uid = o['UniqueId']
                require(uid and components[uid]['props']['Designator']==ref and ref not in parts
                        and packages[ref]==o['Footprint']['name'], '器件身份不符 '+ref)
                pins = {p['pinNumber']:dict(net=pinmap[ref+'.'+p['pinNumber']],scope=scope,
                                            xy=[p['x'],p['y']],name=p['pinName']) for p in o['pins']}
                require(len(pins)==len(o['pins'])==2 and sorted(raw['library'][ref])==
                        sorted([n,p['name']] for n,p in pins.items()), '工程库脚不符')
                lib=deepcopy(components[uid])
                channel=lib['props'].pop('Channel ID')
                require(channel.startswith('$'+page[1:]+'I'), 'Channel ID 页归属异常')
                parts[ref]=dict(id=k,uid=uid,pins=pins,export=lib)
                if ref=='J1':
                    parts[ref]['channel']=channel
                owner=ref
            elif kind=='netflag':
                require(o['Net']=='GND' and o['Symbol']['name']=='Ground-GND','非地符号')
                owner='J1' if o['X']==250 else 'indicator'
            elif kind=='netport':
                owner='CTRL'
                direction = 'OUT' if page=='P1' else 'IN'
                endpoint = 'J1.1' if page=='P1' else 'R7.1'
                pin, = o['pins']
                at = [pin['x'],pin['y']]
                require(o['Name']==o['Net']=='CTRL' and pin['pinType']==direction and
                        o['Symbol']['name']=='Netport-'+direction and at==[o['X'],o['Y']], '端口方向或名称异常')
                ports.append(dict(id=k,name='CTRL',scope=scope,direction=direction,endpoint=endpoint,at=at))
            else:
                require(o['kind']=='Wire','不支持的附加对象')
                owner='J1' if max(o['Line'][::2])<=300 else 'indicator'
            obj = objects[k]=dict(kind=o['kind'],owner=owner,raw=o)
            if o['kind']=='Wire':
                obj.update(net=o['Net'],scope=scope)
        for k,o in source.items():
            if o['kind']=='Attribute' and parent(o) in objects:
                attr = {a:v for a,v in o.items() if a!='PrimitiveId'}
                objects[parent(o)].setdefault('attrs',[]).append(attr)
        for obj in objects.values():
            obj.get('attrs',[]).sort(key=lambda a: (a['ParentPrimitiveId'],a['Key'],str(a['Value'])))
        for q in ports:
            ref,n = q['endpoint'].split('.')
            xy = parts[ref]['pins'][n]['xy']
            q['wire_verified']=any(o.get('Net')=='CTRL' and o['Line'] in
                                    [xy+q['at'],q['at']+xy] for o in source.values() if o['kind']=='Wire')
        views[page]=dict(parts=parts,objects=objects,ports=ports,uuid=raw['target']['page'])
    return dict(project=t['project'],pages=views,expected_pages=['P1','P2'][:len(rows)],
                collected_pages=list(views),evidence_level='client-readback',
                semantics=dict(scope=scope,source='same schematic, PADS + JLCEDA v2'),
                nets=[dict(name=n,scope=scope,pins=ps,role='ground' if n=='GND' else 'signal',
                           global_verified=n=='GND',symbol_evidence='Ground-GND') for n,ps in NETS.items()])


def capture_pair(reg,targets,folder,before,request,write=False):
    pages=[t['page'] for t in targets]
    with opened(reg,2) as sid:
        def focus(t):
            operation(sid,t,pages,'focus')
            isolated(sid,reg,reg)
        if write:
            intent=preview(before,request)
            ports=intent['ports']
            for t,port in zip(targets,ports):
                focus(t)
                raw=collect(sid,t)
                dump(raw,folder/('moved-'+t['name']+'.json'))
                expected=request['objects'] if t['name']=='P2' else intent['unchanged']
                require(set(evidence_page_ids(raw))==set(expected),'实际页归属不符')
                for key in expected:
                    require(raw['objects'][key]==before['pages']['P1']['objects'][key]['raw'],
                            '迁移后图元变化 '+key)
                dump(operation(sid,t,pages,'port',port=port),folder/('port-'+t['name']+'.json'))
        rows=[]
        for t in targets:
            focus(t)
            raw=collect(sid,t)
            dump(raw,folder/(('after-' if write else 'reopen-')+t['name']+'.json'))
            rows.append(raw)
            if not write:
                (folder/(t['name']+'.png')).write_bytes(base64.b64decode(operation(sid,t,pages,'image')))
        b=evidence(rows)
        dump(b,folder/('after.json' if write else 'reopened.json'))
        report=compare_project(before,b,request)
        report['channels']={c['props']['Designator']:c['props']['Channel ID']
                            for c in rows[0]['netlist']['components'].values()}
        return report


def evidence_page_ids(raw):
    return [k for k,o in raw['objects'].items() if o['kind']!='Attribute' and o.get('ComponentType')!='sheet']


def run(name,folder):
    eda.check_ready()
    folder.mkdir(parents=True)
    try:
        seed(name,folder/'seed')
        reg=read(folder/'seed/registration.json')
        before,req,targets,initial=prepare(reg,folder)
        eda.transfer_records(reg,targets,req['objects'],folder,initial)
        first=capture_pair(reg,targets,folder,before,req,True)
        final=capture_pair(reg,targets,folder,before,req)
        require(first==final,'重开端口或追脚变化')
        dump(final,folder/'result.json')
        return final
    except Exception as exc:
        dump(dict(complete=False,error=str(exc),project=name),folder/'incomplete.json')
        raise


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name',required=True)
    parser.add_argument('--journal',type=Path,required=True)
    args=parser.parse_args()
    print(run(args.name,args.journal))
