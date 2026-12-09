"""Campaign commands run against an isolated snapshot within one database transaction."""
import math
import time
from copy import deepcopy
from rules import *
from seed import uid,actor,token,weapon

def clean(v,n=200):
    need(isinstance(v,str) and len(v)<=n,'Text exceeds its limit');return v.strip()
def choice(v,opts):
    need(v in opts,'Unsupported choice');return v
def dm(u):return u['role']=='dm'
def master(u):need(dm(u),'Dungeon Master permission required')
def owned(a,u):return dm(u) or a.get('owner')==u['id']
def visible(t,u):return dm(u) or (t.get('visible',True) and t.get('layer')!='GM')
def active(s,t):return t.get('scene')==s['scene']
def gettoken(s,id,u,control=False):
    t=s['tokens'].get(id);need(t and active(s,t) and visible(t,u),'Token unavailable on this scene')
    if control:need(owned(s['actors'][t['actor']],u),'Token control required')
    return t
def entry(s,text,rolls=None,*,aud='all',refs=(),by='Table',kind='event'):
    s['chat'].append(dict(id=uid(),time=time.time(),by=by,text=text,rolls=rolls or [],aud=aud,refs=list(refs),kind=kind))
def sanitize_image(v):
    import re
    need(v=='' or bool(re.fullmatch(r'/art/(fighter|mage|scout|bandit|goblin|wolf|briarwatch|supply-crate|watchtower-survey)\.webp|/asset/[a-f0-9]{32}',v)),'Use a validated image asset');return v
def component(f):
    for p in f.get('components',[]):
        clean(p['type'],40);roll(p['formula'],validate=True)
def validate_feature(f):
    clean(f['id'],120);clean(f['name'],160);choice(f.get('mode','manual'),('manual','attack','save','heal','utility','reaction','damage'))
    need(len(f.get('components',[]))<=16,'Too many damage components');component(f)
    for k,lo,hi in [('dc',0,100),('bonus',-50,100),('range',0,100000),('slot',0,9),('uses',0,9999),('amount',-100,100)]:
        if f.get(k) is not None:
            number(f[k],lo,hi)
            if k!='range':need(type(f[k])==int,'Feature modifiers and costs must be whole numbers')
    if f.get('mode')=='save':choice(f.get('save'),ABILITIES)
    if f.get('save'):choice(f['save'],ABILITIES)
    if f.get('success'):choice(f['success'],('half','zero'))
    if f.get('area'):validate_area(f['area'])
    for m in f.get('modifiers',[]):
        clean(m['kind'],80);clean(m['scope'],80);clean(m['duration'],80)
        if m['kind'] in ('acBonus','acOverride'):number(m['value'],-50,100)
        else:clean(m['value'],100)
    if f.get('targetCount') is not None:number(f['targetCount'],1,200)
    if f.get('maxUses') is not None:number(f['maxUses'],0,9999)
    if f.get('recharge'):choice(f['recharge'],('manual','short','long'))
    if f.get('effect'):choice(f['effect'],('manual','ac','save'))
    if f.get('window'):choice(f['window'],('before','hit','save','after','move','manual'))
def validate_area(g):
    choice(g['shape'],('circle','sphere','cone','cube','square','line','cylinder','source'))
    for k in ('radius','length','width','height','distance'):
        if k in g:number(g[k],0.1,2000)
    for v in g.get('triggers',[]):choice(v,('placement','entry','exit','start','end','distance'))
    if g.get('frequency'):choice(g['frequency'],('event','turn','round','entry','distance'))
    if g.get('duration') is not None:number(g['duration'],0,100000)
    if 'policies' in g:
        need(isinstance(g['policies'],dict) and len(g['policies'])<=6,'Invalid trigger policies')
        for event,policy in g['policies'].items():
            choice(event,('placement','entry','exit','distance','start','end'))
            need(isinstance(policy,dict) and set(policy)<={'feature','frequency','filter'},'Unsupported trigger setting')
            if 'feature' in policy:
                effect=policy['feature'];need('area' not in effect,'A trigger cannot create a nested area');validate_feature(effect)
            if 'frequency' in policy:choice(policy['frequency'],('event','turn','round','entry','distance'))
            if 'filter' in policy:choice(policy['filter'],('all','hostile','friendly','neutral'))
def legal_actor(a):
    clean(a['name'],160);need(a['name'],'Name is required');choice(a['kind'],('pc','npc'))
    number(a['maxHp'],1,100000);number(a['hp'],0,a['maxHp']);number(a['temp'],0,100000);number(a['ac'],0,100)
    number(a.get('level',1),1,20);sanitize_image(a.get('portrait',''))
    for k in ABILITIES:
        number(a['abilities'][k],1,50);need(type(a['abilities'][k])==int,'Ability scores must be integers')
    for k in ('hp','maxHp','temp','ac','level','initiative','spellDC'):
        if k in a:need(type(a[k])==int,'Statistics must be whole numbers')
    for k in ('conditions','resist','immune','vulnerable','conditionImmune','saveProfs'):
        if k in a:need(isinstance(a[k],list) and all(isinstance(v,str) and len(v)<=100 for v in a[k]),'Invalid list of conditions, proficiencies or defenses')
    for k in ('concentration','defeated','dead','stable','deathSaves'):
        if k in a:need(type(a[k])==bool,'Invalid status value')
    for k,maximum in [('success',3),('fail',3),('exhaustion',6)]:
        if k in a:number(a[k],0,maximum)
    if a.get('castingAbility'):choice(a['castingAbility'],ABILITIES)
    for v in a.get('saves',{}).values():number(v,-50,100)
    for k in a.get('saveProfs',[]):choice(k,ABILITIES)
    for k,v in a.get('slots',{}).items():number(int(k),1,9);number(v,0,100)
    need(len(a.get('features',[]))<=1000,'Too many features')
    ids=set()
    for f in a.get('features',[]):
        validate_feature(f);need(f['id'] not in ids,'Duplicate feature');ids.add(f['id'])
def valid_position(s,t):
    sc=s['scenes'][s['scene']];number(t['x'],0,sc['width']);number(t['y'],0,sc['height'])
def area_members(s,g):
    sc=s['scenes'][s['scene']]
    return [t for t in s['tokens'].values() if active(s,t) and overlaps(g,t,sc['grid'],sc['policy']) and (g.get('includeSource',True) or t['actor']!=g.get('caster'))]
def feature(a,id):
    f=next((f for f in a['features'] if f['id']==id),None);need(f,'Feature unavailable');return f
def eligible(a,f):
    return f.get('uses',1)>0 and (not f.get('slot') or a.get('slots',{}).get(str(f['slot']),0)>0)
def pay(a,f):
    need(eligible(a,f),'Insufficient uses or spell slots')
    if 'uses' in f:f['uses']-=1
    if f.get('slot'):a['slots'][str(f['slot'])]-=1
def spell_dc(a):return a.get('spellDC',8+prof(a)+mod(a,a.get('castingAbility','int')))
def dice_parts(f,rng,crit=False):
    rr=[dict(roll(p['formula'],rng,crit),label=p['type']) for p in f.get('components',[])]
    return rr,[(r['label'],r['total']) for r in rr]
def save_adv(a,f,adv):
    return int(max(-1,min(1,adv+a.get('saveAdvantages',{}).get(f.get('save','dex'),0))))
def process(s,p,rng):
    """Resume at the saved stage. Rolled values and paid resources survive reconnect."""
    if p.get('turnAdvance'):
        advance(s,p.get('queue',[]),rng);return
    a=s['actors'][p['actor']];f=p['feature']
    while p['index']<len(p['targets']):
        t=s['tokens'][p['targets'][p['index']]];b=s['actors'][t['actor']];refs=[p['source'],t['id']]
        stage=p['stage'];mode=f['mode']
        window={'before':'before','hit':'hit','save':'save','after':'after','move':'move','manual':'manual'}.get(stage)
        if window:
            for rf in b['features']:
                if rf.get('mode')!='reaction' or rf.get('window')!=window or not eligible(b,rf) or b.get('reactionUsed') or rf['id'] in p['offered']:continue
                p['offered'].append(rf['id']);p['prompt']=dict(id=uid(),actor=b['id'],feature=rf['id'],name=rf['name'],owner=b.get('owner'),until=time.time()+s['settings']['timeout'],target=t['id'],window=window)
                s['pending']=p;return
        if stage=='before':
            if mode=='attack':
                adv=p['adv']
                cond=effective_flags(a,'conditions')
                neg=adv<0 or any(c in cond for c in ['poisoned','blinded','restrained','prone'])
                pos=adv>0 or any(c in effective_flags(b,'conditions') for c in ['restrained','blinded','unconscious','paralyzed','stunned'])
                r,n=d20(f.get('bonus',prof(a)+mod(a,'str')),int(pos)-int(neg),rng);p.update(attack=r,nat=n)
                p['stage']='hit' if hits(n,r['total'],effective_ac(b)+p['acBonus']) else 'apply'
            elif mode=='save':
                r,n=d20(save_mod(b,f['save']),save_adv(b,f,0),rng);p.update(saveRoll=r,stage='save')
            else:p['stage']='apply'
        elif stage in ('save','hit'):p['stage']='apply'
        elif stage=='apply':
            prior_hp=b['hp'];prior_temp=b.get('temp',0)
            rolls=[];scale=1;crit=False;details=''
            if mode=='attack':
                r=p['attack'];crit=p['nat']==20;hit=hits(p['nat'],r['total'],effective_ac(b)+p['acBonus'])
                rolls.append(dict(r,label='Attack'));details='Critical hit' if crit else 'Hit' if hit else 'Miss'
                if not hit:scale=0
            if mode=='save':
                r=p['saveRoll'];dc=f.get('dc',spell_dc(a));passed=r['total']+p['saveBonus']>=dc
                scale=(0.5 if f.get('success')=='half' else 0) if passed else 1
                rolls.append(dict(r,label=f['save'].upper()+' save'));details=f'{"Saved" if passed else "Failed save"} vs DC {dc}'
                flag=f.get('successCondition' if passed else 'failCondition')
                if flag:condition(b,flag,True)
            if mode=='attack' and scale and f.get('onHit'):condition(b,f['onHit'],True)
            amount=0
            if scale and mode not in ('manual','utility','reaction'):
                if mode=='attack':rr,pp=dice_parts(f,rng,crit)
                else:
                    if 'base' not in p:p['base']=dice_parts(f,rng)
                    rr,pp=p['base']
                rolls.extend(rr)
                amount=sum(max(0,n) for _,n in pp) if mode=='heal' else damage_amount(b,pp,scale)
                if mode=='heal':heal(b,amount)
                else:harm(b,amount,crit)
            result='healing' if mode=='heal' else 'damage'
            entry(s,f"{a['name']} · {f['name']} → {b['name']}. {details}"+(f' · {amount} {result}' if mode not in ('utility','manual','reaction') else ' · manual adjudication'),rolls,refs=refs,aud=p.get('aud','all'))
            if (prior_hp,prior_temp)!=(b['hp'],b.get('temp',0)):
                s['chat'][-1]['delta']=dict(actor=b['id'],token=t['id'],hp=[prior_hp,b['hp']],temp=[prior_temp,b.get('temp',0)])
            if amount and b.get('concentration'):entry(s,'Concentration check required',refs=refs)
            p['stage']='after' if amount else 'done'
        elif stage in ('after','manual','move'):p['stage']='done'
        else:
            p.update(index=p['index']+1,stage='before',offered=[],acBonus=0,saveBonus=0)
    s['pending']=None
    if p.get('queue'):
        nxt,*rest=p['queue'];nxt['queue']=rest;process(s,nxt,rng)
def action(t,f,targets,adv=0):
    return dict(source=t['id'],actor=t['actor'],feature=deepcopy(f),targets=targets,index=0,stage='before',offered=[],acBonus=0,saveBonus=0,adv=adv)
def run_queue(s,jobs,rng):
    if jobs:
        first,*tail=jobs;first['queue']=tail;process(s,first,rng)
def trigger(s,g,t,event,jobs,dist=0):
    if event not in g.get('triggers',[]):return
    cfg=g.get('policies',{}).get(event,{});freq=cfg.get('frequency',g.get('frequency','event'))
    f=cfg.get('feature',g['feature']);a=s['actors'][t['actor']]
    if cfg.get('filter',g.get('filter','all')) not in ('all',t['disposition']):return
    if not g.get('includeSource',True) and a['id']==g['caster']:return
    prefix=a['id']+('' if g.get('shared',True) else ':'+event);ledger=g.setdefault('ledger',{})
    enc=s['enc'];stamp=str(enc['serial'] if freq=='turn' else enc['round']) if freq in ('turn','round') else None
    if freq=='entry':stamp='visit'+str(g.setdefault('visits',{}).get(a['id'],0))
    if stamp is not None and ledger.get(prefix)==stamp:return
    times=1
    if event=='distance':
        step=g.get('distance',5);acc=g.setdefault('accum',{});val=acc.get(a['id'],0)+dist;times=int(val/step);acc[a['id']]=val%step
        need(times<=100,'Movement crosses too many damage intervals')
    if times and stamp is not None:ledger[prefix]=stamp;times=1
    src=s['tokens'].get(g['source'])
    if src:
        for _ in range(times):jobs.append(dict(action(src,f,[t['id']]),aud=['dm'] if g.get('hidden') else 'all'))
def moved(s,t,old,jobs,forced=False):
    sc=s['scenes'][s['scene']]
    for g in s['areas'].values():
        if not active(s,g):continue
        if g.get('follow') and t['id']==g['source']:g.update(x=t['x'],y=t['y']);continue
        if forced and not g.get('forced'):continue
        before=overlaps(g,old,sc['grid'],sc['policy']);after=overlaps(g,t,sc['grid'],sc['policy'])
        length=sweep(g,old,t,sc['grid'],sc['policy'])
        if not before and (after or length>1e-7):
            visits=g.setdefault('visits',{});visits[t['actor']]=1+visits.get(t['actor'],0);trigger(s,g,t,'entry',jobs)
        if length:trigger(s,g,t,'distance',jobs,length)
        if not after and (before or length>1e-7):trigger(s,g,t,'exit',jobs)
def begin_turn(s,jobs,rng):
    e=s['enc'];t=s['tokens'][e['order'][e['turn']]['token']];a=s['actors'][t['actor']];a['reactionUsed']=False
    entry(s,f"Round {e['round']} · {a['name']} begins their turn",refs=[t['id']])
    if a['hp']==0 and not a.get('dead') and not a.get('stable') and (a['kind']=='pc' or a.get('deathSaves')):
        r=roll('1d20',rng);death(a,r['total']);entry(s,a['name']+' · death save',[r],refs=[t['id']])
    for g in s['areas'].values():
        if active(s,g) and t in area_members(s,g):trigger(s,g,t,'start',jobs)
def advance(s,remaining,rng):
    e=s['enc'];jobs=[]
    while True:
        e['turn']=(e['turn']+1)%len(e['order'])
        if e['turn']==0:
            e['round']+=1;entry(s,f"Round {e['round']} begins")
            s['areas']={k:g for k,g in s['areas'].items() if not(active(s,g) and g.get('duration') and e['round']-g['created']>=g['duration']*(10 if g.get('unit')=='minutes' else 1))}
        if not e['order'][e['turn']]['inactive']:break
    e['serial']+=1;begin_turn(s,jobs,rng);run_queue(s,jobs+remaining,rng)
def respond(s,u,p,rng):
    a=s['pending'];need(a and a.get('prompt',{}).get('id')==p.get('prompt'),'Prompt is no longer active');pr=a.pop('prompt')
    need(dm(u) or pr.get('owner')==u['id'],'Reaction is private')
    if p.get('extend'):
        master(u);pr['until']=time.time()+s['settings']['timeout'];a['prompt']=pr;return
    if p.get('accept') and pr['until']>time.time():
        b=s['actors'][pr['actor']];f=feature(b,pr['feature']);need(not b.get('reactionUsed'),'Reaction already spent');pay(b,f);b['reactionUsed']=True
        if f.get('effect')=='ac':a['acBonus']+=f.get('amount',0)
        if f.get('effect')=='save':a['saveBonus']+=f.get('amount',0)
        entry(s,f"{b['name']} used {f['name']}",refs=[pr['target']])
    process(s,a,rng)

