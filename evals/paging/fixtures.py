"""Synthetic migration manifests. No client or electrical correctness claims."""
import json
from copy import deepcopy
from pathlib import Path


def fixtures():
    scope='S1';sig=dict(name='CTRL',scope=scope,source='J1.1',sink='R7.1')
    def pin(net):return dict(scope=scope,net=net)
    parts={'J1':dict(id='c1',value='control connector',pins={'1':pin('CTRL'),'2':pin('GND')}),'R7':dict(id='c2',value='1k',pins={'1':pin('CTRL'),'2':pin('N17')}),'D2':dict(id='c3',value='LED',pins={'1':pin('N17'),'2':pin('GND')})}
    objects={'c1':dict(kind='Component',owner='J1'),'c2':dict(kind='Component',owner='R7'),'c3':dict(kind='Component',owner='D2'),'w1':dict(kind='Wire',owner='indicator',net='CTRL',scope=scope),'w2':dict(kind='Wire',owner='indicator',net='N17',scope=scope),'text':dict(kind='Text',owner='indicator'),'gnd':dict(kind='Component',owner='indicator')}
    nets=[dict(name=n,scope=scope,pins=ps,role=role,**extra) for n,ps,role,extra in [('CTRL',['J1.1','R7.1'],'signal',{}),('N17',['R7.2','D2.1'],'signal',{}),('GND',['J1.2','D2.2'],'ground',dict(global_verified=True,symbol_evidence='synthetic ground symbols'))]]
    before=dict(project='synthetic',expected_pages=['P1'],collected_pages=['P1'],evidence_level='simulation',pages={'P1':dict(parts=parts,objects=objects,ports=[])},nets=nets,semantics=dict(scope=scope,source='synthetic same schematic test'))
    req=dict(group='indicator',members=['R7','D2'],objects=[k for k in objects if k!='c1'],**{'from':'P1','to':'P2'},signal=sig,boundary_wire='w1',port_positions=[[100,100],[200,100]])
    after=deepcopy(before);after['expected_pages']=after['collected_pages']=['P1','P2'];after['pages']['P2']=dict(parts={},objects={},ports=[])
    for ref in req['members']:after['pages']['P2']['parts'][ref]=after['pages']['P1']['parts'].pop(ref)
    for key in req['objects']:after['pages']['P2']['objects'][key]=after['pages']['P1']['objects'].pop(key)
    for page,direction,endpoint in [('P1','OUT','J1.1'),('P2','IN','R7.1')]:
        after['pages'][page]['ports']=[dict(id='port'+page,name='CTRL',scope=scope,direction=direction,endpoint=endpoint,wire_verified=True)]
        after['pages'][page]['objects']['port'+page]=dict(kind='Component',owner='CTRL')
    return before,req,after

if __name__=='__main__':
    out=Path(__file__).parent
    b,r,a=fixtures()
    for name,data in zip(['before','request','after','signal'],[b,r,a,r['signal']]):(out/(name+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2))
