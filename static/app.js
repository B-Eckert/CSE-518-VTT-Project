import {esc,ic,btn,ib,$,F,ta,opt,chk,form,modal,close,notice,values,img,markdown} from './ui.js'
import {view,setupMap,mapHTML,bindMap,mapAct} from './map.js'
import {setupEditors,editorAct,actions,hud,tokenEdit,objectEdit,sheet,journal} from './editors.js'
import {openBuilder,openCatalog} from './builder.js'
let S,page='table',dataCache,refreshing=false,search='',drafts={},seenNotice='',lastPrompt='',activeFormRevision=null
const items=[['table','Tabletop','map'],['actors','Actors','users'],['scenes','Scenes','layers'],['journals','Journals','journal'],['chat','Chat & dice','chat'],['catalog','Compendium','book']]
const dm=()=>S?.user.role==='dm'
async function api(path,body){
 const r=await fetch(path,{method:body===undefined?'GET':'POST',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body),credentials:'same-origin'})
 const v=await r.json();if(!r.ok)throw Object.assign(Error(v.error||'Request failed'),{status:r.status});return v
}
const uuid=()=>globalThis.crypto.randomUUID?.()||Array.from(crypto.getRandomValues(new Uint8Array(16)),i=>i.toString(16).padStart(2,'0')).join('')
async function cmd(type,fields={},revision){
 const req={commandId:uuid(),type,fields,revision:revision??S.revision}
 let ans
 try{try{ans=await api('/api/command',req)}catch(ex){if(ex.status)throw ex;ans=await api('/api/command',req)}}catch(ex){await refresh(true);throw ex}
 await refresh(true);return ans.result
}
async function refresh(force=false){
 if(!force&&refreshing)return
 refreshing=true
 try{const r=await fetch('/api/state',{headers:!force&&S?{'If-None-Match':'"'+S.revision+'"'}:{}})
 if(r.status===304)return
 const n=await r.json();if(!r.ok)throw Object.assign(Error(n.error),{status:r.status})
 if(S&&S.campaignId===n.campaignId&&n.revision<S.revision)return
 S=n;render();const openJournal=$('#modal-body [data-reading]')?.dataset.reading;if(openJournal&&!S.journals[openJournal]){close();notice('Access to this entry has changed')}
 if(S.notice&&S.notice!==seenNotice&&S.journals[S.notice]){seenNotice=S.notice;journal(S.notice);cmd('notice').catch(x=>notice(x.message))}else if(!S.notice)seenNotice=''
 if(S.prompt?.id!==lastPrompt){lastPrompt=S.prompt?.id||'';if(lastPrompt){const expected=lastPrompt;setTimeout(()=>{if(S.prompt?.id===expected)reactionDialog()},0)}else if($('#modal-body [data-act=accept]'))close()}
 }finally{refreshing=false}
}
function go(v){if(v==='catalog'){openCatalog(ctx).catch(e=>notice(e.message));return}page=v;search='';render()}
function confirm(title,callback){modal(title,'<div class="actions">'+btn('close','Cancel')+'<button class="primary" id="confirm-do">Confirm</button></div>');$('#confirm-do').onclick=async()=>{try{await callback()}catch(e){notice(e.message)}}}
const ctx={get S(){return S},api,cmd,go,page:()=>page,render,dm,modal,close,esc,notify:notice,catalog:async()=>dataCache??=(await api('/api/catalog')),formToObject:values,confirm,hud,token:tokenEdit,object:objectEdit,sheet}
setupEditors(ctx);setupMap(ctx)
function side(){return '<aside class="side"><div class="brand"><span class="brandmark">'+ic('castle')+'</span><span>518 VTT Prototype</span></div><div class="camp"><div class="eyebrow">Campaign</div><strong>'+esc(S.name)+'</strong></div><div><div class="eyebrow sidebar-title">Workspace</div><nav class="nav">'+items.map(([k,l,i])=>btn('nav',l,i,k===page?'active':'',k)).join('')+'</nav></div><div class="footnav">'+btn('settings','Table settings','gear')+btn('help','Table guide','help')+'<div class="person"><span class="avatar">'+ic(dm()?'shield':'person')+'</span><div>'+esc(S.user.name)+'<small>'+ (dm()?'Game master':'Player')+'</small></div></div></div></aside>'}
function logHtml(full=false){const log=S.chat.slice(full?-600:-45)
 return log.length?log.map(c=>'<article class="note"><div class="meta"><b>'+esc(c.by)+(c.private?' · private':'')+'</b><time>'+new Date(c.time*1000).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'})+'</time></div><p>'+(c.reversed?'<strong>Reversed · </strong>':'')+esc(c.text)+'</p>'+(c.delta?'<small>HP '+c.delta.hp.join(' → ')+' · Temp '+c.delta.temp.join(' → ')+'</small>':'')+(c.cost?'<small>'+Object.entries(c.cost).map(([k,v])=>esc(k)+' '+v.join(' → ')).join(' · ')+'</small>':'')+c.rolls.map(r=>'<div class="roll-line">'+esc((r.label?r.label+' · ':'')+r.formula)+' = <b>'+esc(r.total)+'</b><br>'+esc(r.parts.map(p=>'['+p.dice.join(', ')+']').join(' '))+'</div>').join('')+(full&&dm()&&c.kind==='message'?ib('moderate','Remove message','minus','',c.id):'')+'</article>').join(''):'<p class="empty">Messages and dice rolls appear here.</p>'}
function composer(){return '<form class="composer" id="composer"><input id="chat-input" autocomplete="off" maxlength="8000" aria-label="Message or dice command" placeholder="Message or /roll…" value="'+esc(drafts.chat||'')+'">'+ib('whisper','Whisper or private roll','settings')+'<button class="primary" aria-label="Send message">'+ic('send')+'</button></form>'}
function tracker(){const e=S.enc
 return '<section class="panel"><div class="panel-header"><h2>'+ic('swords')+'Initiative</h2><span class="round">Round '+e.round+'</span></div><ol class="order">'+e.order.map((v,i)=>{let t=S.tokens[v.token];return '<li class="'+(e.status==='running'&&v.token===e.current?'current':'')+'"><span class="score">'+v.score+'</span><button type="button" data-act="pick" data-v="'+v.token+'">'+img(t.art)+'<span>'+esc(t.label)+(v.inactive?' · inactive':'')+'</span></button></li>'}).join('')+'</ol><div class="panel-foot">'+(!e.order.length?(dm()?btn('encEdit','Set up initiative','swords'):''):dm()?btn('turn',e.status==='running'?'Next turn':e.status==='paused'?'Resume encounter':'Begin encounter',e.status==='running'?'next':'play','primary',e.status==='running'?'next':e.status==='paused'?'pause':'begin')+ib('encEdit','Manage initiative','settings'):btn('turn','Request end turn','next','','request'))+'</div></section>'}
function sheetLibrary(){let as=Object.values(S.actors).filter(a=>(dm()||a.owner===S.user.id)&&(a.kind==='pc'||a.template)&&a.name.toLowerCase().includes(search.toLowerCase()))
 return '<section class="shelf"><div class="row"><input id="search" class="search" placeholder="Search actors…" aria-label="Search actors" value="'+esc(search)+'">'+btn('build','Create character','plus','primary')+(dm()?btn('importStatblock','Import statblock from SRD','book')+btn('editSheet','New statblock','plus'):'')+'</div><div class="cards">'+as.map(a=>'<article class="card" draggable="'+dm()+'" data-actor="'+a.id+'">'+img(a.portrait,'portrait')+'<h3>'+esc(a.name)+'</h3><p>'+esc(a.role||a.kind.toUpperCase())+' · '+a.hp+'/'+a.maxHp+' HP</p><div class="row">'+btn('sheet','Sheet','book','',a.id)+(dm()?btn('place','Place','pin','',a.id):'')+'</div></article>').join('')+'</div></section>'}
function sceneLibrary(){return '<section class="shelf"><div class="row">'+(dm()?btn('newScene','Create scene','plus','primary'):'')+'</div><div class="cards">'+Object.values(S.scenes).map(sc=>'<article class="card">'+(sc.image?'<img class="handout" src="'+esc(sc.image)+'" alt="">':'')+'<h3>'+esc(sc.name)+'</h3><p>'+sc.width+' × '+sc.height+' ft · '+(sc.id===S.scene?'Active scene':'Inactive scene')+'</p><div class="row">'+(dm()?btn('sceneEdit','Edit','settings','',sc.id)+btn('activate','Open table','map','',sc.id):'')+'</div></article>').join('')+'</div></section>'}
function journals(){return '<section class="shelf"><div class="row"><input id="search" class="search" placeholder="Search journals…" aria-label="Search journals" value="'+esc(search)+'">'+btn('editJournal','New entry','plus','primary')+'</div><div class="cards">'+Object.values(S.journals).filter(j=>(j.text+' '+j.title).toLowerCase().includes(search.toLowerCase())).map(j=>'<article class="card">'+(j.image?'<img class="handout" src="'+esc(j.image)+'" alt="">':ic('journal'))+'<h3>'+esc(j.title)+'</h3><p>'+esc(j.audience==='all'?'Shared with the table':j.audience?.filter(v=>v!==j.owner).length?'Shared with selected players':'Private entry')+'</p>'+btn('journal','Read entry','book','',j.id)+'</article>').join('')+'</div></section>'}
function alertBar(){return S.prompt?'<div class="pending">'+btn('reactionDialog','Reaction available · '+S.prompt.name,'shield','primary')+'</div>':S.approval?'<div class="pending">'+btn('approve','Approve pending action','swords','primary')+btn('reject','Dismiss action')+'</div>':''}
function render(){if(!S)return
 const focused=document.activeElement?.id, sel=document.activeElement?.selectionStart
 let sc=S.scenes[S.scene],table=page==='table',title=table?sc.name:items.find(i=>i[0]===page)?.[1]||page
 $('#app').innerHTML='<div class="app">'+side()+'<main class="shell"><div class="top"><div class="crumb">'+ic('folder')+'<span>'+esc(S.name)+'</span>'+ic('chev')+'<b>'+esc(table?'Tabletop':title)+'</b></div><div class="top-actions"><span class="connection">Connected</span>'+(dm()?btn('invite','Invite players','invite'):'')+'</div></div><header class="head"><div><div class="eyebrow">'+ic(table?'pin':'book')+esc(table?sc.region||'Active scene':'Campaign workspace')+'</div><h1>'+esc(title)+'</h1></div><div class="row">'+(table?btn('roller','Roll dice','dice')+(dm()?btn('add','Add to scene','plus','primary'):''):'')+'</div></header>'+alertBar()+(table?'<div class="workspace">'+mapHTML()+'<aside class="rail">'+tracker()+'<section class="panel log-panel"><div class="panel-header"><h2>'+ic('chat')+'Table chat</h2>'+ib('nav','Open chat history','expand','','chat')+'</div><div class="log">'+logHtml()+'</div>'+composer()+'</section></aside></div>':page==='actors'?sheetLibrary():page==='scenes'?sceneLibrary():page==='journals'?journals():'<section class="shelf"><div class="row">'+btn('roller','Roll dice','dice','primary')+btn('whisper','Private message','chat')+'</div><div class="full-log">'+logHtml(true)+'</div>'+composer()+'</section>')+'</main></div>'
 bindMap();let chat=$('#composer');if(chat){chat.onsubmit=async e=>{e.preventDefault();const input=$('#chat-input'),text=input.value.trim();if(!text)return;try{await cmd('chat',{text});drafts.chat='';$('#chat-input').value=''}catch(x){notice(x.message)}};$('#chat-input').oninput=e=>drafts.chat=e.target.value}
 document.querySelectorAll('.log,.full-log').forEach(l=>l.scrollTop=l.scrollHeight)
 if($('#search'))$('#search').oninput=e=>{search=e.target.value;render()}
 for(let card of document.querySelectorAll('[draggable=true]'))card.ondragstart=e=>e.dataTransfer.setData('text/btt-actor',card.dataset.actor)
 if(['chat-input','search'].includes(focused)&&$('#'+focused)){let el=$('#'+focused);el.focus();el.setSelectionRange(sel,sel)}
}
function place(id){let s=S.scenes[S.scene];form('Place '+S.actors[id].name,'<div class="fields">'+F('x','X position (ft)',s.width/2,'number','step="any"')+F('y','Y position (ft)',s.height/2,'number','step="any"')+opt('layer','Layer',['Token','GM'],'Token')+'</div>',async d=>{let r=await cmd('place',{actor:id,...d});close();view.layer=d.layer;go('table');view.sel=[r.id];render()},'Place token')}
function add(){
 const map=$('#map');if(!map)return
 if($('.palette')){$('.palette').remove();return}
 const el=document.createElement('aside');el.className='palette';el.setAttribute('aria-label','Actor palette')
 el.innerHTML='<div class="panel-header"><h2>Add to scene</h2>'+ib('add','Close actor palette','minus')+'</div><p class="hint">Drag an actor onto the map.</p><div class="list">'+Object.values(S.actors).filter(a=>a.kind==='pc'||a.template).map(a=>'<div class="item" draggable="true" data-actor="'+a.id+'"><span class="leftlabel">'+img(a.portrait)+esc(a.name)+'</span>'+ib('place','Place '+a.name,'plus','',a.id)+'</div>').join('')+'</div><div class="actions">'+btn('importStatblock','Import statblock from SRD','book')+btn('object','Object','layers')+btn('areas','Areas','target')+'</div>'
 map.append(el);for(let card of el.querySelectorAll('[draggable]'))card.ondragstart=e=>{e.dataTransfer.setData('text/btt-actor',card.dataset.actor);e.dataTransfer.effectAllowed='copy'};}
function encEdit(){const e=S.enc;modal('Manage initiative','<p>Round '+e.round+' · '+esc(e.status)+'</p><form id="encform"><div class="list">'+Object.values(S.tokens).map(t=>{const ent=e.order.find(v=>v.token===t.id);return '<div class="item"><label class="check"><input type="checkbox" name="'+t.id+'" '+(view.sel.includes(t.id)?'checked':'')+'>'+esc(t.label)+'</label>'+(ent?btn('initEdit',String(ent.score)+' · Edit','','',t.id):'')+'</div>'}).join('')+'</div><div class="row">'+['create','add','remove','roll'].map((v,i)=>btn('encGroup',['New from checked','Add checked','Remove checked','Roll checked'][i],'','',v)).join('')+'</div></form><div class="actions">'+btn('undo','Reverse last action','undo')+(e.status==='running'||e.status==='paused'?btn('turn',e.status==='paused'?'Resume':'Pause','','','pause'):'')+btn('turn','End encounter','','danger','end')+'</div>')}
function privateOpts(){return [['all','Public · table'],['gm','DM only'],['self','Only me'],...Object.values(S.members).filter(m=>m.id!==S.user.id).map(m=>[m.id,'Whisper · '+m.name])]}
function audience(v){return ['all','gm','self'].includes(v)?v:[v]}
function roller(){form('Dice roller','<div class="row">'+[4,6,8,10,12,20,100].map(n=>btn('die','d'+n,'dice','',String(n))).join('')+'</div><div class="fields">'+F('formula','Expression','1d20','text','required')+F('label','Roll label','Dice roll')+opt('aud','Visibility',privateOpts(),'all')+'</div><p class="hint">Use +, −, parentheses, kh or kl. Example: 2d20kh1 + 3.</p>',async d=>{const r=await cmd('roll',{formula:d.formula,label:d.label,audience:audience(d.aud)});close();notice(d.label+' · '+r.roll.total)},'Roll dice')}
function whisper(){form('Send a message',opt('aud','Audience',privateOpts(),'gm')+ta('text','Message or /roll command',drafts.chat||''),async d=>{await cmd('chat',{text:d.text,audience:audience(d.aud)});drafts.chat='';close();render()},'Send message')}
function reactionDialog(){const p=S.prompt;if(!p){close();return}modal('Reaction window','<p><b>'+esc(p.name)+'</b> · '+esc(p.window)+'</p><p>Respond by '+new Date(p.until*1000).toLocaleTimeString()+'.</p><div class="actions">'+(dm()?btn('extend','Extend timer','clock','',p.id):'')+btn('decline','Decline','','',p.id)+btn('accept','Use reaction','shield','primary',p.id)+'</div>')}
function settings(){const s=S.scenes[S.scene];modal('Table settings','<p>'+esc(S.name)+' · D&D 5e (2014) · SRD 5.1</p>'+(dm()?'<div class="list">'+btn('sceneEdit','Configure active scene','map','',s.id)+btn('encEdit','Encounter and initiative','swords')+btn('areas','Persistent areas','target')+btn('environment','Map objects','layers')+btn('automation','Automation settings','settings')+btn('audit','Action history and undo','undo')+btn('backup','Export or restore campaign','folder')+'</div>':'')+'<p><a href="/attribution" target="_blank" rel="noopener">Content attribution and licenses</a></p>')}
function areas(){modal('Persistent areas','<div class="list">'+(Object.values(S.areas).length?Object.values(S.areas).map(g=>'<div class="item"><span>'+esc(g.name)+'<small>'+esc(g.shape)+' · '+esc(g.triggers?.join(', '))+'</small></span>'+btn('areaEdit','Manage','','',g.id)+'</div>').join(''):'<p>There are no persistent areas in this scene.</p>')+'</div>'+(dm()?btn('time','Advance elapsed time','clock'):'')+'<p class="hint">Select a caster and use a feature configured with a persistent area.</p>')}
function areaEdit(id){const g=S.areas[id];form(g.name,'<div class="fields">'+['x','y','angle','radius','length','width'].filter(k=>k in g).map(k=>F(k,k,g[k],'number','step="any"')).join('')+'</div><div class="row">'+btn('areaResolve','Resolve effect','dice','',id)+btn('areaRemove','Remove area','','danger',id)+'</div>',async d=>{await cmd('area',{id,...d});close()})}
function help(){modal('Table guide','<h3>Move and target</h3><p>Click to inspect, drag to move, and use Shift+click to select multiple tokens. Hover a creature and press <kbd>T</kbd> to target it. <kbd>Shift</kbd> + <kbd>T</kbd> toggles an additional target. <kbd>Esc</kbd> clears targets.</p><p>Double-click opens token settings. Shift+double-click opens its sheet. Right-click opens the HUD. Arrow keys nudge selected tokens.</p><h3>Run the encounter</h3><p>Create a character or import a statblock from SRD in Actors, then choose Place. Select an attacker, target a creature, and choose Actions. For an area spell, choose Place area. Click to place a template, press R to rotate, then review and confirm.</p><p>Open Table settings for scene calibration, persistent areas, combat history, undo and backup. Character and monster records are in Actors.</p>')}
async function dispatch(k,v){
 if(await mapAct(k,v))return
 if(await editorAct(k,v))return
 switch(k){
 case 'nav':go(v);break
 case 'close':close();break
 case 'help':help();break
 case 'settings':settings();break
 case 'build':case 'levelup':await openBuilder(ctx,v?S.actors[v]:null);break
 case 'importStatblock':await openCatalog(ctx,null,{statblocksOnly:true});break
 case 'catalogFor':await openCatalog(ctx,S.actors[v]);break
 case 'place':place(v);break
 case 'add':add();break
 case 'activate':await cmd('scene',{id:v});go('table');break
 case 'invite':form('Invite a player',F('name','Player name','Player','text','required')+'<p class="hint">The invite grants one player access to this campaign and expires in 24 hours.</p>',async d=>{const r=await api('/api/invite',d);const url=new URL(location.href);url.hash='invite='+r.invite;modal('Player invitation','<label>Single-use invite link<input readonly id="invlink" value="'+esc(url.href)+'"></label><div class="actions">'+btn('copyInvite','Copy invite','copy','primary')+'</div>')},'Create invite');break
 case 'copyInvite':{const el=$('#invlink');el.select();try{await navigator.clipboard.writeText(el.value);notice('Invite link copied')}catch{notice('Select and copy the invite link')}break}
 case 'turn':await cmd('encounter',{action:v});close();break
 case 'encEdit':encEdit();break
 case 'encGroup':{const ids=[...document.querySelectorAll('#encform input:checked')].map(x=>x.name);if(!ids.length)throw Error('Check at least one combatant');await cmd('encounter',{action:v,ids});encEdit();break}
 case 'initEdit':{const a=S.enc.order.find(x=>x.token===v);form('Edit initiative',F('score','Initiative result',a.score,'number')+F('tie','Tie order (lower first)',a.tie||0,'number')+chk('inactive','Skip during turn advancement',a.inactive),async d=>{await cmd('encounter',{action:'edit',ids:[v],...d});encEdit()});break}
 case 'roller':roller();break
 case 'die':$('#editform').elements.formula.value='1d'+v;break
 case 'whisper':whisper();break
 case 'moderate':confirm('Remove this message?',async()=>{await cmd('moderate',{id:v});close()});break
 case 'reactionDialog':reactionDialog();break
 case 'accept':case 'decline':case 'extend':await cmd('reaction',{prompt:v,accept:k==='accept',extend:k==='extend'});if(S.prompt)reactionDialog();else close();break
 case 'approve':case 'reject':await cmd('approval',{accept:k==='approve'});break
 case 'areas':areas();break
 case 'areaEdit':areaEdit(v);break
 case 'areaResolve':case 'areaRemove':confirm(k==='areaResolve'?'Resolve area again?':'Remove this area?',async()=>{await cmd('area',{id:v,[k==='areaResolve'?'resolve':'remove']:true});areas()});break
 case 'time':form('Advance campaign time',F('minutes','Minutes',1,'number','min="0.1" step=".1"'),async d=>{await cmd('time',d);areas()});break
 case 'environment':modal('Environmental objects',Object.values(S.objects).map(o=>btn('object',o.name,'layers','',o.id)).join(' ')+btn('object','Add object','plus'));break
 case 'automation':form('Automation settings',chk('approval','Require DM approval before applying a cast',S.settings.approval)+F('timeout','Reaction timeout (seconds)',S.settings.timeout,'number','min="5" max="300"'),async d=>{await cmd('settings',d);close()});break
 case 'audit':modal('Action history',btn('undo','Undo latest compatible action','undo')+'<div class="list">'+S.history.slice().reverse().map(h=>'<div class="item">'+esc(h.label)+'<small>'+esc(h.by)+' · '+new Date(h.time*1000).toLocaleTimeString()+'</small></div>').join('')+'</div>');break
 case 'undo':form('Undo latest compatible action',F('reason','Reason for reversal','','text','required'),async d=>{await cmd('undo',d);close()},'Undo transaction');break
 case 'backup':modal('Campaign backup','<p>The export contains the campaign state and content visible to the DM. The server backup procedure in the README covers every private message and note.</p><a href="/api/export" download="518-vtt-campaign.json">Download campaign JSON</a><hr><label>Restore export to this campaign<input type="file" id="restoreFile" accept="application/json"></label><div class="actions">'+btn('restore','Restore selected export','','danger')+'</div>');break
 case 'restore':{let f=$('#restoreFile').files[0];if(!f)throw Error('Choose an export');let data=JSON.parse(await f.text());confirm('Replace campaign state with this backup?',async()=>{await api('/api/import',data);await refresh(true);close()});break}
 }
}
document.addEventListener('click',async e=>{const b=e.target.closest('[data-act]');if(!b)return;e.preventDefault();b.disabled=true;try{await dispatch(b.dataset.act,b.dataset.v||'')}catch(ex){notice(ex.message)}finally{b.disabled=false}})
$('#modal-close').onclick=close
async function start(){
 let invite=new URLSearchParams(location.hash.slice(1)).get('invite')
 if(invite){form('Join the campaign',F('name','Your name','','text','required maxlength="60"'),async d=>{await api('/api/join',{...d,invite});history.replaceState({},'',location.pathname);close();await refresh(true);poll()},'Join table');return}
 try{await refresh(true)}catch(e){if(e.status!==403)throw e;await api('/api/start',{});await refresh(true)}
 poll()
}
function poll(){setInterval(()=>refresh().catch(e=>{let c=$('.connection');if(c)c.textContent='Reconnecting…'}),1000)}
start().catch(e=>{$('#app').innerHTML='<main class="loading"><h1>Table unavailable</h1><p>'+esc(e.message)+'</p><button id="retry">Try again</button></main>';$('#retry').onclick=()=>location.reload()})
