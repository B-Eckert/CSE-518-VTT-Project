import {esc,ic,btn,ib,$,img,notice,modal,close} from './ui.js'
import {nextTargets,tokenClicks} from './gestures.js'
let ctx,observer,drag=null,clicks,hover=null,ruler=null,previousScene
export const view={tool:'select',layer:'Token',zoom:1,panX:0,panY:0,sel:[],cast:null}
export function setupMap(c){
 ctx=c;document.addEventListener('keydown',key)
 clicks=tokenClicks({select:(id,shift)=>{view.sel=shift?nextTargets(view.sel,id,true):[id];ctx.render()},edit:id=>ctx.token(id),sheet:id=>ctx.sheet(ctx.S.tokens[id].actor)})
}
function scene(){return ctx.S.scenes[ctx.S.scene]}
function can(t){return ctx.dm()||ctx.S.actors[t.actor]?.owner===ctx.S.user.id}
function loc(e){const r=$('.world').getBoundingClientRect(),s=scene();return {x:(e.clientX-r.left)/r.width*s.width,y:(e.clientY-r.top)/r.height*s.height}}
function fixed(p,snap=scene().snap){const s=scene(),grid=s.grid;return Object.fromEntries(['x','y'].map((k,i)=>[k,Math.min(i?s.height:s.width,Math.max(0,snap?Math.floor(p[k]/grid)*grid+grid/2:p[k]))]))}
function polygon(g){const l=g.length||10,w=g.shape==='cube'||g.shape==='square'?l:g.width||5,a=(g.angle||0)*Math.PI/180;return (g.shape==='cone'?[[0,0],[l,-l/2],[l,l/2]]:[[0,-w/2],[l,-w/2],[l,w/2],[0,w/2]]).map(([x,y])=>[g.x+x*Math.cos(a)-y*Math.sin(a),g.y+x*Math.sin(a)+y*Math.cos(a)])}
function inside(g,t){const r=scene().policy==='center'?0:t.size*scene().grid/2;if(['circle','cylinder','source','sphere'].includes(g.shape))return Math.hypot(Math.max(Math.abs(g.x-t.x)-r,0),Math.max(Math.abs(g.y-t.y)-r,0))<(g.radius||10)-1e-8;let p=polygon(g);return [[1,0],[0,1],...p.map(([x,y],i)=>[p[(i+1)%p.length][1]-y,x-p[(i+1)%p.length][0]])].every(([x,y])=>{let v=p.map(([a,b])=>a*x+b*y),c=t.x*x+t.y*y,d=r*(Math.abs(x)+Math.abs(y));return c+d>Math.min(...v)+1e-8&&c-d<Math.max(...v)-1e-8})}
function geom(g,preview=false){let a=preview?'fill="#e9c36755" stroke="#ffe19c"':'fill="#cc784044" stroke="#e7a26b"';return ['circle','sphere','cylinder','source'].includes(g.shape)?'<circle cx="'+g.x+'" cy="'+g.y+'" r="'+(g.radius||10)+'" '+a+' stroke-width=".4"/>':'<polygon points="'+polygon(g).map(p=>p.join(',')).join(' ')+'" '+a+' stroke-width=".4"/>'}
export function mapHTML(){const s=scene(),S=ctx.S
 if(previousScene!==S.scene){view.sel=[];view.cast=null;view.panX=view.panY=0;view.zoom=1;previousScene=S.scene}
 view.sel=view.sel.filter(id=>S.tokens[id]);let t=S.tokens[view.sel[0]],a=t&&S.actors[t.actor]
 const tools=[['select','Select','pointer'],['pan','Pan map','hand'],['ruler','Measure distance','ruler']].map(([k,l,i])=>ib('maptool',l,i,view.tool===k?'on':'',k)).join('')
 return '<section class="map-panel"><div class="map-top"><div class="tools">'+tools+'<i class="tool-divider"></i>'+ib('grid','Toggle grid','grid',s.showGrid?'on':'')+ib('fit','Fit to map','fit')+ib('picker','Token picker','list')+'</div><div class="map-tools">'+ic('layers')+(ctx.dm()?'<select id="layer" aria-label="Editing layer">'+['Map','Token','GM'].map(v=>'<option '+(v===view.layer?'selected':'')+'>'+v+'</option>').join('')+'</select>':'Token')+'</div></div><div class="map-canvas" id="map" tabindex="0" aria-label="Battlemap" style="--map-art:url('+esc(s.image)+')"><div class="world"></div><div class="zoom">'+ib('zoomout','Zoom out','minus')+'<span id="zoom-text"></span>'+ib('zoomin','Zoom in','plus')+'</div><div id="maptip"></div></div><div class="map-bottom"><div class="map-split">'+ic('grid')+s.grid+' ft / cell <span>·</span> '+(s.snap?'Snap on':'Free placement')+'</div><div class="row">'+ib('targets','Target roster','target')+'<b>'+S.targets.length+' targeted</b>'+ib('clear','Clear targets','minus')+'</div></div><div class="selection">'+(t?'<div class="leftlabel">'+img(t.art)+'<div><b>'+esc(view.sel.length>1?view.sel.length+' tokens selected':t.label)+'</b><small>'+esc(a.kind==='npc'?'Independent NPC':'Linked character')+'</small></div></div><div class="row">'+btn('hud','Token HUD','settings','',t.id)+(can(t)?btn('act','Actions','swords','primary',t.id):'')+'</div>':'<div class="leftlabel">'+ic('pointer')+'<div><b>Select a token</b><small>Hover a creature and press T to target it.</small></div></div>'+btn('picker','Tokens','list'))+'</div></section>'
}
export function bindMap(){
 observer?.disconnect();const el=$('#map');if(!el)return
 observer=new ResizeObserver(draw);observer.observe(el);draw();if($('#layer'))$('#layer').onchange=e=>{view.layer=e.target.value;view.sel=[];ctx.render()}
 el.onpointermove=e=>{let n=document.elementFromPoint(e.clientX,e.clientY)?.closest('.token');hover=n?.dataset.id
 if(drag){const dx=e.clientX-drag.cx,dy=e.clientY-drag.cy;if(Math.hypot(dx,dy)>3)drag.moved=true
 if(drag.moved&&drag.kind==='pan'){view.panX=drag.px+dx;view.panY=drag.py+dy;layout()}
 else if(drag.moved&&drag.kind==='token'){let p=loc(e),w=$('.world');for(let id of drag.ids){let t=ctx.S.tokens[id],n=w.querySelector('[data-id="'+CSS.escape(id)+'"]');if(n){n.style.left=100*(t.x+p.x-drag.from.x)/scene().width+'%';n.style.top=100*(t.y+p.y-drag.from.y)/scene().height+'%'}}}
 else if(drag.kind==='ruler'){ruler={a:drag.from,b:loc(e)};draw()}
 }else if(view.cast&&!view.cast.placed){const p=fixed(loc(e));if(!view.cast.g.follow&&view.cast.g.shape!=='source')Object.assign(view.cast.g,p);draw()}}
 el.onpointerleave=()=>hover=null
 el.onpointerdown=e=>{if(e.target.closest('button:not(.token):not(.obj),#maptip,.zoom,.palette'))return
 if(e.button===2)return
 let t=e.target.closest('.token'),o=e.target.closest('.obj'),id=t?.dataset.id,p=loc(e)
 if(view.cast){if(!view.cast.placed){if(!view.cast.g.follow&&view.cast.g.shape!=='source')Object.assign(view.cast.g,fixed(p));view.cast.placed=true;draw()}return}
 if(o&&o.dataset.layer===view.layer&&ctx.dm()){drag={kind:'object',id:o.dataset.object,from:p,cx:e.clientX,cy:e.clientY};el.setPointerCapture(e.pointerId);return}
 if(id&&view.tool==='select'&&ctx.S.tokens[id].layer===view.layer){drag={kind:'token',id,ids:view.sel.includes(id)?view.sel:[id],from:p,cx:e.clientX,cy:e.clientY,moved:false,shift:e.shiftKey,clicks:e.detail};el.setPointerCapture(e.pointerId)}
 else{drag={kind:view.tool==='ruler'?'ruler':'pan',from:p,cx:e.clientX,cy:e.clientY,px:view.panX,py:view.panY,moved:false};el.setPointerCapture(e.pointerId)}}
 el.onpointerup=async e=>{if(!drag)return;const d=drag;drag=null;try{
 if(d.kind==='object'){if(d.moved){const o=ctx.S.objects[d.id];await ctx.cmd('object',{id:d.id,...fixed({x:o.x+loc(e).x-d.from.x,y:o.y+loc(e).y-d.from.y})})}else ctx.object(d.id);return}
 if(d.kind==='token'){
 if(d.moved){clicks.clear();const t=ctx.S.tokens[d.id];if(!can(t)){draw();return}let p=fixed({x:t.x+loc(e).x-d.from.x,y:t.y+loc(e).y-d.from.y});await ctx.cmd('move',{ids:d.ids,dx:p.x-t.x,dy:p.y-t.y});draw()}
 else{clicks.tap(d.id,d.shift)}
 }else if(d.kind==='ruler'){draw()}else if(!d.moved){view.sel=[];ctx.render()}}catch(ex){notice(ex.message);draw()}}
 el.onpointercancel=()=>{drag=null;draw()}
 el.ondblclick=e=>e.preventDefault()
 el.oncontextmenu=e=>{let t=e.target.closest('.token');if(t){e.preventDefault();clicks.clear();ctx.hud(t.dataset.id)}}
 el.onwheel=e=>{e.preventDefault();view.zoom=Math.max(.35,Math.min(4,view.zoom*(e.deltaY<0?1.1:1/1.1)));layout()};el.addEventListener('wheel',prevent,{passive:false})
 el.ondragover=e=>{if(ctx.dm())e.preventDefault()};el.ondrop=async e=>{e.preventDefault();const actor=e.dataTransfer.getData('text/btt-actor');if(actor&&ctx.dm())await ctx.cmd('place',{actor,...fixed(loc(e)),layer:view.layer==='GM'?'GM':'Token'})}
}
function prevent(e){e.preventDefault()}
function layout(){const el=$('#map'),w=$('.world');if(!el||!w)return;const s=scene(),scale=Math.min(el.clientWidth/s.width,el.clientHeight/s.height)*view.zoom,width=s.width*scale,height=s.height*scale;Object.assign(w.style,{width:width+'px',height:height+'px',left:((el.clientWidth-width)/2+view.panX)+'px',top:((el.clientHeight-height)/2+view.panY)+'px',backgroundImage:s.image?'url("'+s.image+'")':''});$('#zoom-text').textContent=Math.round(view.zoom*100)+'%'}
export function draw(){const w=$('.world');if(!w)return;layout();const s=scene(),S=ctx.S
 const objs=Object.values(S.objects).sort((a,b)=>a.z-b.z).map(o=>'<button aria-label="'+esc(o.name)+'" title="'+esc(o.name)+'" class="obj '+(o.layer===view.layer?'editable':'')+'" data-object="'+esc(o.id)+'" data-layer="'+esc(o.layer)+'" style="left:'+100*o.x/s.width+'%;top:'+100*o.y/s.height+'%;width:'+100*o.width/s.width+'%;height:'+100*o.height/s.height+'%;transform:translate(-50%,-50%) rotate('+o.angle+'deg);background-image:url('+esc(o.art)+')">'+(o.art?'':ic('castle'))+'</button>').join('')
 let tok=Object.values(S.tokens).map(t=>{let a=S.actors[t.actor],flags=[...(a?.effectiveConditions||a?.conditions||[]),...(t.markers||[]),...(a?.concentration?['Concentration']:[]),...(a?.defeated?['Defeated']:[]),...(a?.exhaustion?['Exhaustion '+a.exhaustion]:[])];let size=100*t.size*s.grid/s.width;let hit=view.cast&&inside(view.cast.g,t)
 return '<button aria-label="'+esc(t.label)+'" title="'+esc([t.label,...flags].join(' · '))+'" data-id="'+esc(t.id)+'" class="token '+t.disposition+' '+(view.sel.includes(t.id)?'sel ':'')+(S.targets.includes(t.id)||hit?'target ':'')+(!t.visible||t.layer==='GM'?'hidden':'')+'" style="left:'+100*t.x/s.width+'%;top:'+100*t.y/s.height+'%;width:'+size+'%;aspect-ratio:1;background-image:url('+esc(t.art)+');rotate:'+Number(t.rotation||0)+'deg">'+(a?.maxHp&&t.hpBar!=='none'&&(t.hpBar==='all'||can(t))?'<span class="token-hp" aria-label="'+a.hp+' of '+a.maxHp+' HP"><i style="width:'+Math.max(0,Math.min(100,100*a.hp/a.maxHp))+'%"></i></span>':'')+(flags.length?'<span class="marks" title="'+esc(flags.join(', '))+'">'+esc(flags.map(v=>({'prone':'↘','unconscious':'☾','Concentration':'◎','Defeated':'✕','poisoned':'☠'}[v]||v.slice(0,1))).join(' '))+'</span>':'')+'</button>'}).join('')
 w.innerHTML=objs+(s.showGrid?'<div class="grid" style="background-size:'+s.grid/s.width*100+'% '+s.grid/s.height*100+'%"></div>':'')+'<svg class="over" viewBox="0 0 '+s.width+' '+s.height+'">'+Object.values(S.areas).map(g=>geom(g)).join('')+(view.cast?geom(view.cast.g,true):'')+(ruler?'<line x1="'+ruler.a.x+'" y1="'+ruler.a.y+'" x2="'+ruler.b.x+'" y2="'+ruler.b.y+'" stroke="#ffdb82" stroke-width=".6"/>':'')+'</svg>'+tok
 $('#maptip').innerHTML=view.cast?'<div class="overlay-tip"><span>'+esc(view.cast.name)+' · '+(view.cast.placed?'Review placement':'Click to place')+'</span><div class="row">'+ib('rotate','Rotate 15°','undo')+btn('castConfirm','Review','','primary')+ib('cancelCast','Cancel placement','minus')+'</div></div>':ruler&&view.tool==='ruler'?'<div class="overlay-tip">Distance '+Math.hypot(ruler.b.x-ruler.a.x,ruler.b.y-ruler.a.y).toFixed(1)+' ft</div>':''
}
export function castPlacement(t,f){close();view.cast={source:t.id,feature:f.id,name:f.name,g:{...f.area,x:t.x,y:t.y,angle:0},placed:false};ctx.go('table')}
export async function reviewArea(){const c=view.cast;if(!c)return;const {ids,revision}=await ctx.api('/api/area-preview',{source:c.source,feature:c.feature,x:c.g.x,y:c.g.y,angle:c.g.angle});if(view.cast!==c)return
 modal('Confirm '+c.name,'<p>'+esc(c.g.shape)+' · '+(c.g.radius||c.g.length||10)+' ft · '+(c.g.persistent?'Persistent effect':'Instantaneous effect')+'</p><p class="hint">Planar overlap. Adjust for walls, elevation and cover at the table.</p><div class="list">'+Object.values(ctx.S.tokens).filter(t=>ctx.dm()||ids.includes(t.id)).map(t=>'<label class="check"><input type="checkbox" class="area-in" value="'+esc(t.id)+'" '+(ids.includes(t.id)?'checked ':'')+(ctx.dm()?'':'disabled')+'>'+esc(t.label)+'</label>').join('')+'</div><div class="actions">'+btn('close','Back to map')+btn('commitArea','Confirm cast','swords','primary')+'</div>');c.members=ids;c.revision=revision}
export async function mapAct(k,v){const S=ctx.S;switch(k){
case 'maptool':view.tool=v;ruler=null;ctx.render();break
case 'fit':view.zoom=1;view.panX=view.panY=0;layout();break
case 'zoomin':case 'zoomout':view.zoom=Math.max(.35,Math.min(4,view.zoom*(k==='zoomin'?1.2:1/1.2)));layout();break
case 'grid':if(ctx.dm())await ctx.cmd('scene',{id:S.scene,showGrid:!scene().showGrid});else{scene().showGrid=!scene().showGrid;ctx.render()}break
case 'clear':await ctx.cmd('target',{ids:[]});break
case 'targets':case 'picker':modal(k==='targets'?'Target roster':'Scene tokens','<div class="list">'+Object.values(S.tokens).map(t=>'<div class="item"><span class="leftlabel">'+img(t.art)+esc(t.label)+'</span><div class="row">'+btn('pick','Select','','',t.id)+btn('toggleTarget',S.targets.includes(t.id)?'Untarget':'Target','','',t.id)+'</div></div>').join('')+'</div>');break
case 'pick':view.sel=[v];close();ctx.render();break
case 'toggleTarget':await ctx.cmd('target',{ids:S.targets.includes(v)?S.targets.filter(id=>id!==v):[...S.targets,v]});await mapAct('targets');break
case 'rotate':view.cast.g.angle=(view.cast.g.angle+15)%360;draw();break
case 'cancelCast':view.cast=null;draw();break
case 'castConfirm':await reviewArea();break
case 'commitArea':{let c=view.cast,extra={};if(ctx.dm()){let checks=[...document.querySelectorAll('.area-in:checked')].map(e=>e.value);extra={include:checks.filter(k=>!c.members.includes(k)),exclude:c.members.filter(k=>!checks.includes(k))}}await ctx.cmd('cast',{source:c.source,feature:c.feature,x:c.g.x,y:c.g.y,angle:c.g.angle,...extra},c.revision);view.cast=null;close();ctx.render();break}
default:return false}return true}
function key(e){if(!ctx?.S||$('#modal').open||e.target.closest('input,textarea,select,[contenteditable=true]')||ctx.page()!=='table')return
 if(e.key.toLowerCase()==='t'&&!e.ctrlKey&&!e.metaKey&&hover&&ctx.S.tokens[hover]){e.preventDefault();const ids=ctx.S.targets;ctx.cmd('target',{ids:nextTargets(ids,hover,e.shiftKey)}).catch(x=>notice(x.message))}
 if(e.key==='Escape'){if(view.cast){view.cast=null;draw()}else ctx.cmd('target',{ids:[]}).catch(x=>notice(x.message))}
 if(e.key.toLowerCase()==='r'&&view.cast){view.cast.g.angle=(view.cast.g.angle+15)%360;draw()}
 if(view.sel.length&&['ArrowUp','ArrowDown','ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();const n=scene().grid;ctx.cmd('move',{ids:view.sel,dx:e.key==='ArrowLeft'?-n:e.key==='ArrowRight'?n:0,dy:e.key==='ArrowUp'?-n:e.key==='ArrowDown'?n:0}).catch(x=>notice(x.message))}
}

