"""518 VTT Prototype. One private campaign per created DM session; invite links are single use."""
import argparse
import base64
import hashlib
import hmac
import json
import mimetypes
import os
import secrets
import sqlite3
import sys
import threading
import time
import webbrowser
import zlib
from collections import deque,defaultdict
from contextlib import closing,contextmanager
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from assets import ingest
from commands import *
from domain import Command,Member
ROOT=Path(__file__).resolve().parent
DB=Path(os.environ.get('BTT_DB',ROOT/'runtime'/'campaigns.sqlite3'))
IGNORED={'check','chat','roll','target','notice','push','moderate'}
def pack(obj):return json.dumps(obj,separators=(',',':'),allow_nan=False)
def digest(v):return hashlib.sha256(v.encode()).hexdigest()
@contextmanager
def transaction():
    with closing(sqlite3.connect(DB,timeout=10,isolation_level=None)) as db:
        db.row_factory=sqlite3.Row;db.execute('BEGIN IMMEDIATE')
        try:yield db;db.commit()
        except Exception:db.rollback();raise
def init():
    DB.parent.mkdir(parents=True,exist_ok=True)
    with closing(sqlite3.connect(DB)) as db:
        db.execute('PRAGMA journal_mode=WAL');db.executescript((ROOT/'migrations/001.sql').read_text())
def members(db,cid):return {r['id']:dict(r) for r in db.execute('SELECT id,name,role FROM member WHERE campaign=?',(cid,))}
def read_campaign(db,cid):
    r=db.execute('SELECT * FROM campaign WHERE id=?',(cid,)).fetchone()
    return json.loads(r['state']),r['rev'],r['world']
def save(db,cid,s,rev,world):db.execute('UPDATE campaign SET state=?,rev=?,world=? WHERE id=?',(pack(s),rev,world,cid))
def state_view(db,cid,s,u,rev):
    v=snapshot(s,u);v.update(revision=rev,members=members(db,cid),campaignId=cid);return v
def session(db,cid,user):
    key=secrets.token_urlsafe(32);db.execute('INSERT INTO session VALUES(?,?,?)',(digest(key),cid,user));return key
def actor_access(s,u,id):
    a=s['actors'].get(id);need(not id or a and owned(a,u) and id in snapshot(s,u)['actors'],'Sheet unavailable');return deepcopy(a)
def action_tx(db,cid: str,u: Member,req: Command):
    op=req['type'];command=req['commandId'];need(isinstance(command,str) and 8<=len(command)<=128,'A command ID is required')
    cached=db.execute('SELECT result FROM receipt WHERE campaign=? AND user=? AND command=?',(cid,u['id'],command)).fetchone()
    if cached:return json.loads(cached[0])
    need(not db.execute('SELECT 1 FROM receipt WHERE campaign=? AND command=?',(cid,command)).fetchone(),'Command ID already recorded')
    s,rev,world=read_campaign(db,cid);p=req.get('fields',{})
    need(isinstance(p,dict),'Invalid command fields')
    if op not in IGNORED and op!='reaction':need(req.get('revision')==rev,'Table changed. Review the refreshed state and confirm again.')
    before=deepcopy(s);users=members(db,cid)
    private_note=op=='journal' and not dm(u)
    tracked=op not in IGNORED and not private_note
    if op=='undo':
        master(u);row=db.execute('SELECT before,label FROM undo WHERE campaign=? AND world=?',(cid,world)).fetchone();need(row,'No compatible transaction to undo')
        s=json.loads(zlib.decompress(row[0]));s['targets']=before['targets'];s['notices']=before['notices']
        s['journals']={k:j for k,j in s['journals'].items() if j['owner']=='dm'}|{k:j for k,j in before['journals'].items() if j['owner']!='dm'}
        original={c['id'] for c in s['chat']};s['chat']=before['chat']
        for c in s['chat']:
            if c['id'] not in original and c['kind']=='event':c['reversed']=True
        s['history']=before['history'];db.execute('DELETE FROM undo WHERE campaign=? AND world=?',(cid,world));world-=1
        entry(s,'DM reversed '+row[1]+(' · '+clean(p['reason']) if p.get('reason') else ''),aud=['dm']);result={}
    else:
        result=execute(s,u,op,p,users)
        if tracked:
            # All continuations of one pending action share its pre-action undo boundary.
            if not(before['pending'] and op in ('reaction','approval')):
                world+=1
                db.execute('INSERT OR REPLACE INTO undo VALUES(?,?,?,?)',(cid,world,zlib.compress(pack(before).encode(),5),op))
                db.execute('DELETE FROM undo WHERE campaign=? AND world<?',(cid,world-40))
    validate_refs(db,cid,u,s,before)
    for id,a in s['actors'].items():
        if a!=before['actors'].get(id):a['revision']=1+before['actors'].get(id,{}).get('revision',0)
    if tracked:
        s['history'].append(dict(id=command,label=op,by=u['name'],time=time.time(),reason=clean(p.get('reason',''),500)));s['history']=s['history'][-500:]
    for card in s['chat'][len(before['chat']):]:card['event']=command
    save(db,cid,s,rev+1,world);db.execute('INSERT INTO receipt VALUES(?,?,?,?)',(cid,u['id'],command,pack(result)));return result
def art_urls(obj):
    if isinstance(obj,dict):
        for v in obj.values():yield from art_urls(v)
    elif isinstance(obj,list):
        for v in obj:yield from art_urls(v)
    elif isinstance(obj,str) and re.fullmatch(r'/asset/[a-f0-9]{32}',obj):yield obj
def allowed_art(db,cid,u,s,id):
    row=db.execute('SELECT owner FROM asset WHERE id=? AND campaign=?',(id,cid)).fetchone()
    if not row:return False
    return row[0]==u['id'] or '/asset/'+id in referenced_images(snapshot(s,u))
def referenced_images(view):
    return {v.get(key) for group,key in [('actors','portrait'),('tokens','art'),('scenes','image'),('objects','art'),('journals','image')] for v in view.get(group,{}).values()}
def sign_backup(db,cid,obj):
    row=db.execute('SELECT secret FROM backup_key WHERE campaign=?',(cid,)).fetchone()
    if row:key=row[0]
    else:
        key=secrets.token_bytes(32);db.execute('INSERT INTO backup_key VALUES(?,?)',(cid,key))
    return hmac.new(key,json.dumps(obj,sort_keys=True,separators=(',',':')).encode(),hashlib.sha256).hexdigest()
def validate_refs(db,cid,u,s,before):
    # Check newly attached references in each changed entity against the prior audience.
    for group in ('actors','tokens','objects','scenes','journals'):
        for k,v in s[group].items():
            old=before[group].get(k)
            if old==v:continue
            for url in set(art_urls(v))-set(art_urls(old)):
                if not allowed_art(db,cid,u,before,url[7:]):raise ValueError('Artwork is unavailable')
def expiration(db,cid,s,rev,world):
    p=s.get('pending');pr=p and p.get('prompt')
    if pr and pr['until']<=time.time():
        respond(s,{'id':'dm','role':'dm'},{'prompt':pr['id'],'accept':False},die);save(db,cid,s,rev+1,world);return rev+1
    return rev
class Forbidden(Exception):pass
class Handler(BaseHTTPRequestHandler):
    server_version='518-VTT-Prototype/1'
    def log_message(self,*a):pass
    def reply(self,status,value,ctype='application/json',headers=None):
        body=pack(value).encode() if ctype=='application/json' else value
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' blob: data:; connect-src 'self'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'")
        for k,v in (headers or {}).items():self.send_header(k,v)
        self.end_headers();self.wfile.write(body)
    def identity(self,db):
        ck=SimpleCookie();ck.load(self.headers.get('Cookie',''));token=ck.get('btt_session')
        row=token and db.execute('SELECT m.campaign,m.id,m.role,m.name FROM session s JOIN member m ON m.id=s.user AND m.campaign=s.campaign WHERE s.digest=?',(digest(token.value),)).fetchone()
        if not row:raise Forbidden('Open a table or use your invite link')
        return row['campaign'],{k:row[k] for k in ('id','name','role')}
    def cookie(self,key):
        secure='; Secure' if os.environ.get('BTT_SECURE_COOKIE')=='1' else ''
        return {'Set-Cookie':'btt_session='+key+'; Path=/; HttpOnly; SameSite=Strict; Max-Age=2592000'+secure}
    def do_GET(self):self.guard(False)
    def do_POST(self):self.guard(True)
    def guard(self,post):
        try:self.route(post)
        except Forbidden as ex:self.reply(403,{'error':str(ex)})
        except (KeyError,IndexError,TypeError,AttributeError,AssertionError) as ex:self.reply(400,{'error':'Invalid or unavailable field: '+str(ex)[:160]})
        except (ValueError,OverflowError,RecursionError) as ex:self.reply(409 if 'Table changed' in str(ex) else 400,{'error':str(ex)[:400]})
        except (BrokenPipeError,ConnectionResetError):pass
        except OSError:self.reply(502,{'error':'The image provider or storage service is unavailable'})
        except Exception:
            import traceback;traceback.print_exc();self.reply(500,{'error':'The transaction could not be completed'})
    def route(self,post):
        path=urlsplit(self.path).path
        if not post and not path.startswith(('/api/','/asset/')):
            file=ROOT/'static'/('index.html' if path=='/' else path.lstrip('/'))
            if path=='/attribution':file=ROOT/'data'/'ATTRIBUTION.md'
            else:need(file.resolve().is_relative_to(ROOT/'static'),'Unknown path')
            if not file.is_file():return self.reply(404,{'error':'File unavailable'})
            return self.reply(200,file.read_bytes(),mimetypes.guess_type(file.name)[0] or 'text/plain')
        p={}
        if post:
            origin=self.headers.get('Origin')
            if origin and urlsplit(origin).netloc!=self.headers.get('Host'):raise Forbidden('Origin mismatch')
            need(self.headers.get_content_type()=='application/json','JSON required')
            n=int(self.headers.get('Content-Length','0'));need(0<n<=(24*1024*1024 if path=='/api/import' else 12*1024*1024 if path=='/api/art' else 1200000),'Request exceeds size limit')
            p=json.loads(self.rfile.read(n));need(isinstance(p,dict),'JSON object required')
        if path=='/api/art' and post:
            with transaction() as db:cid,u=self.identity(db)
            throttle(cid+u['id']+'art',25);raw,url,rights=ingest(p);id=uid()
            with transaction() as db:db.execute('INSERT INTO asset VALUES(?,?,?,?,?,?)',(id,cid,u['id'],raw,url,rights))
            return self.reply(200,dict(url='/asset/'+id,original=url,rights=rights))
        with transaction() as db:
            if path in ('/api/start','/api/join') and post:
                throttle(self.client_address[0]+path,30)
                if path=='/api/start':
                    # A fresh browser may create a separate private demo, never join another game.
                    cid=uid();s=initial();db.execute('INSERT INTO campaign(id,state) VALUES(?,?)',(cid,pack(s)));id='dm';role='dm';name='Dungeon Master'
                else:
                    row=db.execute('SELECT * FROM invite WHERE digest=? AND expires>?',(digest(clean(p['invite'],128)),time.time())).fetchone();need(row,'Invite expired or already used')
                    cid=row['campaign'];need(len(members(db,cid))<7,'The table is full');id=uid();role='player';name=clean(p.get('name') or row['name'],60);need(name,'A display name is required')
                    db.execute('DELETE FROM invite WHERE digest=?',(row['digest'],));db.execute('UPDATE campaign SET rev=rev+1 WHERE id=?',(cid,))
                db.execute('INSERT INTO member VALUES(?,?,?,?)',(cid,id,name,role));key=session(db,cid,id);db.commit();return self.reply(200,{'ok':True},headers=self.cookie(key))
            cid,u=self.identity(db);s,rev,world=read_campaign(db,cid);rev=expiration(db,cid,s,rev,world)
            if path=='/api/state' and not post:
                if self.headers.get('If-None-Match')=='"'+str(rev)+'"':return self.reply(304,b'','text/plain')
                return self.reply(200,state_view(db,cid,s,u,rev),headers={'ETag':'"'+str(rev)+'"'})
            if path=='/api/area-preview' and post:
                t=gettoken(s,p['source'],u,True);f=feature(s['actors'][t['actor']],p['feature'])
                need(f.get('area'),'Feature has no area');g=dict(f['area'],caster=t['actor'],x=p['x'],y=p['y'],angle=number(p.get('angle',0),-360,360))
                if g.get('follow') or g['shape']=='source':g.update(x=t['x'],y=t['y'])
                valid_position(s,g);need(math.hypot(g['x']-t['x'],g['y']-t['y'])<=f.get('range',60)+1e-7,'Origin is beyond casting range')
                ids=[v['id'] for v in area_members(s,g) if visible(v,u) and g.get('filter','all') in ('all',v['disposition'])]
                return self.reply(200,dict(ids=ids,revision=rev))
            if path=='/api/catalog' and not post:return self.reply(200,(ROOT/'data/srd51.json').read_bytes(),'application/json; charset=utf-8')
            if path=='/api/invite' and post:
                master(u);need(len(members(db,cid))<7,'The table is full');key=secrets.token_urlsafe(24);db.execute('INSERT INTO invite VALUES(?,?,?,?)',(digest(key),cid,clean(p.get('name','Player'),60),time.time()+86400));db.commit();return self.reply(200,{'invite':key})
            if path=='/api/command' and post:
                throttle(cid+u['id'],300);r=action_tx(db,cid,u,p);db.commit();return self.reply(200,{'result':r})
            if path in ('/api/build-preview','/api/build-options') and post:
                import builder
                old=actor_access(s,u,p.get('actorId'));config=p['config']
                out={'actor':builder.build_actor(config,old)} if path.endswith('preview') else {'choices':builder.choices_for(config)}
                return self.reply(200,out)
            if path.startswith('/asset/') and not post:
                id=path[7:];need(allowed_art(db,cid,u,s,id),'Asset unavailable')
                return self.reply(200,db.execute('SELECT bytes FROM asset WHERE id=? AND campaign=?',(id,cid)).fetchone()[0],'image/webp')
            if path=='/api/export' and not post:
                master(u);obj=deepcopy(s);obj['notices']={};obj['targets']={};obj['journals']={k:j for k,j in obj['journals'].items() if journal_seen(j,u)};obj['chat']=[c for c in obj['chat'] if card_seen(s,c,u)]
                images=[dict(id=r['id'],bytes=base64.b64encode(r['bytes']).decode(),original=r['original'],rights=r['rights']) for r in db.execute('SELECT * FROM asset WHERE campaign=?',(cid,)) if r['owner']==u['id'] or '/asset/'+r['id'] in referenced_images(obj)]
                package=dict(format='briarwatch/1',edition='2014',campaign=cid,state=obj,assets=images);package['signature']=sign_backup(db,cid,package);db.commit();return self.reply(200,package)
            if path=='/api/import' and post:
                master(u);signature=p.pop('signature','');need(hmac.compare_digest(sign_backup(db,cid,p),signature),'Backup signature is invalid');need(p.get('format')=='briarwatch/1' and p.get('campaign')==cid and p.get('edition')=='2014','Restore a 2014 export from this campaign');obj=p['state']
                need(obj['schema']==1 and obj['edition']=='2014' and obj['scene'] in obj['scenes'],'Unsupported campaign schema')
                for a in obj['actors'].values():legal_actor(a)
                for t in obj['tokens'].values():need(t['actor'] in obj['actors'] and t['scene'] in obj['scenes'],'Orphan token')
                hidden=[c for c in s['chat'] if not card_seen(s,c,u)]
                obj['chat']=[c for c in obj['chat'] if card_seen(obj,c,u)]+hidden;obj['chat'].sort(key=lambda c:c['time'])
                obj['journals'].update({k:j for k,j in s['journals'].items() if not journal_seen(j,u)})
                for a in p.get('assets',[]):
                    need(re.fullmatch('[a-f0-9]{32}',a['id']),'Invalid asset ID');raw,_,rights=ingest({'bytes':a['bytes'],'rights':a['rights']})
                    db.execute('INSERT OR IGNORE INTO asset VALUES(?,?,?,?,?,?)',(a['id'],cid,u['id'],raw,clean(a['original'],1000),rights))
                snapshot(obj,u);save(db,cid,obj,rev+1,world+1);db.execute('INSERT INTO undo VALUES(?,?,?,?)',(cid,world+1,zlib.compress(pack(s).encode()),'restore'));db.commit();return self.reply(200,{'ok':True})
            return self.reply(404,{'error':'Unknown endpoint'})
WINDOWS=defaultdict(deque);LOCK=threading.Lock()
def throttle(key,n):
    with LOCK:
        q=WINDOWS[key];now=time.monotonic()
        while q and q[0]<now-60:q.popleft()
        need(len(q)<n,'Please wait before trying again');q.append(now)
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--host',default='127.0.0.1');parser.add_argument('--port',type=int,default=5180);parser.add_argument('--open',action='store_true');parser.add_argument('--strictPort',action='store_true');args=parser.parse_args()
    init();server=ThreadingHTTPServer((args.host,args.port),Handler);url=f'http://{args.host}:{server.server_port}/'
    print('518 VTT Prototype is running at '+url,flush=True)
    if args.open:webbrowser.open(url)
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:server.server_close()
if __name__=='__main__':main()

