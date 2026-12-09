from uuid import uuid4
def uid():return uuid4().hex
def weapon(name='Longsword',formula='1d8+3',bonus=5,typ='slashing'):
    return dict(id=uid(),name=name,mode='attack',bonus=bonus,components=[dict(type=typ,formula=formula)],range=5)
def actor(name,kind='pc',hp=22,ac=15,art='fighter',**kw):
    obj=dict(id=uid(),name=name,kind=kind,hp=hp,maxHp=hp,temp=0,ac=ac,level=3,abilities=dict(str=15,dex=14,con=14,int=10,wis=12,cha=10),portrait='/art/'+art+'.webp',conditions=[],markers=[],features=[weapon()],slots={},saveProfs=[],notes='',owner='',revision=0)
    obj.update(kw);return obj
def token(a,x,y,**kw):
    t=dict(id=uid(),actor=a['id'],scene='ruins',x=x,y=y,size=1,rotation=0,layer='Token',visible=True,hpBar='owner',markers=[],disposition='friendly' if a['kind']=='pc' else 'hostile',label=a['name'],art=a.get('portrait',''),locked=False);t.update(kw);return t
def initial():
    scene=dict(id='ruins',name='Briarwatch Ruins',region='The Thornwood',image='/art/briarwatch.webp',width=150,height=100,grid=5,snap=True,showGrid=True,policy='overlap')
    return dict(schema=1,edition='2014',name='The Thornwood',scene='ruins',scenes={'ruins':scene},actors={},tokens={},objects={'crate':dict(id='crate',name='Supply crate',scene='ruins',x=103,y=34,width=6,height=6,angle=15,z=0,layer='Map',locked=False,visible=True,art='/art/supply-crate.webp')},areas={},targets={},enc=dict(status='ready',order=[],turn=0,round=1,serial=0),pending=None,chat=[],journals={'fieldnotes':dict(id='fieldnotes',title='Notes from Briarwatch',text='## The old crossing\nThe northern watchtower fell silent three nights ago. A trail of scorched leaves leads through the collapsed western arch.\n\n- A bronze key lies near the arch.\n- The spring beneath the tower still runs clear.',owner='dm',audience='all',image='/art/watchtower-survey.webp',revision=1)},notices={},history=[],settings=dict(approval=False,timeout=30),elapsed=0)

