"""Interpret result schemas without treating schema metadata as result fields."""
def contract(case):return case.get('output_contract',case.get('outputContract',{})) or {}
def keys(c):
    if isinstance(c,list):return [x if isinstance(x,str) else x.get('name',x.get('key',x.get('field'))) for x in c]
    if not isinstance(c,dict):return []
    if isinstance(c.get('properties'),dict):return list(c['properties'])
    if isinstance(c.get('required_fields'),list):return c['required_fields']
    if 'fields' in c:
        f=c['fields'];return list(f) if isinstance(f,dict) else keys(f)
    return list(c)
def scaffold(c):
    if isinstance(c,dict) and isinstance(c.get('properties'),dict):return {k:scaffold(v) if isinstance(v,dict) and v.get('type')=='object' else None for k,v in c['properties'].items()}
    return {k:None for k in keys(c) if k}
def check(value,schema,errors,path='result'):
    if not isinstance(schema,dict):return
    typ=schema.get('type');ts={'object':dict,'array':list,'string':str,'number':(int,float),'integer':int,'boolean':bool,'null':type(None)}
    if isinstance(typ,str) and typ in ts and (not isinstance(value,ts[typ]) or typ in ('number','integer') and isinstance(value,bool)):
        errors.append(path+': expected '+typ);return
    if 'enum' in schema and value not in schema['enum']:errors.append(path+': outside allowed enum')
    if isinstance(value,dict):
        for k in schema.get('required',[]):
            if k not in value:errors.append(path+': missing '+k)
        for k,s in schema.get('properties',{}).items():
            if k in value:check(value[k],s,errors,path+'.'+k)
        if schema.get('additionalProperties') is False:
            for k in value.keys()-schema.get('properties',{}).keys():errors.append(path+': extra key '+k)
    if isinstance(value,list) and isinstance(schema.get('items'),dict):
        for i,v in enumerate(value):check(v,schema['items'],errors,path+f'[{i}]')
