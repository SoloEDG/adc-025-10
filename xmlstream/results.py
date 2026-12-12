from dataclasses import dataclass
from collections import deque
@dataclass(frozen=True)
class Result:
    node_id:int
    query:str
    expanded_name:tuple
    xml:str
    confirmation:str='subtree_closed'
class Results:
    def __init__(self):self.pending=deque();self.closed={};self.remaining={}
    def candidate(self,frame,queries):
        self.remaining[frame.node_id]=len(queries)
        for query in queries:self.pending.append((frame,query))
    def close(self,node_id,xml):
        if node_id in self.remaining:self.closed[node_id]=xml
    def drain(self):
        out=[]
        while self.pending and self.pending[0][0].node_id in self.closed:
            f,q=self.pending.popleft();out.append(Result(f.node_id,q,f.name,self.closed[f.node_id]));self.remaining[f.node_id]-=1
            if not self.remaining[f.node_id]:del self.remaining[f.node_id];del self.closed[f.node_id]
        return out
    def abort(self):self.pending.clear();self.closed.clear();self.remaining.clear()
