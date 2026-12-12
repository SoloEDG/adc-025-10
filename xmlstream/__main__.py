import argparse,sys,json
from dataclasses import asdict
from . import Engine
p=argparse.ArgumentParser();p.add_argument('--query',required=True);p.add_argument('--chunk',type=int,default=4096);a=p.parse_args()
if a.chunk<1:p.error('positive chunk size required')
e=Engine({'query':a.query})
while True:
 b=sys.stdin.buffer.read(a.chunk)
 if not b:break
 for r in e.feed(b):print(json.dumps(asdict(r),ensure_ascii=False))
for r in e.finish():print(json.dumps(asdict(r),ensure_ascii=False))
print(json.dumps({'document_valid':e.document_valid}),file=sys.stderr)
