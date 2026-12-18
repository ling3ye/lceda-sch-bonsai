"""离线核对独立标注、位置和真实端点。只检查清单指定的通道。"""
import argparse
import re
from pathlib import Path

from check_net_names import endpoints
from groups import read, require


def compact(text):
    return ''.join(text.split()).replace('（', '(').replace('）', ')')


def check(channels, drawing, netlist):
    require(isinstance(channels, list) and channels, '缺少通道清单')
    pins = endpoints(netlist)
    texts = drawing['t']
    issues = []
    seen = set()
    for t in texts:
        if re.search(r'\bVIN\d*\b', t['content'], re.I | re.ASCII) and re.search(
                r'\bFB\d*\b', t['content'], re.I | re.ASCII):
            issues.append('输入和反馈混写：'+t['content'])
    for ch in channels:
        vin, fb = ch['input'], ch['feedback']
        tag = fb['pin']
        require(tag not in seen, '反馈脚重复 '+tag)
        seen.add(tag)
        for role, info in [('输入', vin), ('反馈', fb)]:
            label, net, pin = info['label'], info['net'], info['pin']
            for point in (pin, info['peer']):
                if pins.get(point) != net:
                    issues.append(f'{tag} {role}端点 {point} 应接 {net}')
            if 'components' in netlist:
                ref, number = pin.rsplit('.', 1)
                actual = [p['pinInfoMap'][number]['name'] for p in netlist['components'].values()
                          if p['props']['Designator']==ref and number in p['pinInfoMap']]
                if len(actual)!=1 or label not in actual[0].split('/'):
                    issues.append(f'{pin} 库引脚名与 {label} 不符')
            x1,y1,x2,y2 = info['box']
            require(x1<x2 and y1<y2, '标注区域无效')
            if role=='输入':
                expected = f'{label}={net}'
            else:
                expected = f'{net}→{label}({pin})反馈采样'
            matches = [t for t in texts if x1<=t['x']<=x2 and y1<=t['y']<=y2
                       and compact(t['content'])==compact(expected)]
            if len(matches)!=1:
                issues.append(f'{pin} 请在{role}区单独标一次 {expected}')
            if role=='反馈':
                x,y = info['end']
                if not any(w['net']==net and (x,y) in zip(w['line'][::2],w['line'][1::2])
                           for w in drawing['w']):
                    issues.append(f'{pin} 反馈支路端点 {(x,y)} 未落在 {net}')
    return issues


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('channels','drawing','netlist'):
        parser.add_argument(name,type=Path)
    args=parser.parse_args()
    channels=read(args.channels)
    issues=check(channels,read(args.drawing),read(args.netlist))
    print(f'输入与反馈标注：{len(channels)} 路，{len(issues)} 项差异')
    for issue in issues:
        print(issue)
    raise SystemExit(int(bool(issues)))
