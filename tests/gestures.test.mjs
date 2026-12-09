import test from 'node:test';
import assert from 'node:assert/strict';
import {nextTargets,tokenClicks} from '../static/gestures.js';

test('A02 replace, toggle, remove and ignore an empty hover', () => {
    let targets = nextTargets([], 'a', false);
    targets = nextTargets(targets,'b',true);
    assert.deepEqual(targets,['a','b']);
    targets = nextTargets(targets,'a',true);
    assert.deepEqual(targets,['b']);
    targets = nextTargets(targets,'c',false);
    assert.deepEqual(nextTargets(targets,null,false),['c']);
});

test('A13 single click, double click, modified double click and drag cancellation', () => {
    let pending; const log = [];
    const handler = tokenClicks({
        select:(id,shift)=>log.push(['select',id,shift]),
        edit:id=>log.push(['settings',id]), sheet:id=>log.push(['sheet',id]),
        schedule:cb=>{ pending=cb; return 1; }, cancel:()=>{ pending=undefined; }
    });
    handler.tap('a',false); pending();
    handler.tap('a',false); handler.tap('a',false);
    handler.tap('b',true); handler.tap('b',true);
    handler.tap('c',false); handler.clear();
    assert.deepEqual(log,[['select','a',false],['settings','a'],['sheet','b']]);
    assert.equal(pending,undefined);
});
