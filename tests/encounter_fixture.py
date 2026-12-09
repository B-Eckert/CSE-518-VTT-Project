"""Populated encounter used only by combat regression tests."""
from copy import deepcopy
from seed import actor, token, uid, weapon, initial

def encounter_fixture():
    state=initial()
    a=actor('Mara Voss',art='fighter',role='Human fighter',ac=17,hp=28)
    from builder import build_actor
    import json
    from pathlib import Path
    a.update(build_actor(json.loads((Path(__file__).with_name('demo-fighter.json')).read_text())))
    a['features'].sort(key=lambda f:f['mode']=='manual')
    b=actor('Ilyan Ash',art='mage',role='High elf wizard',hp=18,ac=13,slots={'1':4,'2':2})
    c=actor('Wren Vale',art='scout',role='Halfling scout',hp=21)
    d=actor('Ruin Sentinel','npc',30,15,'bandit',role='Watchtower guardian')
    e=actor('Briar Wolf','npc',15,13,'wolf',role='Woodland beast')
    b['features']=[dict(id='ember',name='Ember Circle',description='Original encounter spell. A ring of embers flares as creatures enter or begin their turn inside.',mode='save',save='dex',dc=13,success='half',range=60,slot=1,components=[dict(formula='2d6',type='fire')],area=dict(shape='circle',radius=10,length=15,width=5,height=10,persistent=True,triggers=['entry','start'],frequency='turn',shared=True,duration=3)),dict(id='burst',name='Cinder Burst',mode='save',dc=13,save='dex',success='half',range=60,components=[dict(type='fire',formula='2d6')],area=dict(shape='circle',radius=10)),weapon('Staff','1d6',2,'bludgeoning')]
    d['features'].append(dict(id='ward',name='Sentinel Ward',mode='reaction',window='hit',effect='ac',amount=3,uses=1,maxUses=1,description='Original reaction. Gain +3 AC against the triggering hit.'))
    e['features']=[weapon('Bite','2d4+2',4,'piercing')]
    actors=[a,b,c,d,e];tokens=[token(x,*pos) for x,pos in zip(actors,[(52.5,72.5),(67.5,82.5),(42.5,62.5),(94.5,54.5),(79.5,39.5)])]
    templates={}
    for source in (d,e):
        copy=deepcopy(source);copy.update(id=uid(),template=True);templates[copy['id']]=copy;source['templateId']=copy['id']
    order=[dict(token=t['id'],score=v,inactive=False) for t,v in zip(tokens,[18,16,12,10,7])]
    state['actors']={**templates,**{a['id']:a for a in actors}}
    state['tokens']={t['id']:t for t in tokens}
    state['enc']['order']=order
    return state
