const stats = ['str','dex','con','int','wis','cha'];
const statNames = ['Strength','Dexterity','Constitution','Intelligence','Wisdom','Charisma'];
const subclassLevel = {barbarian:3,bard:3,cleric:1,druid:2,fighter:3,monk:3,paladin:3,ranger:3,rogue:3,sorcerer:1,warlock:1,wizard:2};
const price = [0,1,2,3,4,5,7,9];

async function api(path, data) {
    const response = await fetch('/api/' + path, {
        method:'POST', credentials:'same-origin',
        headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)
    });
    const result = await response.json();
    if (!response.ok || result.error) throw new Error(result.error || 'The request failed.');
    return result;
}

export async function openBuilder(ctx, actor) {
    const {modal,esc,cmd,notify,close} = ctx;
    if (actor && !actor.buildConfig) {
        notify('This sheet uses manual advancement. Edit its class, level, features and hit points in the sheet.');
        return;
    }
    const catalog = await ctx.catalog();
    const rows = kind => catalog.filter(row => row.kind === kind);
    const record = (kind,id) => rows(kind).find(row=>row.data.index===id);
    const options = (list,selected) => list.map(r => `<option value="${esc(r.data.index)}" ${r.data.index===selected?'selected':''}>${esc(r.name)}</option>`).join('');
    const cfg = actor ? structuredClone(actor.buildConfig) : {
        name:'',race:'human',subrace:'',cls:'fighter',subclass:'',background:'acolyte',
        level:1,method:'standard',abilities:{str:15,dex:14,con:13,int:12,wis:10,cha:8},choices:{},hpRolls:{}
    };
    delete cfg.featureDefaults;
    delete cfg.resourceMax;
    delete cfg.slotMax;
    if (actor) {cfg.level=Math.min(20,actor.level+1);cfg.name=actor.name;}
    const payload=()=>({config:cfg,...(actor?{actorId:actor.id}:{})});
    const title = actor ? 'Advance character' : 'Create character';
    const render = html => modal(title,`<div class="btt-build">${html}</div>`);
    const get = selector => document.querySelector('.btt-build '+selector);
    const error = message => { const el=get('[data-error]'); if(el)el.textContent=message; };
    const errBox='<p data-error role="alert" class="build-error"></p>';
    async function serverRoll(formula,label) {
        const result=await cmd('roll',{formula,label,audience:'self'});
        const r=result?.roll || result?.result?.roll;
        if(r?.total===undefined)throw new Error('Recorded the roll in chat. Enter its total on this form.');
        return r.total;
    }

    function origins() {
        const race=record('race',cfg.race), cls=record('class',cfg.cls);
        const children=rows('subrace').filter(r=>r.data.race.index===cfg.race);
        const subclasses=rows('subclass').filter(r=>r.data.class.index===cfg.cls && cfg.level>=subclassLevel[cfg.cls]);
        if(!children.some(r=>r.data.index===cfg.subrace))cfg.subrace='';
        if(!subclasses.some(r=>r.data.index===cfg.subclass))cfg.subclass='';
        const locked=actor?'disabled':'';
        render(`<form id="build-origins"><p class="build-step">Identity &amp; ability scores · 1 of 3</p>
            <label>Character name<input name="name" maxlength="100" required value="${esc(cfg.name)}"></label>
            <div class="build-grid">
            <label>Race<select name="race" ${locked}>${options(rows('race'),cfg.race)}</select></label>
            ${children.length?`<label>Subrace<select name="subrace" ${locked} required><option value="">Choose subrace</option>${options(children,cfg.subrace)}</select></label>`:''}
            <label>Class<select name="cls" ${locked}>${options(rows('class'),cfg.cls)}</select></label>
            <label>Level<input name="level" type="number" min="${actor?.level || 1}" max="20" value="${cfg.level}" required></label>
            ${subclasses.length?`<label>Subclass<select name="subclass" required><option value="">Choose subclass</option>${options(subclasses,cfg.subclass)}</select></label>`:''}
            <label>Background<select name="background" ${locked}>${options(rows('background'),cfg.background)}</select></label></div>
            <label>Ability score method<select name="method" ${locked}>
            ${[['standard','Standard array'],['point','27-point buy'],['rolled','Roll 4d6, keep three'],['manual','Manual scores']].map(([k,v])=>`<option value="${k}" ${k===cfg.method?'selected':''}>${v}</option>`).join('')}</select></label>
            <p class="build-hint">${cfg.method==='standard'?'Assign 15, 14, 13, 12, 10 and 8 once each.':cfg.method==='point'?'<span id="points"></span> of 27 points spent.':cfg.method==='rolled'?'Roll six scores, then assign them to abilities.':'Enter your table’s starting ability scores.'} Racial increases appear in the preview.</p>
            <div class="build-stats">${stats.map((s,i)=>`<label title="${statNames[i]}">${s.toUpperCase()}<input type="number" name="${s}" min="${cfg.method==='point'?8:1}" max="${cfg.method==='point'?15:20}" required value="${cfg.abilities[s]}" ${locked}></label>`).join('')}</div>
            ${!actor&&cfg.method==='rolled'?'<button type="button" id="roll-abilities">Roll six scores</button>':''}
            ${cfg.level>1?`<label>Hit points after first level<select name="hpMethod"><option value="fixed">Fixed · ${cls.data.hit_die/2+1} per level before CON</option><option value="rolled" ${cfg.hpMethod==='rolled'?'selected':''}>Rolled hit dice</option></select></label>
            ${cfg.hpMethod==='rolled'?`<div class="build-grid">${Array.from({length:cfg.level-(actor?.level || 1)},(_,i)=>i+(actor?.level || 1)+1).map(n=>`<label>Level ${n} · d${cls.data.hit_die}<input name="hp-${n}" type="number" required min="1" max="${cls.data.hit_die}" value="${cfg.hpRolls?.[n]??''}"></label>`).join('')}</div><button type="button" id="roll-hp">Roll new hit dice</button>`:''}`:''}
            ${errBox}<button type="submit" class="primary">Choose grants</button></form>`);
        const form=get('#build-origins');
        const read=()=>{
            const fields=new FormData(form);
            for(const k of ['name','race','cls','subrace','subclass','background','method','hpMethod']) if(fields.has(k))cfg[k]=fields.get(k);
            cfg.level=Number(fields.get('level'));
            for(const s of stats) if(fields.has(s))cfg.abilities[s]=Number(fields.get(s));
            cfg.hpRolls ||= {};
            for(const [k,v] of fields) if(k.startsWith('hp-') && v)cfg.hpRolls[k.slice(3)]=Number(v);
            if(cfg.hpMethod==='fixed')for(let n=(actor?.level || 1)+1;n<=cfg.level;n++)delete cfg.hpRolls[n];
        };
        const showPoints=()=>{if(get('#points'))get('#points').textContent=stats.reduce((sum,s)=>sum+(price[cfg.abilities[s]-8]??0),0);};
        showPoints();
        form.addEventListener('input',()=>{read();showPoints();});
        form.addEventListener('change',e=>{
            if(['race','cls','level','method','hpMethod'].includes(e.target.name)){
                if(e.target.name==='race'||e.target.name==='cls')cfg.choices={};
                origins();
            }
        });
        const rollButton=get('#roll-abilities');
        if(rollButton)rollButton.onclick=async()=>{
            rollButton.disabled=true;
            try {for (const s of stats){cfg.abilities[s]=await serverRoll('4d6kh3',s.toUpperCase()+' ability score');form.elements[s].value=cfg.abilities[s];}}
            catch(e){error(e.message);} finally{rollButton.disabled=false;}
        };
        const hpButton=get('#roll-hp');
        if(hpButton)hpButton.onclick=async()=>{
            hpButton.disabled=true;
            try{for(let n=(actor?.level || 1)+1;n<=cfg.level;n++){cfg.hpRolls[n]=await serverRoll('1d'+cls.data.hit_die,'Level '+n+' hit die');form.elements['hp-'+n].value=cfg.hpRolls[n];}}
            catch(e){error(e.message);}finally{hpButton.disabled=false;}
        };
        form.onsubmit=async e=>{e.preventDefault();read();try{await choices();}catch(ex){error(ex.message);}};
    }

    async function choices() {
        const result=await api('build-options',payload());
        const questions=result.choices;
        const lastFocus=document.activeElement?.dataset?.q;
        const scroll=get('form')?.parentElement?.parentElement?.scrollTop || 0;
        const controls=q=>{
            let selected=cfg.choices[q.key]||[];
            selected=selected.filter(v=>q.options.some(o=>o.value===v));
            cfg.choices[q.key]=selected;
            const opts=val=>'<option value="">Choose…</option>'+q.options.map(o=>`<option value="${esc(o.value)}" ${val===o.value?'selected':''}>${esc(o.label)}</option>`).join('');
            if(q.repeat || q.count<=4)return `<fieldset class="build-question"><legend>${esc(q.label)}</legend>${Array.from({length:q.count},(_,i)=>`<select data-q="${esc(q.key)}" data-i="${i}" aria-label="${esc(q.label)} choice ${i+1}" ${q.optional?'':'required'}>${opts(selected[i])}</select>`).join('')}</fieldset>`;
            return `<fieldset class="build-question"><legend>${esc(q.label)} · ${q.optional?'up to ':''}${q.count}</legend><div class="build-checks">${q.options.map(o=>`<label><input type="checkbox" data-q="${esc(q.key)}" value="${esc(o.value)}" ${selected.includes(o.value)?'checked':''}>${esc(o.label)}</label>`).join('')}</div></fieldset>`;
        };
        render(`<form><p class="build-step">Character grants · 2 of 3</p><h3>${esc(cfg.name)} · Level ${cfg.level} ${esc(record('class',cfg.cls).name)}</h3>
            ${questions.map(controls).join('')}${errBox}<div class="build-actions"><button type="button" id="origin-back">Back</button><button class="primary" type="submit">Preview character</button></div></form>`);
        const form=get('form'),container=form.parentElement.parentElement;
        if(lastFocus)Array.from(form.querySelectorAll('[data-q]')).find(el=>el.dataset.q===lastFocus)?.focus({preventScroll:true});
        if(scroll)container.scrollTop=scroll;
        get('#origin-back').onclick=origins;
        form.onchange=async e=>{
            const key=e.target.dataset.q;if(!key)return;
            const controls=Array.from(form.querySelectorAll('[data-q]')).filter(el=>el.dataset.q===key);
            cfg.choices[key]=controls.filter(el=>el.type!=='checkbox'||el.checked).map(el=>el.value).filter(Boolean);
            form.inert=true;
            try{await choices();}catch(ex){error(ex.message);form.inert=false;}
        };
        form.onsubmit=async e=>{e.preventDefault();form.inert=true;try{await preview();}catch(ex){error(ex.message);form.inert=false;}};
    }
    async function preview() {
        const request=payload();
        // Preview the exact removal list before letting the user approve changes.
        request.config={...cfg,confirmRemoved:true};
        const {actor:next}=await api('build-preview',request);
        const existing=new Set((actor?.features || []).map(f=>f.id));
        const nextIds=new Set(next.features.map(f=>f.id));
        const removed=(actor?.features||[]).filter(f=>f.grant&&!nextIds.has(f.id));
        const gains=next.features.filter(f=>!existing.has(f.id));
        render(`<p class="build-step">Review &amp; confirm · 3 of 3</p><h3>${esc(next.name)}</h3><p>${[next.subrace||next.race,next.class,next.subclass,next.background].filter(Boolean).map(esc).join(' · ')} · Level ${next.level}</p>
            <div class="build-stats">${stats.map(s=>`<div><small>${s.toUpperCase()}</small><strong>${next.abilities[s]}</strong></div>`).join('')}</div>
            <p>${next.maxHp} max HP · d${next.hitDie} hit die · +${next.proficiencyBonus} proficiency</p>
            <h4>${actor?'New grants':'Granted features'}</h4>${gains.map(f=>`<details><summary>${esc(f.name)} · ${f.mode==='manual'?'manual':esc(f.mode)}</summary><p>${esc(f.description||'')}</p></details>`).join('') || '<p>No new features at this level.</p>'}
            <details><summary>Proficiencies, languages and equipment</summary><p>${next.proficiencies.map(esc).join(', ')}</p><p>${next.languages.map(esc).join(', ')}</p><pre>${esc(next.inventory||'')}</pre></details>
            ${removed.length?`<label><input type="checkbox" id="approve-remove"> Remove ${removed.map(f=>esc(f.name)).join(', ')}</label>`:''}
            ${errBox}<div class="build-actions"><button id="grants-back">Back</button><button class="primary" id="build-confirm">${actor?'Apply level-up':'Create character'}</button></div>`);
        get('#grants-back').onclick=()=>choices().catch(e=>error(e.message));
        get('#build-confirm').onclick=async e=>{
            if(removed.length&&!get('#approve-remove').checked){error('Confirm the listed feature removals first.');return;}
            cfg.confirmRemoved=Boolean(removed.length);
            const button=e.currentTarget;button.disabled=true;
            try{await cmd('build',payload());close();notify(actor?'Character advanced.':'Character created.');}
            catch(ex){error(ex.message);button.disabled=false;}
        };
    }
    origins();
}

export async function openCatalog(ctx, actor, {statblocksOnly=false}={}) {
    const {esc,modal,cmd,notify,close}=ctx;
    const all=await ctx.catalog();
    const kinds=[...new Set(all.map(r=>r.kind))].sort();
    let query='',kind=statblocksOnly?'monster':'',limit=40;
    const get=s=>document.querySelector('.btt-catalog '+s);
    function mount() {
        modal(statblocksOnly?'Import statblock from SRD':'SRD compendium',`<div class="btt-catalog"><div class="build-grid"><label>Search records<input id="srd-search" type="search" placeholder="Name or rule text" value="${esc(query)}"></label>
            ${statblocksOnly?'':`<label>Record type<select id="srd-kind"><option value="">All records</option>${kinds.map(k=>`<option value="${esc(k)}" ${k===kind?'selected':''}>${esc(k)}</option>`).join('')}</select></label>`}</div>
            <p id="srd-count" aria-live="polite"></p><div id="srd-results"></div><button id="srd-more" type="button">Show more results</button>
            <details><summary>Source and attribution</summary><p>This work includes material taken from the System Reference Document 5.1 (“SRD 5.1”) by Wizards of the Coast LLC and available at https://dnd.wizards.com/resources/systems-reference-document. The SRD 5.1 is licensed under the Creative Commons Attribution 4.0 International License available at https://creativecommons.org/licenses/by/4.0/legalcode.</p>
            <p>English 2014 transcription by 5e-bits. Local records include source IDs, structured fields and adapted feature settings.</p></details></div>`);
        const list=()=>{
            const term=query.toLowerCase().trim();
            const matches=all.filter(r=>(!kind||r.kind===kind)&&(!term||r.name.toLowerCase().includes(term)||r.description.toLowerCase().includes(term)));
            if(term)matches.sort((a,b)=>Number(b.name.toLowerCase().includes(term))-Number(a.name.toLowerCase().includes(term))||a.name.localeCompare(b.name));
            get('#srd-count').textContent=matches.length+' records · SRD 5.1 (2014)';
            get('#srd-results').innerHTML=matches.slice(0,limit).map(r=>`<button class="srd-result" data-record="${esc(r.id)}"><strong>${esc(r.name)}</strong><span>${esc(r.kind)}</span></button>`).join('');
            get('#srd-more').hidden=matches.length<=limit;
        };
        get('#srd-results').onclick=e=>{const b=e.target.closest('[data-record]');if(b)detail(all.find(r=>r.id===b.dataset.record));};
        get('#srd-search').oninput=e=>{query=e.target.value;limit=40;list();};
        if(!statblocksOnly)get('#srd-kind').onchange=e=>{kind=e.target.value;limit=40;list();};
        get('#srd-more').onclick=()=>{limit+=40;list();};
        list();get('#srd-search').focus();
    }
    function detail(r) {
        const d=r.data;
        const summary=[];
        if(r.kind==='monster'){
            const hp=d.hit_points;
            summary.push(d.size+' '+d.type,'CR '+d.challenge_rating,'AC '+(d.armor_class||[]).map(x=>x.value).join('/'),hp+' HP');
        }
        if(r.kind==='spell')summary.push(d.level===0?'Cantrip':'Level '+d.level,d.school.name,d.casting_time,d.range,d.duration);
        const addable=actor ? ['spell','feature','trait','feat','equipment','magic-item'].includes(r.kind) :
                               ctx.S.user.role==='dm'&&r.kind==='monster';
        const body=(r.description || d.size_description || d.alignment || '').split('\n\n').filter(Boolean).map(t=>`<p>${esc(t)}</p>`).join('');
        modal(r.name,`<div class="btt-catalog"><p class="build-step">SRD 5.1 · 2014 · ${esc(r.kind)}</p>
            ${summary.length?`<p>${summary.map(esc).join(' · ')}</p>`:''}${body}
            ${r.kind==='monster'?(d.actions||[]).map(a=>`<details><summary>${esc(a.name)}</summary><p>${esc(a.desc)}</p></details>`).join(''):''}
            <details><summary>Complete record</summary><pre class="record-json">${esc(JSON.stringify(d,null,2))}</pre></details>
            <div class="build-actions"><button id="srd-back">Back to search</button>${addable?`<button class="primary" id="srd-import">${actor?'Add to '+esc(actor.name):statblocksOnly?'Import statblock':'Create NPC template'}</button>`:''}</div><p role="alert" id="srd-error"></p></div>`);
        get('#srd-back').onclick=mount;
        if(addable)get('#srd-import').onclick=async e=>{
            const button=e.currentTarget;button.disabled=true;
            try{await cmd('catalogImport',{recordId:r.id,...(actor?{actorId:actor.id}:{})});close();if(statblocksOnly)ctx.go('actors');notify(actor?'Added to sheet.':r.name+' added to Actors.');}
            catch(ex){get('#srd-error').textContent=ex.message;button.disabled=false;}
        };
    }
    mount();
}

if (!document.querySelector('link[data-btt-builder]')) {
    const style=document.createElement('link');
    style.rel='stylesheet';style.href=new URL('./builder.css',import.meta.url).href;
    style.dataset.bttBuilder='';document.head.append(style);
}
