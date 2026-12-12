import argparse,json,sys
from . import Engine,DocumentFailure
p=argparse.ArgumentParser()
p.add_argument('--query',required=True)
p.add_argument('--chunk',type=int,default=4096)
p.add_argument('--mode',choices=('subtree','document'),default='subtree',
               help='subtree_closed local delivery (default) or whole-document confirmation')
a=p.parse_args()
if a.chunk<1:p.error('positive chunk size required')
e=Engine({'query':a.query},mode=a.mode)
def emit(result):
 print(json.dumps({'node_id':result.node_id,'query':result.query,
                   'expanded_name':list(result.expanded_name),'xml':result.xml,
                   'confirmation':result.confirmation,
                   'document_id':result.document_id},ensure_ascii=False))
# In document mode the caller deliberately defers reading until the document
# settles, so stdout never mixes unconfirmed payloads with confirmed ones.
held=[]
def take(results):
 if a.mode=='document':held.extend(results)
 else:
  for r in results:emit(r)
try:
 while True:
  b=sys.stdin.buffer.read(a.chunk)
  if not b:break
  take(e.feed(b))
 take(e.finish())
except DocumentFailure as failure:
 for r in held:emit(r)
 print(json.dumps({'document_valid':False,'document_id':failure.document_id,
                   'issued':[list(x) for x in failure.issued]}),file=sys.stderr)
 sys.exit(1)
for r in held:emit(r)
print(json.dumps({'document_valid':e.document_valid}),file=sys.stderr)
