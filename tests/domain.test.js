import {test} from 'node:test';
import assert from 'node:assert/strict';
import {balance,spending,occurrences} from '../static/domain.js';
const a={id:'a',data:{amount:100000}},b={id:'b',data:{amount:300000,reserved:true}};
const entries=[{data:{type:'expense',amount:10000,account:'a'}},{data:{type:'transfer',amount:20000,account:'a',target:'b'}},{data:{type:'income',amount:5000,account:'a'}}];
test('transfers preserve total and do not act as expenses',()=>{assert.equal(balance(a,entries),75000);assert.equal(balance(b,entries),320000);assert.equal(balance(a,entries)+balance(b,entries),395000)});
test('forecast excludes savings and out-of-period payments',()=>{const p=[{data:{amount:5000,type:'expense',date:'2026-10-16',account:'a'}},{data:{amount:90000,type:'expense',date:'2026-11-01',account:'a'}},{data:{amount:1000,type:'expense',date:'2026-10-16',account:'b'}}];const result=spending([a,b],entries,p,7,'2026-10-15');assert.equal(result.available,70000);assert.equal(result.daily,10000)});
test('monthly repeats clamp end-of-month without skipping February',()=>{const e={data:{start:'2026-01-31T09:00',end:'2026-01-31T10:00',repeat:'monthly'}};const o=occurrences(e,new Date('2026-01-01'),new Date('2026-03-31T23:00'));assert.deepEqual(o.map(x=>x.occurrenceStart.slice(0,10)),['2026-01-31','2026-02-28','2026-03-31'])});
test('repeat end date is respected',()=>{const e={data:{start:'2026-10-15T09:00',end:'2026-10-15T10:00',repeat:'daily',until:'2026-10-16'}};assert.equal(occurrences(e,new Date('2026-10-01'),new Date('2026-11-01')).length,2)});
