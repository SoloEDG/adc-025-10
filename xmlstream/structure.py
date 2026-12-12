from dataclasses import dataclass
@dataclass(frozen=True)
class Frame:
    node_id:int
    raw_name:str
    name:tuple
    attributes:dict
class Structure:
    def __init__(self):self.stack=[];self.count=0
    def enter(self,raw,attrs,ns):
        name=ns.expand(raw);expanded={}
        for key,value in attrs.items():
            if key=='xmlns' or key.startswith('xmlns:'):continue
            k=ns.expand(key,attribute=True)
            if k in expanded:raise ValueError('duplicate expanded attribute')
            expanded[k]=value
        self.count+=1;frame=Frame(self.count,raw,name,expanded);self.stack.append(frame);return frame
    def exit(self,raw):
        if not self.stack or self.stack[-1].raw_name!=raw:raise ValueError('unbalanced element')
        return self.stack.pop()
