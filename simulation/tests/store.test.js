import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createSimulation, defineMockBindings, SIMULATION_VERSION } from '../src/store.js';

const declaration = (id, kind='data') => ({ id, kind, description:'Fixture only', realTarget:'Production equivalent', cleanBehavior:'No mock' });
const bindings = [declaration('person'), declaration('permission', 'permission'), declaration('save', 'action'), declaration('photo')];
const make = () => createSimulation({ bindings, initialData: { person:{name:'Mock'}, permission:'admin' },
  scenarios: [{id:'other-user',label:'Other user',apply: data => ({...data, permission:'reader'})}] });

test('package and runtime version match independently', () => {
  assert.equal(JSON.parse(readFileSync(new URL('../package.json', import.meta.url))).version, SIMULATION_VERSION);
});
test('clean by default; retained mock state invisible when off', () => {
  const s = make();
  assert.deepEqual(s.getSnapshot(), {enabled:false,mockData:null});
  assert.equal(s.update(() => { throw new Error('not called'); }), false);
  s.setEnabled(true);
  assert.equal(s.getSnapshot().mockData.person.name,'Mock');
  s.update(data => ({...data, person:{name:'Changed'}}));
  s.setEnabled(false);
  assert.deepEqual(s.getSnapshot(), {enabled:false,mockData:null});
  s.setEnabled(true);
  assert.equal(s.getSnapshot().mockData.person.name,'Changed');
});
test('clear and reset intentionally distinct', () => {
  const s = make();
  s.setEnabled(true); s.clear();
  assert.deepEqual(s.getSnapshot().mockData,{});
  s.setEnabled(false); s.reset();
  assert.equal(s.getSnapshot().mockData,null);
  s.setEnabled(true);
  assert.equal(s.getSnapshot().mockData.permission,'admin');
});
test('scenarios are project-defined, no required role', () => {
  const s = make();
  assert.equal(s.applyScenario('other-user'), false);
  s.setEnabled(true); s.applyScenario('other-user');
  assert.equal(s.getSnapshot().mockData.permission,'reader');
  assert.equal(createSimulation().scenarios.length,0);
});
test('immutable input and snapshot, undeclared fake data rejected', () => {
  const raw = {person:{name:'Example'}};
  const s = createSimulation({bindings, initialData:raw});
  raw.person.name='External mutation';
  s.setEnabled(true);
  assert.equal(s.getSnapshot().mockData.person.name,'Example');
  assert.throws(() => {s.getSnapshot().mockData.person.name='Mutation'}, TypeError);
  assert.throws(() => s.replace({unknown:true}), /Undeclared/);
  assert.throws(() => s.replace({save:true}), /Undeclared/);
  assert.throws(() => s.replace({person:new Date()}), /JSON data/);
});
test('bindings require actual target and clean behavior and unique safe IDs', () => {
  assert.throws(() => defineMockBindings([{id:'x',kind:'data'}]), /Missing/);
  assert.throws(() => defineMockBindings([declaration('x'),declaration('x')]), /duplicate/);
  assert.throws(() => defineMockBindings([declaration('constructor')]), /Invalid/);
});
test('subscription receives change and can unsubscribe', () => {
  const s = make(); let seen=0; const off = s.subscribe(() => seen++);
  s.setEnabled(true); s.setEnabled(true); off(); s.setEnabled(false);
  assert.equal(seen,1);
});
test('action cannot run while disabled or undeclared', async () => {
  const s = make();
  assert.deepEqual(await s.runMock('save', () => { throw new Error('not called') }), {status:'inactive'});
  await assert.rejects(s.runMock('actual-delete', () => {}), /Undeclared/);
});
test('mock action can update state while active', async () => {
  const s = make(); s.setEnabled(true);
  const result=await s.runMock('save', ({update,read}) => {
    assert.equal(read().permission,'admin');
    update(data=>({...data,person:{name:'Saved'}}));
    return 'fake result';
  });
  assert.deepEqual(result,{status:'completed',value:'fake result'});
  assert.equal(s.getSnapshot().mockData.person.name,'Saved');
});
for (const mode of ['disable','clear','reset','scenario','dispose']) {
  test('pending mock is cancelled by '+mode, async () => {
    const s=make(); s.setEnabled(true);
    let finish, signal;
    const wait=new Promise(resolve=>finish=resolve);
    const promise=s.runMock('save', async context=>{
      signal=context.signal; await wait;
      assert.equal(context.read(),null);
      assert.equal(context.update(data=>({...data,person:{name:'Stale'}})),false);
    });
    if (mode==='disable') {s.setEnabled(false);s.setEnabled(true)}
    if (mode==='clear') s.clear();
    if (mode==='reset') s.reset();
    if (mode==='scenario') s.applyScenario('other-user');
    if (mode==='dispose') s.dispose();
    assert.equal(signal.aborted,true);
    finish();
    assert.deepEqual(await promise,{status:'cancelled'});
  });
}
test('active errors are observable, not silently replaced with success', async () => {
  const s=make();s.setEnabled(true);
  await assert.rejects(s.runMock('save',()=>{throw Error('simulated error')}),/simulated error/);
});
