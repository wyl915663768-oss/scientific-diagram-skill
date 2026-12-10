#!/usr/bin/env python3
"""Compare a drawing specification to its scientific manifest, not just quotes.

Detects missing/extra entities/relations and changed direction/polarity/context.
It cannot decide whether the manifest correctly interprets the original science.
"""
import argparse,json,sys
from pathlib import Path

def audit(manifest,spec):
    errors=[];warnings=[]
    def index(rows,what):
        result={}
        for r in rows:
            k=r.get('id')
            if not k or k in result: errors.append(what+' missing/duplicate ID '+str(k))
            result[k]=r
        return result
    original=index(manifest.get('entities',[]),'manifest entity');drawn=index(spec.get('entities',[]),'drawn entity')
    for k in original.keys()-drawn.keys():errors.append('missing scientific entity '+str(k))
    for k in drawn.keys()-original.keys():errors.append('unsupported added entity '+str(k))
    membership={e['id']:e.get('group') for e in manifest.get('entities',[])}
    for r in manifest.get('relationships',[]):
        if r.get('type')=='containment':membership[r['to']]=r['from']
    for k in original.keys() & drawn.keys():
        if drawn[k].get('label')!=original[k].get('display_label',original[k].get('label',k)):errors.append('entity label changed without manifest display_label: '+str(k))
        if drawn[k].get('group')!=membership.get(k):errors.append('entity containment changed: '+str(k))
        lines=drawn[k].get('label_lines')
        if lines and ' '.join(' '.join(lines).split())!=' '.join(str(drawn[k].get('label','')).split()):errors.append('visible label_lines changed scientific label: '+str(k))
    rels=index([r for r in manifest.get('relationships',[]) if r.get('type')!='containment'],'manifest relationship');edges=index(spec.get('relationships',[]),'drawn relationship')
    for k in rels.keys()-edges.keys():errors.append('missing scientific relationship '+str(k))
    for k in edges.keys()-rels.keys():errors.append('unsupported added relationship '+str(k))
    for k in rels.keys() & edges.keys():
        for field in ('from','to','type'):
            if rels[k].get(field)!=edges[k].get(field):errors.append(f'{k}: altered {field}')
        required={'activation':'vee','inhibition':'bar','binding':'none','flow':'vee','causal':'vee','conversion':'vee','generic':'none'}.get(rels[k].get('type'))
        if edges[k].get('arrow_head',required)!=required:errors.append(f'{k}: inconsistent scientific end marker')
        if rels[k].get('certainty') in ('low','unresolved') and edges[k].get('style') not in ('dashed','dotted'):warnings.append(f'{k}: uncertainty has no distinct line style')
        if not rels[k].get('context'):warnings.append(f'{k}: species/condition/context not recorded; verify against actual source')
    groups={g['id']:g for g in spec.get('groups',[])}
    for e in spec.get('entities',[]):
        group=groups.get(e.get('group'))
        if e.get('group') and not group:errors.append('undefined containing group for '+e['id'])
        if group and not (group['x']<=e['x']-e['width']/2 and group['y']<=e['y']-e['height']/2 and group['x']+group['width']>=e['x']+e['width']/2 and group['y']+group['height']>=e['y']+e['height']/2):errors.append('node outside its declared biological compartment: '+e['id'])
        for gid,g in groups.items():
            if gid==e.get('group'):continue
            ancestor=e.get('group');seen=set()
            while ancestor and ancestor not in seen:
                seen.add(ancestor);ancestor=groups.get(ancestor,{}).get('parent')
            inside=g['x']<e['x']<g['x']+g['width'] and g['y']<e['y']<g['y']+g['height']
            if inside and gid not in seen:errors.append(f'{e["id"]}: false visual containment in {gid}')
    return {'schema':'scientific-manifest-drawing-audit/v1','ok':not errors,'errors':errors,'warnings':warnings,'scope':'manifest-to-drawing completeness and semantics only; primary-source interpretation and science remain native judgment'}
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--manifest',required=True,type=Path);p.add_argument('--spec',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();r=audit(json.loads(a.manifest.read_text()),json.loads(a.spec.read_text()));a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n');print(json.dumps(r,ensure_ascii=False,indent=2));return 0 if r['ok'] else 1
if __name__=='__main__':raise SystemExit(main())
