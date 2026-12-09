from engine import *
from seed import initial
import re

def journal_seen(j,u):
    return j['owner']==u['id'] or j['audience']=='all' or isinstance(j['audience'],list) and u['id'] in j['audience']
def card_seen(s,c,u):
    return (c['aud']=='all' or u['id'] in c['aud']) and (dm(u) or all(t in s['tokens'] and visible(s['tokens'][t],u) for t in c.get('refs',[])))
def visible_card(s,c,u):
    card={k:v for k,v in c.items() if k not in ('refs','aud','delta','cost')};card['private']=c['aud']!='all'
    delta=c.get('delta')
    if delta:
        actor=s['actors'].get(delta['actor']);token=s['tokens'].get(delta['token'])
        if dm(u) or actor and owned(actor,u) or token and token['hpBar']=='all':card['delta']={k:v for k,v in delta.items() if k in ('hp','temp')}
    cost=c.get('cost')
    if cost and (dm(u) or owned(s['actors'].get(cost['actor'],{}),u)):card['cost']=cost['changes']
    return card
def snapshot(s,u):
    sc=s['scene'];ts={k:deepcopy(t) for k,t in s['tokens'].items() if active(s,t) and visible(t,u)};aa={}
    for k,a in s['actors'].items():
        refs=[t for t in ts.values() if t['actor']==k]
        if dm(u) or owned(a,u) and (refs or not any(t['actor']==k and (not t['visible'] or t['layer']=='GM') for t in s['tokens'].values())):aa[k]=deepcopy(a)
        elif refs:
            aa[k]={key:a[key] for key in ('id','name','kind','portrait','role') if key in a}
            if any(t['hpBar']=='all' for t in refs):aa[k].update(hp=a['hp'],maxHp=a['maxHp'])
    for a in aa.values():
        if 'ac' in a:a['effectiveAC']=effective_ac(a);a['effectiveConditions']=sorted(effective_flags(a,'conditions'))
    enc=deepcopy(s['enc']);cur=enc['order'][enc['turn']]['token'] if enc['order'] else None
    enc['order']=[x for x in enc['order'] if x['token'] in ts];enc['current']=cur if cur in ts else None
    enc['turn']=next((i for i,v in enumerate(enc['order']) if v['token']==cur),-1)
    if not dm(u):enc.pop('serial',None)
    areas={k:{key:val for key,val in g.items() if key not in ('ledger','accum','visits','feature','policies')} for k,g in s['areas'].items() if active(s,g) and (dm(u) or not g.get('hidden') and g['source'] in ts)}
    pending=s.get('pending');pr=pending and pending.get('prompt')
    prompt=pr if pr and (dm(u) or (pr.get('owner')==u['id'] and pr['target'] in ts)) else None
    approval=pending and pending.get('approval') and dm(u)
    return dict(name=s['name'],edition=s['edition'],user=u,scene=sc,scenes=s['scenes'] if dm(u) else {sc:s['scenes'][sc]},actors=aa,tokens=ts,objects={k:o for k,o in s['objects'].items() if active(s,o) and visible(o,u)},areas=areas,enc=enc,targets=[k for k in s['targets'].get(u['id']+sc,[]) if k in ts],chat=[visible_card(s,c,u) for c in s['chat'] if card_seen(s,c,u)][-600:],journals={k:j for k,j in s['journals'].items() if journal_seen(j,u)},notice=s['notices'].get(u['id']) if journal_seen(s['journals'].get(s['notices'].get(u['id']),{'owner':'','audience':[]}),u) else None,prompt=prompt,approval=bool(approval),settings=s['settings'] if dm(u) else {},history=s['history'][-70:] if dm(u) else [])
def patch(d,p,keys):
    for k in keys:
        if k in p:d[k]=deepcopy(p[k])
def aud(v,members,u):
    if v=='all':return 'all'
    if v=='self':return [u['id']]
    if v=='gm':return list({'dm',u['id']})
    need(isinstance(v,list) and all(i in members for i in v),'Unknown recipient')
    return list(set(v+[u['id']]))
def msg(p):
    v=clean(p,8000);need(v and not re.search(r'<\s*/?\s*[a-z!]',v,re.I),'Enter plain text or safe Markdown');return v
def execute(s,u,op,p,members,rng=die):
    scene=s['scenes'][s['scene']];jobs=[];e=s['enc'];result={}
    if 'actorRevision' in p:
        aid=p.get('actorId') or p.get('id') or s['tokens'].get(p.get('source'),{}).get('actor')
        need(s['actors'].get(aid,{}).get('revision')==p['actorRevision'],'Sheet changed. Reopen it before confirming.')
    waiting=s['pending']
    if waiting and op not in ('reaction','approval','chat','roll','target','push','notice','moderate'):raise ValueError('Resolve the pending action first')
    if op=='target':
        ids=list(dict.fromkeys(p['ids']));[gettoken(s,k,u) for k in ids];s['targets'][u['id']+s['scene']]=ids
    elif op=='check':
        a=s['actors'][p['actor']];need(owned(a,u) and a['id'] in snapshot(s,u)['actors'],'Sheet unavailable')
        kind=choice(p['kind'],('ability','save','skill'));key=clean(p['key'],60)
        if kind=='skill':
            need(key in a.get('skills',{}),'Skill unavailable');bonus=a['skills'][key]
        else:
            choice(key,ABILITIES);bonus=save_mod(a,key) if kind=='save' else mod(a,key)
        number(bonus,-100,200);r,_=d20(int(bonus),choice(p.get('adv',0),(-1,0,1)),rng)
        refs=[t['id'] for t in s['tokens'].values() if active(s,t) and t['actor']==a['id']]
        audience=aud(p.get('audience','self'),members,u)
        if not refs and a['kind']=='npc':audience=['dm']
        entry(s,a['name']+' · '+key.upper()+' '+kind,[r],by=u['name'],aud=audience,refs=refs,kind='roll');result['roll']=r
    elif op in ('chat','roll'):
        text=clean(p.get('text',''),8000);v=aud(p.get('audience','all'),members,u)
        if op=='roll' or text.startswith('/roll '):
            r=roll(p.get('formula',text[6:]),rng);result['roll']=r;entry(s,clean(p.get('label','Dice roll'),160) or 'Dice roll',[r],aud=v,by=u['name'],kind='roll')
        else:entry(s,msg(text),aud=v,by=u['name'],kind='message')
    elif op=='moderate':
        master(u);c=next((c for c in s['chat'] if c['id']==p['id'] and card_seen(s,c,u)),None);need(c and c['kind']=='message','Message unavailable');c.update(text='Message removed by the DM',kind='moderated')
    elif op=='scene':
        master(u);id=p.get('id') or uid()
        if id not in s['scenes']:s['scenes'][id]=dict(scene,id=id,name='New scene',image='')
        sc=s['scenes'][id];patch(sc,p,['name','region','image','width','height','grid','snap','showGrid','policy'])
        clean(sc['name'],160);sanitize_image(sc['image']);number(sc['width'],5,5000);number(sc['height'],5,5000);number(sc['grid'],0.5,100);choice(sc['policy'],('overlap','center'))
        if s['scene']!=id:
            scene['encounter']=deepcopy(e);s['scene']=id;s['enc']=sc.pop('encounter',dict(status='ready',order=[],turn=0,round=1,serial=0))
    elif op in ('actor','build','catalogImport'):
        id=p.get('actorId') or p.get('id');old=s['actors'].get(id);need(not id or old,'Actor is unavailable')
        if old:need(owned(old,u) and id in snapshot(s,u)['actors'],'Sheet permission required')
        if op=='catalogImport':
            from builder import import_record
            a={**actor('Record'),**(old or {}),**import_record(p['recordId'],deepcopy(old))}
        elif op=='build':
            from builder import build_actor
            a=build_actor(p['config'],deepcopy(old));a={**actor('Character'),**(old or {}),**a}
        else:
            a=deepcopy(old) if old else actor('New character',p.get('kind','pc'))
            patch(a,p,['name','role','kind','level','race','subrace','background','subclass','alignment','abilities','ac','hp','maxHp','temp','features','conditions','slots','resources','saveProfs','saves','resist','immune','vulnerable','conditionImmune','initiative','notes','portrait','details','speed','castingAbility','spellDC','inventory','proficiencies','skills','deathSaves','reactionUsed','concentration','exhaustion','success','fail','stable','dead','defeated','languages','multiclass','hitDice','senses','currency','spellAttack'])
        a['id']=old['id'] if old else uid();a['owner']=(old or {}).get('owner',u['id'])
        if dm(u) and 'owner' in p:a['owner']=choice(p['owner'],list(members)+[''])
        if a['kind']=='npc' and not old:master(u);a['template']=True
        if old and not dm(u):need(a['kind']==old['kind'],'Actor type is DM controlled')
        if old and old['hp']>0 and a['hp']==0:
            a['hp']=1;prior_temp=a['temp'];a['temp']=0;harm(a,1);a['temp']=prior_temp
        if a['hp']>0 and old and old['hp']==0:heal(a,0)
        legal_actor(a);s['actors'][a['id']]=a;result['id']=a['id']
    elif op=='rest':
        a=s['actors'][p['id']];need(owned(a,u) and a['id'] in snapshot(s,u)['actors'],'Sheet permission required');duration=choice(p['duration'],('short','long'))
        for f in a['features']:
            if f.get('recharge')==duration or duration=='long' and f.get('recharge')=='short':
                if 'maxUses' in f:f['uses']=f['maxUses']
        if duration=='long':
            for level,total in a.get('buildConfig',{}).get('slotMax',{}).items():a['slots'][level]=total
        entry(s,a['name']+' · '+duration+' rest resources restored',aud=['dm',u['id']])
    elif op=='cloneActor':
        master(u);a=deepcopy(s['actors'][p['id']]);a.update(id=uid(),name=a['name']+' copy',template=a['kind']=='npc');s['actors'][a['id']]=a;result['id']=a['id']
    elif op in ('place','duplicate'):
        master(u)
        if op=='duplicate':
            src=gettoken(s,p['id'],u);a=s['actors'][src['actor']];new=deepcopy(src);new.update(id=uid(),x=min(scene['width'],src['x']+scene['grid']))
        else:
            a=s['actors'][p['actor']];new=token(a,p['x'],p['y'],scene=s['scene'],layer=choice(p.get('layer','Token'),('Token','GM')))
        if a['kind']=='npc':
            a=deepcopy(a);a.update(id=uid(),template=False,templateId=a.get('templateId',a['id']));s['actors'][a['id']]=a;new['actor']=a['id']
        valid_position(s,new);s['tokens'][new['id']]=new;result['id']=new['id']
    elif op in ('move','token','deleteToken','hud'):
        ids=p.get('ids',[p.get('id')]);need(0<len(ids)<=200,'Select tokens')
        for id in ids:
            t=gettoken(s,id,u,True);a=s['actors'][t['actor']]
            if op=='move':
                need(not t['locked'],'Token is locked');old=dict(t);dx=p.get('dx',0);dy=p.get('dy',0);t.update(x=p.get('x',t['x']+dx),y=p.get('y',t['y']+dy));valid_position(s,t);moved(s,t,old,jobs,p.get('forced',False))
                for other in s['tokens'].values():
                    if not active(s,other) or other['actor']==a['id']:continue
                    b=s['actors'][other['actor']]
                    if any(f.get('window')=='move' and eligible(b,f) for f in b['features']) and math.dist((old['x'],old['y']),(other['x'],other['y']))<=scene['grid']*1.5<math.dist((t['x'],t['y']),(other['x'],other['y'])) and not p.get('forced'):
                        j=action(t,{'name':'Movement','mode':'utility'},[other['id']]);j['stage']='move';jobs.append(j)
            elif op=='deleteToken':
                master(u);e['order']=[v for v in e['order'] if v['token']!=id];e['turn']=min(e['turn'],max(0,len(e['order'])-1));s['tokens'].pop(id)
                s['areas']={k:g for k,g in s['areas'].items() if g['source']!=id}
            elif op=='token':
                master(u);patch(t,p,['label','art','size','rotation','layer','visible','hpBar','disposition','locked','actor','markers'])
                need(t['actor'] in s['actors'],'Actor unavailable');choice(t['layer'],('Token','GM'));choice(t['hpBar'],('owner','all','none'));number(t['size'],0.1,20);number(t['rotation'],-360,360);sanitize_image(t['art'])
                choice(t['disposition'],('friendly','neutral','hostile'));clean(t['label'],160)
                if 'owner' in p:s['actors'][t['actor']]['owner']=choice(p['owner'],list(members)+[''])
            else:
                if 'condition' in p:condition(a,choice(p['condition'],CONDITIONS),p['condition'] not in a.get('conditions',[]))
                if 'marker' in p:
                    m=clean(p['marker'],36);t['markers']=list(set(t['markers'])^{m})
                prior_hp=a['hp']
                patch(a,p,['hp','temp','exhaustion','concentration','defeated','stable','dead']);number(a['hp'],0,a['maxHp']);number(a['temp'],0,99999)
                if prior_hp and not a['hp']:
                    a['hp']=1;prior_temp=a['temp'];a['temp']=0;harm(a,1);a['temp']=prior_temp
                if a['hp']>0:heal(a,0)
                if p.get('stable'):need(a['hp']==0 and not a.get('dead'),'Only a living creature at zero HP can stabilize');a.update(success=0,fail=0)
                if p.get('endConcentration'):a['concentration']=False;s['areas']={k:g for k,g in s['areas'].items() if not(g['caster']==a['id'] and g.get('concentration'))}
                if 'visible' in p:master(u);t['visible']=bool(p['visible'])
                entry(s,a['name']+' · status updated',refs=[id])
            if op=='deleteToken' or not visible(t,{'role':'player'}):
                for key,values in s['targets'].items():
                    if id in values:values.remove(id)
    elif op=='object':
        master(u);id=p.get('id') or uid();o=s['objects'].get(id,dict(id=id,name='Terrain',scene=s['scene'],x=20,y=20,width=10,height=10,angle=0,z=0,layer='Map',locked=False,visible=True,art=''))
        need(active(s,o),'Wrong scene')
        if p.get('delete'):s['objects'].pop(id)
        else:
            if p.get('duplicate'):o=deepcopy(o);id=uid();o.update(id=id,name=o['name']+' copy')
            need(not o['locked'] or p.get('locked')==False or not any(k in p for k in ('x','y','width','height','angle')),'Object is locked')
            patch(o,p,['name','x','y','width','height','angle','z','layer','locked','visible','art']);valid_position(s,o);number(o['width'],0.1,2000);number(o['height'],0.1,2000);number(o['z'],-10000,10000);choice(o['layer'],('Map','GM'));sanitize_image(o['art']);s['objects'][id]=o;result['id']=id
    elif op=='cast':
        t=gettoken(s,p['source'],u,True);a=s['actors'][t['actor']];f=feature(a,p['feature']);need(f['mode']!='reaction','Use a reaction window')
        g=None;ids=list(dict.fromkeys(p.get('targets',[])));[gettoken(s,k,u) for k in ids]
        if f.get('area'):
            g=deepcopy(f['area']);g.update(id=uid(),source=t['id'],caster=a['id'],scene=s['scene'],feature=deepcopy(f),name=f['name'],x=p['x'],y=p['y'],angle=p.get('angle',0),created=e['round'],born=s['elapsed'])
            if g.get('follow') or g['shape']=='source':g.update(x=t['x'],y=t['y'])
            valid_position(s,g);number(g['angle'],-360,360);need(math.hypot(g['x']-t['x'],g['y']-t['y'])<=f.get('range',60)+1e-7,'Origin is beyond casting range')
            ids=[tok['id'] for tok in area_members(s,g) if g.get('filter','all') in ('all',tok['disposition'])]
            if p.get('exclude') or p.get('include'):
                master(u);[gettoken(s,k,u) for k in p.get('include',[])];ids=list(dict.fromkeys([k for k in ids if k not in p.get('exclude',[])]+p.get('include',[])))
                entry(s,'DM adjusted area membership',aud=['dm'])
            
        else:
            need(ids or f['mode'] in ('manual','utility'),'Select a target or use a manual dice roll');need(len(ids)<=1 or f.get('multi') or f['mode']=='save','Choose one target');ids=ids or [t['id']]
        if f.get('targetCount') and not g:need(len(ids)<=f['targetCount'],'Too many targets for this feature')
        actors=[s['tokens'][k]['actor'] for k in ids];need(len(actors)==len(set(actors)),'Choose one representation of each linked actor')
        need(eligible(a,f),'Insufficient uses or spell slots')
        if s['settings']['approval']:
            s['pending']={'approval':True,'intent':deepcopy(p),'user':dict(u)}
            return result
        if g and g.get('persistent'):s['areas'][g['id']]=g
        previous_slots=deepcopy(a.get('slots',{}));previous_uses=f.get('uses')
        pay(a,f);entry(s,a['name']+' uses '+f['name'],refs=[t['id']])
        changes={}
        if f.get('slot'):
            key=str(f['slot']);changes['Level '+key+' slots']=[previous_slots[key],a['slots'][key]]
        if previous_uses is not None:changes['Feature uses']=[previous_uses,f['uses']]
        if changes:s['chat'][-1]['cost']={'actor':a['id'],'changes':changes}
        if g and g.get('persistent'):
            if g.get('concentration'):a['concentration']=True
            for id in ids:trigger(s,g,s['tokens'][id],'placement',jobs)
        else:jobs.append(action(t,f,ids,choice(p.get('adv',0),(-1,0,1))))

    elif op=='approval':
        master(u);need(waiting and waiting.get('approval'),'No action awaits approval');s['pending']=None
        if p.get('accept'):
            s['settings']['approval']=False
            try:execute(s,waiting['user'],'cast',waiting['intent'],members,rng)
            finally:s['settings']['approval']=True
    elif op=='reaction':respond(s,u,p,rng)
    elif op=='manualReaction':
        master(u);t=gettoken(s,p['id'],u);j=action(t,{'mode':'utility','name':'Manual reaction'},[t['id']]);j['stage']='manual';jobs=[j]
    elif op=='area':
        g=s['areas'][p['id']];need(active(s,g),'Wrong scene');need(dm(u) or owned(s['actors'][g['caster']],u) and g.get('reposition') and not g.get('hidden'),'Area control required')
        if p.get('remove'):del s['areas'][g['id']]
        elif p.get('resolve'):
            master(u);ids={t['actor']:t['id'] for t in area_members(s,g)};jobs=[action(s['tokens'][g['source']],g['feature'],list(ids.values()))]
        else:
            before={t['id'] for t in area_members(s,g)};patch(g,p,['x','y','angle','radius','length','width']);valid_position(s,g);validate_area(g)
            if g.get('templateTriggers'):
                after={t['id'] for t in area_members(s,g)}
                for id in sorted(before^after):trigger(s,g,s['tokens'][id],'entry' if id in after else 'exit',jobs)
    elif op=='time':
        master(u);s['elapsed']+=number(p['minutes'],0,100000);s['areas']={k:g for k,g in s['areas'].items() if not(g.get('duration') and s['elapsed']-g['born']>=g['duration']*(1 if g.get('unit')=='minutes' else .1))}
    elif op=='encounter':
        actionName=p['action'];current=e['order'][e['turn']]['token'] if e['order'] else None
        if actionName=='request':
            gettoken(s,current,u,True);entry(s,u['name']+' requests end of turn',refs=[current]);return {}
        master(u)
        if actionName in ('create','add','roll','edit','remove'):
            ids=p.get('ids',[v['token'] for v in e['order']]);[gettoken(s,i,u) for i in ids]
            if actionName=='create':e.update(order=[],round=1,turn=0,status='ready')
            if actionName=='remove':e['order']=[v for v in e['order'] if v['token'] not in ids]
            else:
                for id in dict.fromkeys(ids):
                    a=s['actors'][s['tokens'][id]['actor']];v=next((v for v in e['order'] if v['token']==id),None)
                    if not v:v=dict(token=id,score=0,inactive=False,tie=0);e['order'].append(v)
                    if actionName!='edit':
                        r=roll('1d20'+format(a.get('initiative',mod(a,'dex')),'+d'),rng);v['score']=r['total'];entry(s,a['name']+' · initiative',[r],refs=[id])
                    else:patch(v,p,['score','inactive','tie']);number(v['score'],-100,200)
                e['order'].sort(key=lambda v:(-v['score'],v.get('tie',0)))
            e['turn']=next((i for i,v in enumerate(e['order']) if v['token']==current),0)
            if not e['order']:e['status']='ready'
        elif actionName=='begin':
            need(e['order'] and e['status'] in ('ready','ended'),'Encounter cannot start');e.update(status='running',turn=0,round=1,serial=e['serial']+1);begin_turn(s,jobs,rng)
        elif actionName=='next':
            need(e['status']=='running' and any(not v['inactive'] for v in e['order']),'Encounter requires active combatants')
            old=s['tokens'][current]
            for g in s['areas'].values():
                if active(s,g) and old in area_members(s,g):trigger(s,g,old,'end',jobs)
            jobs.append({'turnAdvance':True})
        elif actionName=='pause':e['status']=choice('paused' if e['status']=='running' else 'running',('paused','running'))
        elif actionName=='end':e['status']='ended'
        else:raise ValueError('Unknown encounter action')
    elif op=='death':
        t=gettoken(s,p['id'],u,True);a=s['actors'][t['actor']];r=roll('1d20',rng);death(a,r['total']);entry(s,a['name']+' · death save',[r],refs=[t['id']])
    elif op=='journal':
        id=p.get('id') or uid();j=s['journals'].get(id,dict(id=id,owner=u['id'],title='Untitled',text='',image='',audience=[],revision=0))
        need(j['owner']==u['id'],'Journal is private or read-only')
        if p.get('delete'):s['journals'].pop(id)
        else:
            if p.get('duplicate'):id=uid();j=deepcopy(j);j.update(id=id,title=j['title']+' copy',audience=[])
            if 'title' in p:j['title']=clean(p['title'],180)
            if 'text' in p:j['text']=msg(p['text']) if p['text'] else ''
            if 'audience' in p:
                if dm(u):j['audience']=aud(p['audience'],members,u)
                else:need(p['audience'] in ([],[u['id']]),'Player notes are private')
            if 'image' in p:j['image']=sanitize_image(p['image'])
            j['revision']+=1;s['journals'][id]=j;result['id']=id
    elif op=='push':
        master(u);j=s['journals'][p['id']];need(j['owner']==u['id'],'Entry unavailable')
        for m in members.values():
            if m['id']!=u['id'] and journal_seen(j,m):s['notices'][m['id']]=j['id']
    elif op=='notice':s['notices'].pop(u['id'],None)
    elif op=='settings':
        master(u);patch(s['settings'],p,['approval','timeout']);number(s['settings']['timeout'],5,300)
    else:raise ValueError('Unknown command')
    run_queue(s,jobs,rng)
    return result

