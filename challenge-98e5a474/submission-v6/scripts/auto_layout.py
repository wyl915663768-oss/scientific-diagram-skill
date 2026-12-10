#!/usr/bin/env python3
"""Initial evidence-preserving layout with separate compartment lanes.

Explicit nested groups are supported. Containment edges require declared groups;
unsupported containers are rejected rather than silently omitted. Review layout.
"""
import argparse,copy,json,sys
from collections import deque,defaultdict
from pathlib import Path
DIRECTED={'activation','inhibition','causal','conversion','flow'}
STYLE={'activation':('vee','#0072B2'),'inhibition':('bar','#D55E00'),'causal':('vee','#333333'),'conversion':('vee','#009E73'),'flow':('vee','#009E73'),'binding':('none','#555555'),'generic':('none','#555555')}
def layout(m,width=None,height=None):
    entities=copy.deepcopy(m.get('entities',[]));ids=[e['id'] for e in entities]
    if not ids or len(ids)!=len(set(ids)):raise ValueError('entity IDs must be present and unique')
    groups={g['id']:copy.deepcopy(g) for g in m.get('groups',[])}
    if len(groups)!=len(m.get('groups',[])):raise ValueError('duplicate group IDs')
    em={e['id']:e for e in entities};rels=[];warnings=[]
    for r in m.get('relationships',[]):
        if r['type']=='containment':
            if r['from'] not in groups or r['to'] not in em:raise ValueError('containment requires from=declared group ID and to=entity ID; convert the actual container explicitly')
            old=em[r['to']].get('group')
            if old and old!=r['from']:raise ValueError('contradictory compartment assignment')
            em[r['to']]['group']=r['from'];continue
        if r['from'] not in em or r['to'] not in em or r['type'] not in STYLE:raise ValueError('unknown relationship endpoint/type')
        rels.append(r)
    def ancestry(gid):
        seen=[]
        while gid:
            if gid not in groups or gid in seen:raise ValueError('unknown/cyclic group parent')
            seen.append(gid);gid=groups[gid].get('parent')
        return seen
    for g in groups:ancestry(g)
    for e in entities:
        if e.get('group'):ancestry(e['group'])
    adj=defaultdict(list);degree={i:0 for i in ids};rank={i:0 for i in ids};todo=deque()
    for r in rels:
        if r['type'] in DIRECTED and r['from']!=r['to']:adj[r['from']].append(r['to']);degree[r['to']]+=1
    todo.extend(i for i in ids if not degree[i]);seen=[]
    while todo:
        i=todo.popleft();seen.append(i)
        for j in adj[i]:
            rank[j]=max(rank[j],rank[i]+1);degree[j]-=1
            if not degree[j]:todo.append(j)
    if len(seen)<len(ids):
        unresolved=[i for i in ids if i not in seen]
        for j,i in enumerate(unresolved):rank[i]=max(rank.values())+1
        warnings.append('Cycles retained, but rank order is a drawing heuristic; review feedback paths: '+str(unresolved))
    mr=max(rank.values());constraint=m.get('constraints',{}).get('size_mm',{})
    W=width or constraint.get('width') or max(140,50+55*mr)
    if W<45 or (mr and (W-45)/mr<32):raise ValueError('fixed canvas too narrow for automatic ranks; use compact/manual layout without changing science')
    # DFS makes descendant compartments contiguous, so boxes cannot span foreign nodes.
    units=[]
    def visit(g):
        if any(e.get('group')==g for e in entities):units.append(g)
        for child in groups:
            if groups[child].get('parent')==g:visit(child)
    visit(None)
    counts={g:max([sum(e.get('group')==g and rank[e['id']]==r for e in entities) for r in range(mr+1)]+[1]) for g in units}
    needed=30+sum(counts[g]*20+14+len(ancestry(g))*3 if g else counts[g]*20+14 for g in units)+18
    H=height or constraint.get('height') or max(95,needed)
    if H<needed:raise ValueError('fixed canvas too short for separated compartments; use deliberate manual layout')
    positions={};y=14
    for g in units:
        y+=8+len(ancestry(g))*3 if g else 6
        for r in range(mr+1):
            members=[e for e in entities if e.get('group')==g and rank[e['id']]==r]
            for n,e in enumerate(members):
                x=22.5+(W-45)*r/mr if mr else W/2
                label=str(e.get('display_label',e.get('label',e['id'])))
                w=min(40,max(24,sum(1 if ord(c)>255 else .55 for c in label)*1.3+7))
                positions[e['id']]={'x':x,'y':y+n*20+7,'width':w,'height':14}
        y+=counts[g]*20+8
    outentities=[]
    for e in entities:
        e.update(positions[e['id']]);e.update(label=e.get('display_label',e.get('label',e['id'])),shape=e.get('shape','rounded_rect'),fill=e.get('fill','#e8f0fe'),stroke=e.get('stroke','#0072B2'),font_size=e.get('font_size',8));outentities.append(e)
    outgroups=[]
    for gid in sorted(groups,key=lambda g:len(ancestry(g)),reverse=True):
        members=[e for e in outentities if gid in ancestry(e.get('group'))]
        if not members:raise ValueError('empty declared group '+gid+'; inspect source/manifest')
        children=[g for g in outgroups if g.get('parent')==gid]
        xmin=min([e['x']-e['width']/2 for e in members]+[g['x'] for g in children])-3
        xmax=max([e['x']+e['width']/2 for e in members]+[g['x']+g['width'] for g in children])+3
        ymin=min([e['y']-e['height']/2 for e in members]+[g['y'] for g in children])-5
        ymax=max([e['y']+e['height']/2 for e in members]+[g['y']+g['height'] for g in children])+3
        g=groups[gid];g.update(x=xmin,y=ymin,width=xmax-xmin,height=ymax-ymin,fill='#f5f7fa',stroke='#68788b',dashed=True);outgroups.append(g)
    edges=[];legend=[]
    for r in rels:
        edge=copy.deepcopy(r);head,color=STYLE[r['type']];edge.update(arrow_head=head,color=r.get('color',color),style='dashed' if r.get('certainty') in ('low','unresolved') else 'solid');edges.append(edge)
    for kind in dict.fromkeys(r['type'] for r in edges):
        edge=next(e for e in edges if e['type']==kind);legend.append({'kind':'edge','label':kind,'color':edge['color'],'arrow_head':edge['arrow_head']})
    spec={'schema':'sci-diagram/v1','title':m.get('title','Source-bound schematic'),'size_mm':{'width':W,'height':H},'entities':outentities,'relationships':edges,'groups':list(reversed(outgroups)),'legend':legend,'notes':{'legend':{'x':12,'y':H-5-4*len(legend)}}}
    return spec,warnings

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',required=True,type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--width-mm',type=float);p.add_argument('--height-mm',type=float);a=p.parse_args();s,w=layout(json.loads(a.manifest.read_text()),a.width_mm,a.height_mm);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(s,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'output':str(a.out),'warnings':w,'entities':len(s['entities']),'relationships':len(s['relationships']),'groups':len(s['groups']),'next':'Check source semantics, route around obstacles, render and inspect'}));return 0
if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,KeyError,OSError) as e:print('auto_layout: '+str(e),file=sys.stderr);raise SystemExit(2)
