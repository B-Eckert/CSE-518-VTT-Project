"""HTTP release scenarios. Each campaign has a DM and two independent cookie jars."""
import base64
import io
import json
import sys
import tempfile
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import build_opener,HTTPCookieProcessor,Request
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import commands
import server
from test_data import fixture
from encounter_fixture import encounter_fixture

class Transactions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();cls.old=server.DB;server.DB=Path(cls.temp.name)/'release.sqlite';server.init()
        cls.http=server.ThreadingHTTPServer(('127.0.0.1',0),server.Handler);cls.thread=threading.Thread(target=cls.http.serve_forever,daemon=True);cls.thread.start();cls.url=f'http://127.0.0.1:{cls.http.server_port}'
    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown();cls.http.server_close();cls.thread.join();server.DB=cls.old;cls.temp.cleanup()
    def setUp(self):
        self.dm,self.p,self.q=(build_opener(HTTPCookieProcessor(CookieJar())) for _ in range(3))
        with patch.object(server,'initial',encounter_fixture):
            self.call(self.dm,'/api/start',{})
        self.players=[]
        for c,n in [(self.p,'Aster'),(self.q,'Moss')]:
            key=self.call(self.dm,'/api/invite',{'name':n})['invite']
            self.call(c,'/api/join',{'invite':key});self.players.append(self.state(c)['user']['id'])
    def call(self,c,path,data=None,raw=False):
        with c.open(Request(self.url+path,data=None if data is None else json.dumps(data).encode(),headers={'Content-Type':'application/json'}),timeout=8) as r:
            return r.read() if raw else json.load(r)
    def state(self,c):return self.call(c,'/api/state')
    def req(self,c,op,fields):return dict(type=op,fields=fields,revision=self.state(c)['revision'],commandId=uuid.uuid4().hex)
    def do(self,c,op,fields):
        return self.call(c,'/api/command',self.req(c,op,fields))['result']
    def actor_token(self,name):
        s=self.state(self.dm);t=next(t for t in s['tokens'].values() if t['label']==name);return s['actors'][t['actor']],t
    def test_A10_A12_concurrent_retries_and_undo(self):
        a,t=self.actor_token('Ilyan Ash');b,target=self.actor_token('Briar Wolf')
        f=dict(id='ray',name='Frost',mode='damage',components=[dict(type='cold',formula='5')],slot=1)
        self.do(self.dm,'actor',dict(id=a['id'],features=[f]));r=self.req(self.dm,'cast',dict(source=t['id'],feature='ray',targets=[target['id']]))
        with ThreadPoolExecutor(2) as pool:results=list(pool.map(lambda _:self.call(self.dm,'/api/command',r),range(2)))
        self.assertEqual(results[0],results[1]);after=self.state(self.dm)
        self.assertEqual(after['actors'][a['id']]['slots']['1'],3);self.assertEqual(after['actors'][b['id']]['hp'],b['hp']-5)
        invalid=dict(r,commandId=uuid.uuid4().hex)
        with self.assertRaises(HTTPError):self.call(self.dm,'/api/command',invalid)
        self.do(self.dm,'undo',dict(reason='Apply a correction'));s=self.state(self.dm)
        self.assertEqual(s['actors'][a['id']]['slots']['1'],4);self.assertEqual(s['actors'][b['id']]['hp'],b['hp']);self.assertTrue(any(c.get('reversed') for c in s['chat']))
        server.init();self.assertEqual(self.state(self.dm)['revision'],s['revision'])
    def test_A17_A28_A29_protected_assets_and_whispers(self):
        a=io.BytesIO();Image.new('RGB',(10,10),'red').save(a,'PNG')
        url=self.call(self.dm,'/api/art',{'bytes':base64.b64encode(a.getvalue()).decode(),'rights':'Original fixture'})['url']
        for c in (self.p,self.q):
            with self.assertRaises(HTTPError):self.call(c,url,raw=True)
        j=self.do(self.dm,'journal',dict(title='Map',image=url,audience=[self.players[0]]))['id']
        self.assertTrue(self.call(self.p,url,raw=True).startswith(b'RIFF'))
        with self.assertRaises(HTTPError):self.call(self.q,url,raw=True)
        self.do(self.dm,'journal',dict(id=j,audience=[]))
        with self.assertRaises(HTTPError):self.call(self.p,url,raw=True)
        self.do(self.p,'chat',dict(text='Private correspondence',audience=[self.players[1]]))
        self.assertNotIn('Private correspondence',json.dumps(self.state(self.dm)));self.assertIn('Private correspondence',json.dumps(self.state(self.q)))
        self.assertNotIn('Private correspondence',json.dumps(self.call(self.dm,'/api/export')))
        self.do(self.p,'roll',dict(formula='2d20kh1',label='Secret check',audience='self'))
        self.assertNotIn('Secret check',json.dumps(self.state(self.q)))
    def test_A25_A26_retry_trigger_and_restore_ledger(self):
        a,t=self.actor_token('Ilyan Ash');b,other=self.actor_token('Briar Wolf');self.do(self.dm,'move',dict(id=other['id'],x=40,y=55))
        self.do(self.dm,'cast',dict(source=t['id'],feature='ember',x=60,y=55));req=self.req(self.dm,'move',dict(id=other['id'],x=80,y=55))
        with patch.object(server,'execute',side_effect=lambda s,u,op,p,m:commands.execute(s,u,op,p,m,lambda n:min(3,n))):
            self.call(self.dm,'/api/command',req);self.call(self.dm,'/api/command',req)
        after=self.state(self.dm);self.assertEqual(after['actors'][b['id']]['hp'],b['hp']-6);self.assertEqual(after['actors'][a['id']]['slots']['1'],3)
        self.do(self.dm,'undo',{'reason':'Restore crossing'});self.assertEqual(self.state(self.dm)['actors'][b['id']]['hp'],b['hp'])
        self.do(self.dm,'move',dict(id=other['id'],x=80,y=55));self.assertLess(self.state(self.dm)['actors'][b['id']]['hp'],b['hp'])
    def test_A30_campaign_playthrough(self):
        build=self.do(self.p,'build',dict(config=fixture(level=1,race='human')))['id']
        token=self.do(self.dm,'place',dict(actor=build,x=80,y=52))['id']
        mage,mt=self.actor_token('Ilyan Ash');guard,gt=self.actor_token('Ruin Sentinel')
        self.do(self.dm,'actor',dict(id=mage['id'],owner=self.players[0]))
        self.do(self.dm,'encounter',dict(action='create',ids=[token,gt['id'],mt['id']]))
        self.do(self.dm,'encounter',dict(action='edit',ids=[token],score=99))
        self.do(self.dm,'encounter',dict(action='begin'));self.do(self.p,'target',dict(ids=[gt['id']]))
        self.do(self.p,'cast',dict(source=mt['id'],feature='ember',x=gt['x'],y=gt['y']))
        self.do(self.dm,'move',dict(id=token,x=gt['x'],y=gt['y']))
        sword=next(f for f in self.state(self.p)['actors'][build]['features'] if f['mode']=='attack')
        with patch.object(server,'execute',side_effect=lambda s,u,op,p,m:commands.execute(s,u,op,p,m,lambda n:min(n,16))):
            self.do(self.p,'cast',dict(source=token,feature=sword['id'],targets=[gt['id']]))
            pr=self.state(self.dm)['prompt'];self.assertIsNotNone(pr);self.do(self.dm,'reaction',dict(prompt=pr['id'],accept=True))
        self.do(self.dm,'hud',dict(id=token,hp=0));self.do(self.p,'death',dict(id=token))
        self.do(self.p,'chat',dict(text='The path is clear.'));self.do(self.dm,'push',dict(id='fieldnotes'))
        self.assertEqual(self.state(self.q)['notice'],'fieldnotes')
        backup=self.call(self.dm,'/api/export');self.do(self.dm,'hud',dict(id=token,temp=9));self.do(self.dm,'undo',dict(reason='Remove temporary HP'))
        self.call(self.dm,'/api/import',backup);s=self.state(self.dm)
        self.assertEqual(s['actors'][build]['hp'],backup['state']['actors'][build]['hp']);self.assertEqual(s['enc'],self.state(self.dm)['enc']);self.assertEqual(len(s['areas']),1)
        self.assertTrue(any('death save' in c['text'] for c in s['chat']));self.assertTrue(any(c['text']=='The path is clear.' for c in self.state(self.q)['chat']))

    def test_A09_area_preview_hides_secret_membership(self):
        mage,source=self.actor_token('Ilyan Ash');guard,target=self.actor_token('Ruin Sentinel')
        self.do(self.dm,'actor',dict(id=mage['id'],owner=self.players[0]))
        self.do(self.dm,'token',dict(id=target['id'],layer='GM'))
        req=dict(source=source['id'],feature='burst',x=target['x'],y=target['y'])
        dm=self.call(self.dm,'/api/area-preview',req)
        p=self.call(self.p,'/api/area-preview',req)
        self.assertIn(target['id'],dm['ids']);self.assertNotIn(target['id'],p['ids'])
        self.assertEqual(self.state(self.dm)['actors'][guard['id']]['hp'],guard['hp'])

    def test_A24_timeout_continuation_is_persisted_once(self):
        a,t=self.actor_token('Mara Voss');b,target=self.actor_token('Ruin Sentinel')
        f=next(f for f in a['features'] if f['mode']=='attack')
        with patch.object(server,'execute',side_effect=lambda s,u,op,p,m:commands.execute(s,u,op,p,m,lambda n:min(16,n))):
            self.do(self.dm,'cast',dict(source=t['id'],feature=f['id'],targets=[target['id']]))
        pr=self.state(self.dm)['prompt'];self.assertIsNotNone(pr)
        cid=self.state(self.dm)['campaignId']
        with server.transaction() as db:
            s,rev,world=server.read_campaign(db,cid);s['pending']['prompt']['until']=0;server.save(db,cid,s,rev,world)
        with patch.object(server,'die',side_effect=lambda n:min(4,n)):
            a=self.state(self.dm);bstate=self.state(self.dm);self.assertIsNone(a['prompt'])
            self.assertEqual(a['actors'][b['id']]['hp'],bstate['actors'][b['id']]['hp']);self.assertLess(a['actors'][b['id']]['hp'],b['hp'])
        with self.assertRaises(HTTPError):self.do(self.dm,'reaction',dict(prompt=pr['id'],accept=True))

    def test_A17_mocked_single_image_page_protocol(self):
        from unittest.mock import MagicMock
        from assets import remote
        img=io.BytesIO();Image.new('RGB',(8,8),'green').save(img,'PNG')
        conn=MagicMock();resp=conn.getresponse.return_value;resp.status=200
        resp.getheader.side_effect=lambda k,d=None:{'Content-Length':str(len(img.getvalue())),'Content-Type':'image/png'}.get(k,d)
        resp.read1.side_effect=[img.getvalue(),b'']
        records=[(2,1,6,'',('8.8.8.8',443))]
        with patch('assets.socket.getaddrinfo',return_value=records),patch('assets.socket.create_connection'),patch('assets.ssl.create_default_context'),patch('assets.http.client.HTTPSConnection',return_value=conn):
            self.assertEqual(remote('https://imgur.com/AbCd123'),img.getvalue())
        self.assertEqual(conn.request.call_args.args[:2],('GET','/AbCd123.png'))

    def test_passive_stats_and_resource_rest(self):
        a,t=self.actor_token('Mara Voss')
        f=dict(id='guarding',name='Guarding',mode='manual',uses=0,maxUses=2,recharge='short',modifiers=[dict(kind='acBonus',value=2,scope='self',duration='while equipped')])
        self.do(self.dm,'actor',dict(id=a['id'],features=[f]))
        self.assertEqual(self.state(self.dm)['actors'][a['id']]['effectiveAC'],a['ac']+2)
        self.do(self.dm,'rest',dict(id=a['id'],duration='short'))
        self.assertEqual(self.state(self.dm)['actors'][a['id']]['features'][0]['uses'],2)
