import sys,time,tracemalloc,json,platform,statistics,argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from xmlstream import Engine
import xml.etree.ElementTree as ET

def chunks(n):
 yield b'<r xmlns:n="urn:n">'
 for i in range(n):yield ('<n:item id="%d"><v>%s</v></n:item>'%(i,'x'*128)).encode()
 yield b'</r>'
def once(mode,n,confirmation='subtree'):
 tracemalloc.start();t=time.perf_counter();count=0
 if mode=='stream':
  e=Engine({'q':'//n:item'},{'n':'urn:n'},mode=confirmation)
  for block in chunks(n):count+=len(e.feed(block))
  count+=len(e.finish());assert count==n
 else:
  root=ET.fromstring(b''.join(chunks(n)));count=len(root.findall('{urn:n}item'));assert count==n
 dt=time.perf_counter()-t;peak=tracemalloc.get_traced_memory()[1];tracemalloc.stop()
 return {'seconds':dt,'peak_bytes':peak,'results':count}
def main():
 p=argparse.ArgumentParser()
 p.add_argument('--confirmation',choices=('subtree','document'),default='subtree',
                help='streaming confirmation mode (document ids stay out of the subtree baseline)')
 a=p.parse_args()
 out={}
 for mode in ['stream','tree']:
  once(mode,1000,a.confirmation);out[mode]=[once(mode,10000,a.confirmation) for _ in range(5)]
 print(json.dumps({'python':sys.version,'platform':platform.platform(),'confirmation':a.confirmation,'protocol':'warmup1 repeat5 median time; all actual traced peaks retained','raw':out,'median_seconds':{k:statistics.median(x['seconds'] for x in v) for k,v in out.items()}},indent=2))
if __name__=='__main__':main()
