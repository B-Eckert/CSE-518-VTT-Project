"""Measure HTTP command acknowledgment on loopback with six polling player clients."""
import base64
import io
import json
import math
import os
import platform
import statistics
import sys
import tempfile
import threading
import time
import uuid
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.request import build_opener,HTTPCookieProcessor,Request
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
def client():return build_opener(HTTPCookieProcessor(CookieJar()))
def run():
    with tempfile.TemporaryDirectory() as temp:
        server.DB=Path(temp)/'fixture.db';server.init()
        http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);t=threading.Thread(target=http.serve_forever,daemon=True);t.start()
        url=f'http://127.0.0.1:{http.server_port}';dm=client();players=[]
        def call(c,path,p=None):
            q=Request(url+'/api/'+path,data=None if p is None else json.dumps(p).encode(),headers={'Content-Type':'application/json'})
            with c.open(q,timeout=15) as r:return json.load(r)
        call(dm,'start',{})
        for i in range(6):
            c=client();key=call(dm,'invite',{'name':f'Player {i+1}'})['invite'];call(c,'join',{'invite':key});players.append(c)
        def command(op,fields,rev):return call(dm,'command',dict(commandId=uuid.uuid4().hex,type=op,fields=fields,revision=rev))
        state=call(dm,'state');rev=state['revision']
        template=command('catalogImport',{'recordId':'srd51:monster:wolf'},rev)['result']['id'];rev+=1
        for n in range(100):
            placed=command('place',{'actor':template,'x':10+(n%10)*5,'y':10+(n//10)*5},rev)
            if n==0:token=placed['result']['id']
            rev+=1
        data=io.BytesIO();Image.open(server.ROOT/'static/art/briarwatch.webp').resize((2048,1365)).save(data,'WEBP',quality=85)
        image=call(dm,'art',{'bytes':base64.b64encode(data.getvalue()).decode(),'rights':'Original fixture'})['url']
        command('scene',{'id':state['scene'],'image':image},rev);rev+=1
        stop=threading.Event();errors=[]
        def poll(c):
            try:
                while not stop.is_set():call(c,'state');stop.wait(1)
            except Exception as ex:errors.append(str(ex))
        readers=[threading.Thread(target=poll,args=(c,),daemon=True) for c in players]
        for th in readers:th.start()
        timings=[]
        try:
            for n in range(60):
                start=time.perf_counter();command('move',{'id':token,'dx':1 if n%2==0 else -1},rev);timings.append((time.perf_counter()-start)*1000);rev+=1
        finally:
            stop.set()
            for th in readers:th.join()
            http.shutdown();http.server_close();t.join()
        assert not errors,errors
        cpu=platform.processor() or platform.machine()
        try:cpu=next(l.split(':',1)[1].strip() for l in Path('/proc/cpuinfo').read_text().splitlines() if l.startswith('model name'))
        except (OSError,StopIteration):pass
        print(json.dumps(dict(environment=platform.platform(),processor=cpu,python=platform.python_version(),players=6,tokens=100,mapPixels=[2048,1365],network='HTTP loopback',samples=len(timings),p50_ms=round(statistics.median(timings),2),p95_ms=round(sorted(timings)[math.ceil(.95*len(timings))-1],2),max_ms=round(max(timings),2),operation='Move a token, including durable commit and response. Six independent clients poll once per second. Browser rendering and remote LAN latency are excluded.'),indent=2))
if __name__=='__main__':run()
