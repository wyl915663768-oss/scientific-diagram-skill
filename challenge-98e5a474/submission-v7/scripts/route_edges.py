#!/usr/bin/env python3
"""Route connectors on an orthogonal visibility grid around other node boxes.

Existing explicit waypoints are preserved unless --replace is used. This does not
change scientific endpoints/types, and does not avoid group labels or edge crossings.
"""
import argparse,copy,heapq,json,math
from pathlib import Path

def route(spec,replace=False):
    s=copy.deepcopy(spec);nodes={e['id']:e for e in s['entities']};warnings=[];changed=[]
    def blocked(a,b,boxes):
        x0,x1=sorted((a[0],b[0]));y0,y1=sorted((a[1],b[1]))
        for l,t,r,d in boxes:
            if abs(a[0]-b[0])<1e-8 and l<a[0]<r and max(y0,t)<min(y1,d):return True
            if abs(a[1]-b[1])<1e-8 and t<a[1]<d and max(x0,l)<min(x1,r):return True
        return False
    for edge in s['relationships']:
        if edge.get('waypoints') and not replace:continue
        a,b=nodes[edge['from']],nodes[edge['to']]
        if a is b:warnings.append('self-loop requires explicit source-reviewed route: '+edge['id']);continue
        sign=1 if b['x']>=a['x'] else -1
        start=(a['x']+sign*(a['width']/2+2),a['y']);end=(b['x']-sign*(b['width']/2+2),b['y'])
        boxes=[(e['x']-e['width']/2-1.2,e['y']-e['height']/2-1.2,e['x']+e['width']/2+1.2,e['y']+e['height']/2+1.2) for e in s['entities'] if e['id'] not in (a['id'],b['id'])]
        xs=sorted(set([start[0],end[0],3,s['size_mm']['width']-3]+[v for box in boxes for v in (box[0]-.2,box[2]+.2)]));ys=sorted(set([start[1],end[1],3,s['size_mm']['height']-3]+[v for box in boxes for v in (box[1]-.2,box[3]+.2)]))
        si=(xs.index(start[0]),ys.index(start[1]));goal=(xs.index(end[0]),ys.index(end[1]));heap=[(0,si,None)];best={(si,None):0};prev={};finish=None
        while heap:
            cost,point,direction=heapq.heappop(heap)
            if cost!=best.get((point,direction)):continue
            if point==goal:finish=(point,direction);break
            x,y=point
            for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                nx,ny=x+dx,y+dy
                if not (0<=nx<len(xs) and 0<=ny<len(ys)):continue
                u,v=(xs[x],ys[y]),(xs[nx],ys[ny])
                if blocked(u,v,boxes):continue
                direct=0 if dx else 1;nc=cost+math.dist(u,v)+(3 if direction is not None and direct!=direction else 0);key=((nx,ny),direct)
                if nc<best.get(key,float('inf')):best[key]=nc;prev[key]=(point,direction);heapq.heappush(heap,(nc,(nx,ny),direct))
        if finish is None:warnings.append('no obstacle-free route: '+edge['id']);continue
        path=[];cur=finish
        while cur in prev:path.append((xs[cur[0][0]],ys[cur[0][1]]));cur=prev[cur]
        path.append(start);path.reverse();compact=[]
        for p in path:
            if len(compact)>=2 and ((compact[-2][0]==compact[-1][0]==p[0]) or (compact[-2][1]==compact[-1][1]==p[1])):compact[-1]=p
            else:compact.append(p)
        edge['waypoints']=[list(p) for p in compact];changed.append(edge['id'])
    return s,{'routed':changed,'warnings':warnings,'not_checked':['edge crossings','group label intersections','scientific interpretation']}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--spec',required=True,type=Path);p.add_argument('--out',required=True,type=Path);p.add_argument('--replace',action='store_true');a=p.parse_args();s,r=route(json.loads(a.spec.read_text()),a.replace);a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(s,ensure_ascii=False,indent=2)+'\n');print(json.dumps(r));return 0
if __name__=='__main__':raise SystemExit(main())
