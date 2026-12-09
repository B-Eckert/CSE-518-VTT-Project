import test from 'node:test';
import assert from 'node:assert/strict';

test('dedicated statblock picker filters to monsters, preserves search, and imports the selected record', async () => {
    const nodes = new Map();
    function node(key) {
        if (!nodes.has(key)) nodes.set(key, {focus() {}});
        return nodes.get(key);
    }
    global.document = {querySelector(q) {return node(q.replace('.btt-catalog ',''));}};
    const {openCatalog} = await import('../static/builder.js');
    const records = [
        {id:'srd51:monster:goblin',kind:'monster',name:'Goblin',description:'Small humanoid',data:{actions:[],armor_class:[{value:15}]}},
        {id:'srd51:spell:light',kind:'spell',name:'Light',description:'Creates light',data:{}}
    ];
    let title, html, command, destination;
    const ctx = {catalog:async()=>records, esc:String, S:{user:{role:'dm'}},
        modal:(t,h)=>{title=t;html=h;},cmd:async(...args)=>{command=args;},
        close(){},notify(){},go(page){destination=page;}};
    await openCatalog(ctx,null,{statblocksOnly:true});
    assert.equal(title,'Import statblock from SRD');
    assert.doesNotMatch(html,/All records/);
    assert.match(node('#srd-results').innerHTML,/Goblin/);
    assert.doesNotMatch(node('#srd-results').innerHTML,/Light/);
    node('#srd-search').oninput({target:{value:'Gob'}});
    node('#srd-results').onclick({target:{closest:()=>({dataset:{record:records[0].id}})}});
    assert.equal(title,'Goblin');
    assert.match(html,/>Import statblock</);
    await node('#srd-import').onclick({currentTarget:{}});
    assert.deepEqual(command,['catalogImport',{recordId:'srd51:monster:goblin'}]);
    assert.equal(destination,'actors');
});
