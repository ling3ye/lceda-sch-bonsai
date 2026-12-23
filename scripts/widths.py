"""原理图显示等级、非电气图例及逐段回读。不会生成 PCB 规则。"""
import argparse
import math
from pathlib import Path
from groups import read, require, named

DEFAULT_MM = (.15, .20, .30, .40, .50, .60, .80, 1, 1.5, 2)
COLOR = '#17665D'


def validate(plan):
    rows = plan['segments']
    require(rows and named(plan.get('version')) and named(plan.get('source')), '缺线宽段、映射版本或来源')
    mm = plan['mm']
    require(len(mm) == 10 and all(type(x) in (int, float) and math.isfinite(x) and x > 0 for x in mm)
            and all(x < y for x, y in zip(mm, mm[1:])), '线宽参考目标应为十级递增正数')
    seen, levels = set(), {}
    require(len(plan['uses']) == 10, '需要十级用途')
    for s in rows:
        line=s['line']
        require(len(line)>=4 and len(line)%2==0 and all(type(x) in (int,float) and math.isfinite(x) for x in line)
                and all((line[i]==line[i+2]) != (line[i+1]==line[i+3]) for i in range(0,len(line)-2,2)),
                '非法线段端点')
        ident = s['id']
        require(named(ident) and ident not in seen, '重复或空线段 ID')
        seen.add(ident)
        require(all(named(s.get(k)) for k in ('net', 'role', 'source', 'current')), ident+' 缺网络、功能、来源或电流状态')
        level = s['level']
        require(type(level) is int and 1 <= level <= 10, ident+' 缺 1–10 级显示线宽')
        key = s['net'], s['role']
        require(levels.setdefault(key, level) == level, str(key)+' 同网同功能线宽不一致')
        require(s['state'] in ('参考', '已验证', '待核'), ident+' 线宽状态未知')
        if s['state'] == '已验证':
            minimum = s.get('verified_min_mm')
            require(type(minimum) in (float,int) and 0 < minimum <= mm[level-1]
                    and named(s.get('conditions')), ident+' 缺有效下限或验证条件')
        else:
            require(s.get('verified_min_mm') is None, ident+' 不可把参考目标当已验证下限')
        if s['state'] == '待核':
            require(named(s.get('reason')), ident+' 未说明待核原因')
    return rows


def legend(plan):
    """两列五行。矩形外高等于等级，不引入任何电气线段。"""
    rows = validate(plan)
    x, top = plan['origin']
    expanded = plan.get("style") == "indicator"
    box = [x-20, top-180, x+420, top+30] if expanded else [x, top-110, x+410, top]
    if plan.get("style") == "compact":
        box = [x-15,top-113,x+400,top+10]
    l, b, r, t = plan['area']
    require(l <= box[0] and box[3] <= t and box[1] >= b and box[2] <= r, '线宽图例越界')
    for a, y, c, z in plan['reserved']:
        require(box[2] <= a or box[0] >= c or box[3] <= y or box[1] >= z, '线宽图例与标题栏或功能块重叠')
    texts = [[x,top,plan['title'],8], [x,top-12,plan['subtitle'],6.5],
             [x,top-88,plan['note'],6.5], [x,top-99,plan['conditions'],6.5]]
    if expanded:
        texts = [[x,top,plan['title'],14],[x,top-24,plan['subtitle'],9],
                 [x,top-137,plan['note'],9],[x,top-152,plan['conditions'],9]]
    bars = []
    for i, mm in enumerate(plan['mm']):
        level = i+1
        used = any(s['level'] == level for s in rows)
        role = plan['uses'][i] if used or plan.get('projectLegend') else '未使用'
        require(named(role) and (not used or role != '未使用'), '缺等级用途')
        a, y = x + 205*(i//5), top-28-13*(i%5)
        size = 9 if expanded else 6.5
        if expanded:
            y = top-49-18*(i%5)
        texts.append([a,y+4,f'{level:02d}',size])
        texts.append([a+51,y+4,f'{mm:.2f} / {mm/0.0254:.1f}   {role}',size])
        bars.append([a+15,y+(level-1)/2,29,max(.01,level-1)])
    for index,(a,y,s,h) in enumerate(texts):
        require(named(s) and '\n' not in s, '线宽图例字段缺失或换行')
        span = (400 if expanded else 410) if index < 4 else 154
        require(sum(1 if ord(c)>127 else .6 for c in s)*h <= span, '线宽图例文字过长 '+s)
    return dict(texts=texts,bars=bars,box=box)


def audit_legend(plan, objects):
    expected = legend(plan)
    for x,y,text,size in expected['texts']:
        require(sum(r['kind']=='Text' and (r['X'],r['Y'],r['Content'],r['FontSize'])==(x,y,text,size)
                    for r in objects)==1, '图例文字缺失、移位或重复 '+text)
    for x,y,w,h in expected['bars']:
        require(sum(r['kind']=='Rectangle' and (r['TopLeftX'],r['TopLeftY'],r['Width'])==(x,y,w)
                    and abs(r['Height']-h) <= .011
                    and r['LineWidth']==1 and r['FillStyle'] in (None,'Solid','SOLID') and bool(r['FillColor'])
                    for r in objects)==1, '图例示意线宽不符 '+str(h))


def audit(plan, observed):
    rows = validate(plan)
    def index(items):
        return {s['id']:(s['net'],s['line'],s['level']) for s in items}
    expected, actual = index(rows), index(observed['segments'])
    require(len(actual)==len(observed['segments']) and expected==actual,
            '逐段线宽、端点、网络或覆盖不符 '+str([k for k in expected.keys()|actual.keys() if expected.get(k)!=actual.get(k)][:6]))
    audit_legend(plan, observed['objects'])
    return f"线宽核对通过，{len(rows)} 段，图例 10 级"


def report(plan):
    rows = validate(plan)
    lines = ['# 原理图线宽与 PCB 布线建议', '',plan['version']+' · '+plan['source'],plan['conditions'],
             '','|段 ID|网络|功能|等级|目标 mm / mil|已验证下限 mm / mil|电流|状态|依据与条件|',
             '|---|---|---|---|---|---|---|---|---|']
    def pair(v):
        return f'{v:.2f} / {v/.0254:.1f}' if v else '待核'
    for s in rows:
        basis = ' '.join(s.get(k,'') for k in ('source','conditions','reason')).strip()
        lines.append('|'+ '|'.join(map(str,[s['id'],s['net'],s['role'],s['level'],pair(plan['mm'][s['level']-1]),
                       pair(s.get('verified_min_mm')),s['current'],s['state'],basis]))+'|')
    return '\n'.join(lines)+'\n'


def indicator_plan(wires, widths, design):
    """固定 LED 模板只支持每网一种用途，复杂分段另走逐段接口。"""
    segments = []
    labels = {'ground':'回流','power':'供电','signal':'指示支路'}
    for i,w in enumerate(wires):
        n = w['net']
        rule = widths[n]
        segments.append(dict(id=f'W{i+1}', net=n, line=w['line'], level=w['width'],
                             role=labels[design['nets'][n]['role']], state='参考',
                             source=rule['source']+' '+rule['version'], current=rule.get('current','待核')))
    uses = [' / '.join(sorted({s['role'] for s in segments if s['level']==i})) or '未使用'
            for i in range(1,11)]
    return dict(segments=segments, mm=list(DEFAULT_MM), version='LED v1', source='输入 widths 与 wire-width.md',
                area=[20,20,1140,805], origin=[700,760], style='indicator', reserved=[[20,20,665,805],[430,20,1140,210]],
                title='线宽图例    /    LED v1',
                subtitle='PCB 参考目标（mm / mil）    ·    各级下限待核    ·    依据设计线宽表',
                note='显示等级只表达布线意图，设计电流与分段依据见 net-class.md',
                conditions='铜厚、层别、温升和压降待核，未写入 PCB 规则。', uses=uses)


def rendered(canvas, svg):
    """4.1.128 单页导出。按 SVG 线段 ID 取实际宽度，按画布组 ID 取网络。"""
    from xml.etree import ElementTree
    groups = {w['primitiveId']: w['net'] for w in canvas['w']}
    objects, segments = [], []
    graphics = {r['primitiveId']:r for r in canvas['r']+canvas['t']}
    for e in ElementTree.parse(svg).iter():
        props = dict(item.split(':',1) for item in e.get('style','').split(';') if ':' in item)
        ident = e.get('id')
        if e.get('c_partid') == 'wire':
            points = list(map(float,e.get('points').split()))
            require(len(points)==4 and not e.get('transform'), '导出线段格式未知')
            segments.append(dict(id=ident,net=groups[e.attrib['data-group-id']],
                                 line=[points[0],-points[1],points[2],-points[3]],
                                 level=float(props['stroke-width'])))
        elif ident in graphics:
            item = graphics[ident]
            if e.tag.endswith('rect') and item['primitiveType']=='Rectangle':
                fill = props.get('fill')
                if fill and fill!='none' and not fill.startswith('url'):
                    objects.append(dict(kind='Rectangle',TopLeftX=float(e.get('x')),TopLeftY=-float(e.get('y')),
                                        Width=float(e.get('width')),Height=float(e.get('height')),
                                        LineWidth=float(props['stroke-width']),FillStyle='Solid',FillColor=fill))
            elif e.tag.endswith('text') and item['primitiveType']=='Text':
                objects.append(dict(kind='Text',X=float(e.get('x')),Y=-float(e.get('y')),
                                    FontSize=item['fontSize'],Content=''.join(e.itertext())))
    require(len(segments)==sum(len(w['line'])//4 for w in canvas['w']), '导出与画布线段数不符')
    return dict(segments=segments,objects=objects)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',type=Path)
    p.add_argument('--readback',type=Path)
    p.add_argument('--report',type=Path)
    p.add_argument('--canvas',type=Path)
    p.add_argument('--svg',type=Path)
    args=p.parse_args()
    if bool(args.canvas)!=bool(args.svg) or (args.canvas and args.readback):
        p.error('请同时提供 --canvas 和 --svg，或仅提供 --readback')
    data=read(args.plan)
    legend(data)
    observed = rendered(read(args.canvas),args.svg) if args.canvas else read(args.readback) if args.readback else None
    print(audit(data,observed) if observed is not None else '仅计划预检通过，未验收')
    if args.report:
        with args.report.open('x',encoding='utf8') as out:
            out.write(report(data))
