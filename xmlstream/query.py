import re
from dataclasses import dataclass
NAME=r'(?:[A-Za-z_][\w.-]*:)?[A-Za-z_][\w.-]*'
@dataclass(frozen=True)
class Step:
    axis:str
    name:tuple
    attribute:object=None
    value:object=None
@dataclass(frozen=True)
class Query:
    identity:str
    steps:tuple

def expand(name,bindings):
    if name=='*':return ('*','*')
    if ':' in name:
        prefix,local=name.split(':')
        if prefix not in bindings:raise ValueError('unbound query prefix')
        return bindings[prefix],local
    return '',name

def compile_query(identity,source,bindings):
    if not isinstance(source,str) or not source.startswith('/'):raise ValueError('absolute path required')
    steps=[];pos=0
    while pos<len(source):
        axis='descendant' if source.startswith('//',pos) else 'child';pos+=2 if axis=='descendant' else 1
        pattern=r'('+NAME+r'|\*)(?:\[@('+NAME+r')=([\x27\x22])([^\x27\x22]*)\3\])?'
        m=re.match(pattern,source[pos:])
        if not m:raise ValueError('unsupported query syntax')
        token,attr,quote,value=m.groups();steps.append(Step(axis,expand(token,bindings),expand(attr,bindings) if attr else None,value));pos+=m.end()
        if pos<len(source) and source[pos]!='/':raise ValueError('unsupported predicate or operator')
        if pos<len(source) and source[pos:] in ('/','//'):raise ValueError('incomplete path')
    if not steps:raise ValueError('empty path')
    return Query(identity,tuple(steps))
