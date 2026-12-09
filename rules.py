"""Pure 2014 combat math and planar geometry. Coordinates and distances use feet."""
import math
import re
import secrets
from domain import RollCard

ABILITIES = ('str','dex','con','int','wis','cha')
CONDITIONS = ('blinded','charmed','deafened','frightened','grappled','incapacitated','invisible','paralyzed','petrified','poisoned','prone','restrained','stunned','unconscious')
def need(value,message):
    if not value: raise ValueError(message)
def number(value,lo,hi):
    need(type(value) in (int,float) and math.isfinite(value) and lo<=value<=hi, f'Expected a number between {lo} and {hi}')
    return value
def die(sides):
    return 1+secrets.randbelow(sides)
def roll(formula,rng=die,crit=False,validate=False) -> RollCard:
    expr=str(formula).lower().replace(' ','')
    need(0<len(expr)<=120,'Formula must contain 1–120 characters')
    tokens=re.findall(r'\d*d\d+(?:k[hl]\d+)?|\d+|[()+-]',expr)
    need(''.join(tokens)==expr,'Unsupported formula')
    pos=0; count=0; parts=[]
    def atom():
        nonlocal pos,count
        need(pos<len(tokens),'Incomplete formula')
        t=tokens[pos];pos+=1
        if t in ('+','-'): return atom()*(1 if t=='+' else -1)
        if t=='(':
            value=sequence()
            need(pos<len(tokens) and tokens[pos]==')','Missing closing parenthesis')
            pos+=1;return value
        m=re.fullmatch(r'(\d*)d(\d+)(?:k([hl])(\d+))?',t)
        if m:
            n=int(m[1] or 1)*(2 if crit else 1); sides=int(m[2]);count+=n
            keep=int(m[4])*(2 if crit else 1) if m[4] else n
            need(0<n<=100 and count<=200 and 2<=sides<=1000 and 1<=keep<=n,'Dice limit exceeded')
            vals=[1 if validate else rng(sides) for _ in range(n)]
            used=sorted(vals,reverse=m[3]=='h')[:keep] if m[3] else vals
            parts.append(dict(term=t,dice=vals,kept=used));return sum(used)
        need(t.isdigit() and len(t)<=6,'Expected dice or a bounded number')
        return int(t)
    def sequence():
        nonlocal pos
        result=atom()
        while pos<len(tokens) and tokens[pos] in ('+','-'):
            sign=tokens[pos];pos+=1;v=atom();result+=v if sign=='+' else -v
        return result
    total=sequence();need(pos==len(tokens),'Unexpected formula term')
    return dict(formula=expr,parts=parts,total=total,critical=crit)
def mod(a,k):return (a.get('abilities',{}).get(k,10)-10)//2
def prof(a):return 2+(max(1,a.get('level',1))-1)//4
def passive(a,kind):
    return [m for f in a.get('features',[]) for m in f.get('modifiers',[]) if m.get('kind')==kind and m.get('scope')=='self' and m.get('duration')=='while equipped' and m.get('enabled',True)]
def effective_ac(a):
    overrides=passive(a,'acOverride')
    return (overrides[-1]['value'] if overrides else a['ac'])+sum(m['value'] for m in passive(a,'acBonus'))
def effective_flags(a,key):
    return set(a.get(key,[]))|{m['value'] for m in passive(a,key)}
def save_mod(a,k):
    return a.get('saves',{}).get(k,mod(a,k)+(prof(a) if k in effective_flags(a,'saveProfs') else 0))
def d20(bonus,adv,rng=die):
    f={1:'2d20kh1',-1:'2d20kl1',0:'1d20'}[int(adv)]
    r=roll(f+f'{bonus:+d}',rng);return r,r['parts'][0]['kept'][0]
def hits(n,total,ac):return n==20 or (n!=1 and total>=ac)
def damage_amount(a,parts,scale=1):
    values={}
    for typ,value in parts:values[typ]=values.get(typ,0)+max(0,value)
    total=0
    for typ,v in values.items():
        v=math.floor(v*scale)
        if typ in effective_flags(a,'immune'):v=0
        if typ in effective_flags(a,'resist'):v//=2
        if typ in effective_flags(a,'vulnerable'):v*=2
        total+=v
    return total
def condition(a,key,enabled):
    flags=set(a.get('conditions',[]))
    if enabled and key in effective_flags(a,'conditionImmune'):return
    if enabled:flags.add(key)
    else:flags.discard(key)
    a['conditions']=sorted(flags)
def heal(a,n):
    if a.get('dead'):return
    a['hp']=min(a['maxHp'],a['hp']+max(0,n))
    if a['hp']>0:
        a.update(success=0,fail=0,stable=False,defeated=False);condition(a,'unconscious',False)
def harm(a,n,critical=False):
    before=a['hp'];absorbed=min(a.get('temp',0),n);a['temp']=a.get('temp',0)-absorbed
    n-=absorbed
    if n<=0 or a.get('dead'):return
    a['hp']=max(0,before-n)
    if a['hp']>0:return
    if a.get('kind')=='npc' and not a.get('deathSaves'):a['defeated']=True;return
    condition(a,'unconscious',True);a['stable']=False
    if n-before>=a['maxHp']:a['dead']=True
    elif before==0:
        a['fail']=min(3,a.get('fail',0)+(2 if critical else 1))
        if a['fail']==3:a['dead']=True
def death(a,n):
    need(a['hp']==0 and not a.get('dead') and not a.get('stable') and (a['kind']=='pc' or a.get('deathSaves')),'Actor is ineligible for a death save')
    if n==20:heal(a,1);return
    k='success' if n>=10 else 'fail';a[k]=min(3,a.get(k,0)+(2 if n==1 else 1))
    if a.get('success',0)>=3:a.update(stable=True,success=0,fail=0)
    if a.get('fail',0)>=3:a['dead']=True

def polygon(g):
    length=g.get('length',10);w=g.get('width',5)
    if g['shape']=='cone':points=[(0,0),(length,-length/2),(length,length/2)]
    else:
        if g['shape'] in ('cube','square'):w=length
        points=[(0,-w/2),(length,-w/2),(length,w/2),(0,w/2)]
    a=math.radians(g.get('angle',0));c=math.cos(a);s=math.sin(a)
    return [(g['x']+x*c-y*s,g['y']+x*s+y*c) for x,y in points]
def footprint(t,grid=5):
    r=t.get('size',1)*grid/2;x=t['x'];y=t['y']
    return [(x-r,y-r),(x+r,y-r),(x+r,y+r),(x-r,y+r)]
def overlaps(g,t,grid=5,policy='overlap'):
    r=0 if policy=='center' else grid*t.get('size',1)/2
    if g['shape'] in ('circle','sphere','cylinder','source'):
        dx=max(abs(t['x']-g['x'])-r,0);dy=max(abs(t['y']-g['y'])-r,0)
        return dx*dx+dy*dy<g.get('radius',10)**2-1e-8
    p=polygon(g)
    for i in range(len(p)+2):
        if i==len(p):nx,ny=1,0
        elif i==len(p)+1:nx,ny=0,1
        else:
            x,y=p[i];xx,yy=p[(i+1)%len(p)];nx,ny=yy-y,x-xx
        v=[x*nx+y*ny for x,y in p];center=t['x']*nx+t['y']*ny;rad=r*(abs(nx)+abs(ny))
        if center+rad<=min(v)+1e-8 or center-rad>=max(v)-1e-8:return False
    return True

def sweep(g,start,end,grid,policy):
    """Clip a center path to the footprint-expanded convex area; rounded corners for circles."""
    r=0 if policy=='center' else grid*start.get('size',1)/2
    x,y=start['x'],start['y'];dx,dy=end['x']-x,end['y']-y
    length=math.hypot(dx,dy)
    if length<1e-9:return 0
    cuts=[0,1]
    if g['shape'] in ('circle','sphere','source','cylinder'):
        R=g.get('radius',10);cx,cy=g['x'],g['y']
        if dx:cuts.extend((cx+i-x)/dx for i in (-r-R,-r,r,r+R))
        if dy:cuts.extend((cy+i-y)/dy for i in (-r-R,-r,r,r+R))
        for a in (-r,r):
            for b in (-r,r):
                px=x-cx-a;py=y-cy-b;B=2*(px*dx+py*dy);C=px*px+py*py-R*R;disc=B*B-4*length**2*C
                if disc>=0:cuts.extend(((-B+v*math.sqrt(disc))/(2*length**2) for v in (-1,1)))
    else:
        p=polygon(g);axes=[(1,0),(0,1)]+[(p[(i+1)%len(p)][1]-b,a-p[(i+1)%len(p)][0]) for i,(a,b) in enumerate(p)]
        for nx,ny in axes:
            rate=dx*nx+dy*ny
            if abs(rate)<1e-9:continue
            v=[a*nx+b*ny for a,b in p];pad=r*(abs(nx)+abs(ny));offset=x*nx+y*ny
            cuts.extend((edge-offset)/rate for edge in (min(v)-pad,max(v)+pad))
    cuts=sorted(set(v for v in cuts if 0<=v<=1))
    return length*sum(b-a for a,b in zip(cuts,cuts[1:]) if overlaps(g,dict(start,x=x+dx*(a+b)/2,y=y+dy*(a+b)/2),grid,policy))

