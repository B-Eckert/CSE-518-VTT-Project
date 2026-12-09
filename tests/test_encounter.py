"""Acceptance fixtures for authoritative commands, exact dice, and planar triggers."""
import base64
import io
import json
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PIL import Image
from assets import ingest,remote
from commands import execute,snapshot
from engine import action,process,respond
from rules import *
from seed import weapon
from encounter_fixture import encounter_fixture
DM=dict(id='dm',name='DM',role='dm');P=dict(id='p',name='A',role='player');Q=dict(id='q',name='B',role='player')
MEM={u['id']:u for u in [DM,P,Q]}
def fixed(*seq):
    it=iter(seq)
    def draw(s):
        n=next(it);assert 1<=n<=s,(n,s);return n
    return draw

class Encounter(unittest.TestCase):
    def setUp(self):
        self.s=encounter_fixture();self.m,self.mage,self.rogue,self.guard,self.wolf=self.s['tokens'].values()
        self.a=self.s['actors'][self.m['actor']];self.b=self.s['actors'][self.guard['actor']]
        self.a['owner']='p';self.b['features']=[];self.a['features']=[dict(weapon('Blade','1d8+3',5),id='blade')]
    def command(self,op,fields,u=DM,rng=die):return execute(self.s,u,op,fields,MEM,rng)
    def attack(self,*dice,**kwargs):
        self.command('cast',dict(source=self.m['id'],feature='blade',targets=[self.guard['id']],**kwargs),rng=fixed(*dice))
    def test_A01_A03_token_transform_and_actor_linkage(self):
        old_hp=self.b['hp'];id=self.command('duplicate',{'id':self.guard['id']})['id'];clone=self.s['tokens'][id]
        self.assertNotEqual(clone['actor'],self.guard['actor']);self.command('hud',{'id':id,'hp':1});self.assertEqual(self.b['hp'],old_hp)
        pc=self.command('duplicate',{'id':self.m['id']})['id'];self.assertEqual(self.s['tokens'][pc]['actor'],self.a['id'])
        self.command('move',{'ids':[pc,self.m['id']],'dx':2,'dy':-2},P)
        self.command('token',{'id':pc,'rotation':25,'size':1.5});self.command('deleteToken',{'id':pc});self.assertIn(self.a['id'],self.s['actors'])
    def test_A02_targets_scoped_by_user_and_scene(self):
        ids=[self.guard['id'],self.wolf['id']];self.command('target',{'ids':ids},P)
        self.assertEqual(snapshot(self.s,P)['targets'],ids);self.assertEqual(snapshot(self.s,Q)['targets'],[])
        self.command('token',{'id':ids[0],'visible':False});self.assertEqual(snapshot(self.s,P)['targets'],ids[1:])
        self.command('scene',{'name':'Cellar'});self.assertEqual(snapshot(self.s,P)['targets'],[])
    def test_A04_hit_miss_and_critical(self):
        for n,dmg,dice in [(10,7,[4]),(9,0,[]),(1,0,[]),(20,11,[4,4])]:
            with self.subTest(n=n):
                self.b['hp']=30;self.attack(n,*dice);self.assertEqual(self.b['hp'],30-dmg)
    def test_A05_typed_damage_temp_hp(self):
        a=dict(self.a,hp=20,temp=3,resist=['fire','fire']);harm(a,damage_amount(a,[('fire',11)]));self.assertEqual((a['hp'],a['temp']),(18,0))
    def test_A06_A07_independent_saves_shared_damage(self):
        ids=[self.guard['id'],self.wolf['id']];w=self.s['actors'][self.wolf['actor']];w.update(hp=30,maxHp=30)
        f=dict(id='blast',name='Trial',mode='save',save='dex',dc=15,success='half',components=[dict(type='fire',formula='3d8')],failCondition='prone')
        self.a['features']=[f];self.b['saves']={'dex':0};w['saves']={'dex':0};self.command('cast',dict(source=self.m['id'],feature='blast',targets=ids),rng=fixed(15,7,7,7,14))
        self.assertEqual((self.b['hp'],w['hp']),(20,9));self.assertIn('prone',w['conditions'])
        f.update(success='zero',dc=25);self.b['immune']=['fire'];self.command('cast',dict(source=self.m['id'],feature='blast',targets=[ids[0]]),rng=fixed(20,7,7,7));self.assertEqual(self.b['hp'],20);self.assertIn('prone',self.b['conditions'])
        f.update(dc=2,components=[]);self.command('cast',dict(source=self.m['id'],feature='blast',targets=[ids[0]]),rng=fixed(7));self.assertEqual(self.b['hp'],20)
    def test_A08_A09_area_overlap_tangent_rotations(self):
        g=dict(shape='circle',radius=20,x=0,y=0)
        for x,size,result in [(10,1,True),(30,1,False),(24,2,True),(25,2,False)]:
            self.assertEqual(overlaps(g,dict(x=x,y=0,size=size)),result)
        for shape in ['line','cone','cube']:
            g=dict(shape=shape,x=0,y=0,length=20,width=4,angle=90)
            self.assertTrue(overlaps(g,dict(x=0,y=15,size=1)));self.assertFalse(overlaps(g,dict(x=15,y=0,size=1)))
        self.assertTrue(overlaps(dict(shape='circle',x=0,y=0,radius=5),dict(x=8,y=0,size=1),10))
    def test_A11_A12_permissions_and_cast_preconditions(self):
        for op,p in [('token',{'id':self.m['id'],'visible':False}),('move',{'id':self.wolf['id'],'dx':1}),('actor',{'id':self.b['id'],'hp':2}),('object',{'name':'GM prop'})]:
            with self.assertRaises(ValueError):self.command(op,p,Q)
        for ids in [[],['missing'],[self.guard['id'],self.wolf['id']]]:
            with self.assertRaises(ValueError):self.command('cast',dict(source=self.m['id'],feature='blade',targets=ids))
        self.a['features'][0]['slot']=1;self.a['slots']={'1':0}
        with self.assertRaises(ValueError):self.attack(15,4)
    def test_A16_configurable_spell_settings(self):
        f=dict(id='spell',name='Icefire',mode='save',save='dex',dc=15,success='half',components=[dict(type='fire',formula='2d6'),dict(type='cold',formula='1d4')],range=60,area=dict(shape='circle',radius=10))
        self.command('actor',{'id':self.a['id'],'features':[f]});self.guard.update(x=75,y=68);self.b['saves']={'dex':0}
        self.command('cast',dict(source=self.m['id'],feature='spell',x=75,y=68),rng=fixed(14,3,3,4));self.assertEqual(self.b['hp'],20)
        f['area']=dict(shape='cone',length=10);f['success']='zero';self.command('actor',{'id':self.a['id'],'features':[f]})
        self.command('cast',dict(source=self.m['id'],feature='spell',x=73,y=68),rng=fixed(15));self.assertEqual(self.b['hp'],20)
    def test_A17_decode_and_imgur_transport_contract(self):
        for fmt in ('PNG','JPEG','WEBP'):
            output=io.BytesIO();Image.new('RGB',(16,12)).save(output,fmt);raw=output.getvalue()
            asset,_,_=ingest({'bytes':base64.b64encode(raw).decode()});self.assertEqual(Image.open(io.BytesIO(asset)).size,(16,12))
        with patch('assets.remote',return_value=raw) as fetch:
            _,url,_=ingest({'url':'https://i.imgur.com/AbCd123.png'});fetch.assert_called_with(url)
        for url in ['https://imgur.com/a/collection','http://imgur.com/abcde','https://example.org/tile.png']:
            with self.assertRaises(ValueError):remote(url)
        for raw in [b'not raster',b'x'*(8*1024*1024+1)]:
            with self.assertRaises(ValueError):ingest({'bytes':base64.b64encode(raw).decode()})
    def test_A19_A20_hud_layers_and_gm_privacy(self):
        self.command('hud',{'id':self.m['id'],'condition':'prone','hp':11},P);self.assertIn('prone',snapshot(self.s,P)['actors'][self.a['id']]['conditions'])
        self.assertNotIn('hp',snapshot(self.s,Q)['actors'][self.a['id']]);self.command('object',{'id':'crate','locked':True,'layer':'GM','z':3})
        self.assertNotIn('crate',snapshot(self.s,Q)['objects'])
        with self.assertRaises(ValueError):self.command('object',{'id':'crate','x':24})
        self.command('object',{'id':'crate','locked':False,'layer':'Map','x':23,'angle':17});self.assertEqual(snapshot(self.s,Q)['objects']['crate']['angle'],17)
        self.command('token',{'id':self.guard['id'],'layer':'GM'});data=snapshot(self.s,Q)
        self.assertNotIn(self.guard['id'],json.dumps(data));self.assertNotIn(self.b['id'],data['actors'])
        self.command('token',{'id':self.guard['id'],'layer':'Token'});self.assertIn(self.guard['id'],snapshot(self.s,Q)['tokens'])
    def test_A21_initiative_order_and_round(self):
        ids=[self.m['id'],self.mage['id']];self.command('encounter',dict(action='create',ids=ids),rng=fixed(10,14))
        self.command('encounter',dict(action='edit',ids=[ids[0]],score=20,tie=0));self.command('encounter',dict(action='begin'));e=self.s['enc'];self.assertEqual(e['order'][e['turn']]['token'],ids[0])
        self.command('encounter',dict(action='next'));self.command('encounter',dict(action='next'));self.assertEqual((e['turn'],e['round'],e['serial']),(0,2,3))
        self.command('encounter',dict(action='add',ids=[self.wolf['id']]),rng=fixed(8));self.assertEqual(len(e['order']),3)
    def test_A22_death_and_healing(self):
        for rolls,expected in [([10,10,10],{'stable':True,'success':0}),([9,1],{'dead':True}),([20],{'hp':1,'fail':0})]:
            a=dict(hp=0,maxHp=10,kind='pc',conditions=['unconscious'])
            for n in rolls:death(a,n)
            for k,v in expected.items():self.assertEqual(a[k],v)
        a=dict(hp=0,maxHp=10,kind='pc',stable=True,temp=2);harm(a,4,True);self.assertFalse(a['stable']);self.assertEqual(a['fail'],2)
        heal(a,2);self.assertEqual(a['fail'],0);harm(a,12);self.assertTrue(a['dead'])
        n=dict(kind='npc',hp=10,maxHp=10);harm(n,10);self.assertTrue(n['defeated'])
    def test_A23_A24_reaction_rechecks_and_timeout(self):
        self.b['features']=[dict(id='shield',name='Shield',mode='reaction',window='hit',effect='ac',amount=5,uses=2)]
        self.attack(10);p=self.s['pending']['prompt'];self.assertEqual(self.b['hp'],30);self.assertEqual(snapshot(self.s,DM)['prompt']['id'],p['id']);self.assertIsNone(snapshot(self.s,P)['prompt'])
        self.command('reaction',{'prompt':p['id'],'accept':True},rng=fixed());self.assertEqual(self.b['hp'],30);self.assertEqual(self.b['features'][0]['uses'],1)
        with self.assertRaises(ValueError):self.command('reaction',{'prompt':p['id'],'accept':True})
        self.b['reactionUsed']=False;self.attack(10);pr=self.s['pending']['prompt'];pr['until']=0;self.command('reaction',{'prompt':pr['id'],'accept':True},rng=fixed(4))
        self.assertEqual(self.b['hp'],23);self.assertEqual(self.b['features'][0]['uses'],1)
    def persistent(self,**g):
        area=dict(shape='circle',radius=5,persistent=True,triggers=['entry','start'],frequency='turn',duration=3,shared=True);area.update(g)
        self.a['slots']={'1':2};self.a['features']=[dict(id='aura',name='Trial area',mode='damage',components=[dict(type='fire',formula='1')],area=area,range=100,slot=1)]
        self.command('cast',dict(source=self.m['id'],feature='aura',x=60,y=40));return next(iter(self.s['areas'].values()))
    def test_A25_swept_entry_turn_shared_cap(self):
        self.guard.update(x=40,y=40);g=self.persistent();self.assertEqual(self.b['hp'],30)
        self.command('move',dict(id=self.guard['id'],x=80,y=40));self.assertEqual(self.b['hp'],29)
        self.command('move',dict(id=self.guard['id'],x=60,y=40));self.assertEqual(self.b['hp'],29)
        self.command('area',dict(id=g['id'],x=65,y=40));self.assertEqual(self.b['hp'],29);self.assertEqual(self.a['slots']['1'],1)
    def test_A26_distance_follow_and_expiry(self):
        self.guard.update(x=40,y=40);g=self.persistent(triggers=['distance'],frequency='distance',distance=5)
        self.command('move',dict(id=self.guard['id'],x=80,y=40));self.assertEqual(self.b['hp'],27);self.assertEqual(self.a['slots']['1'],1)
        g['follow']=True;self.command('move',dict(id=self.m['id'],x=65,y=55));self.assertEqual((g['x'],g['y']),(65,55))
        self.command('time',{'minutes':1});self.assertFalse(self.s['areas'])
    def test_A27_A28_dice_whispers_and_visibility(self):
        self.command('chat',dict(text='/roll 2d6+3',audience=[Q['id']]),P,rng=fixed(2,5));self.assertEqual(self.s['chat'][-1]['rolls'][0]['total'],10)
        self.assertEqual(snapshot(self.s,DM)['chat'],[]);self.assertTrue(snapshot(self.s,Q)['chat'][-1]['private'])
        self.assertEqual(roll('2d20kh1-(1d4+2)',fixed(4,16,2))['total'],12)
        for expr in ('1000d20','x()','3d4kh8','(4+','2*4'):
            with self.assertRaises(ValueError):roll(expr)
        with self.assertRaises(ValueError):self.command('chat',{'text':'<script>bad</script>'},Q)
    def test_A29_personal_notes_and_handout(self):
        id=self.command('journal',dict(title='Secret map',text='## West',audience=[P['id']]))['id'];self.command('push',{'id':id})
        self.assertIn(id,snapshot(self.s,P)['journals']);self.assertEqual(snapshot(self.s,P)['notice'],id);self.assertNotIn(id,snapshot(self.s,Q)['journals'])
        self.command('journal',dict(id=id,audience=[]));self.assertNotIn(id,snapshot(self.s,P)['journals'])
        own=self.command('journal',dict(title='Diary'),Q)['id'];self.assertNotIn(own,snapshot(self.s,DM)['journals'])
    def test_approval_preserves_resources_until_accepted(self):
        self.a['features'][0]['uses']=1;self.s['settings']['approval']=True
        self.attack();self.assertEqual(self.a['features'][0]['uses'],1);self.command('approval',{'accept':False})
        self.assertEqual(self.b['hp'],30);self.attack();self.command('approval',{'accept':True},rng=fixed(10,3))
        self.assertEqual(self.a['features'][0]['uses'],0);self.assertEqual(self.b['hp'],24)
