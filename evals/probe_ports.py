"""Create the fixed isolated two-connector probe; no migration is performed."""
import argparse
import json
import re
import sys
import time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import eda
from groups import require,read
from measure import collect,dump
from emit import isolated
from verify_ports import bundle,signal
from paging import trace


def probe(name,folder,omit=False):
    require(re.fullmatch(r'SchBeauty-Stage4-[A-Za-z0-9-]+',name), '仅独立测试名称')
    require(not folder.exists(), '记录已存在，禁止重试现场')
    folder.mkdir(parents=True);sid=None;path=None
    try:
        sid=eda.query(['open','--headless','true'])['sessionId']
        roots=eda.provision(sid,dict(op='roots'))
        require(roots and all(not (Path(root)/name).exists() for root in roots), '目标已存在')
        r=eda.provision(sid,dict(op='create',name=name));dump(r,folder/'created.json')
        eda.query(['session','close','--session',sid,'--destroy']);sid=None
        paths=[Path(root)/name/(name+'.eprj3') for root in roots];paths=[p for p in paths if p.is_file()]
        require(len(paths)==1, '落盘路径不唯一');path=paths[0].resolve()
        sid=eda.query(['open','--path',str(path),'--headless','true'])['sessionId']
        deadline=time.monotonic()+30
        while True:
            v=eda.provision(sid,dict(op='probe'))
            if v.get('project')==r['project'] and len(v.get('pages') or [])==1:break
            require(time.monotonic()<deadline, '初始化未稳定');time.sleep(.5)
        t=eda.provision(sid,dict(op='setup',project=r['project']))
        before=collect(sid,t);dump(before,folder/'before.json')
        reg=dict(created_for_test=True,path=str(path),target=t,original_project='new-port-probe')
        isolated(sid,before,reg);dump(reg,folder/'registration.json')
        d=read(ROOT/'evals/drawing/library.json')['HDR-M_2.54_1x2P']['device']
        out=eda.ports_probe(sid,dict(target=t,device=d,omitSecond=omit));dump(out,folder/'after.json')
        b=bundle(out);dump(b,folder/'bundle.json');s=signal(b);dump(s,folder/'signal.json')
        try:result=trace(b,s)
        except ValueError as e:
            require(omit and '缺端口' in str(e), str(e))
            result=dict(status='预期反例被拦截',reason=str(e),electrical_netlist='same CTRL endpoints in this fixed probe')
        dump(result,folder/'result.json');return result
    except Exception as e:
        dump(dict(complete=False,path=str(path),error=str(e)),folder/'incomplete.json');raise
    finally:
        if sid:dump(eda.query(['session','close','--session',sid,'--destroy']),folder/'closed.json')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--name',required=True);p.add_argument('--journal',type=Path,required=True);p.add_argument('--omit-second',action='store_true')
    a=p.parse_args();print(json.dumps(probe(a.name,a.journal,a.omit_second),ensure_ascii=False))
