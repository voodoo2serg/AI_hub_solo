import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const source=await readFile(new URL('../../packages/copilot-ui/copilot.js',import.meta.url),'utf8');
globalThis.HTMLElement=class{attachShadow(){}};
globalThis.document={querySelector(){return null;}};
const {SoloCopilot}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const ids=['scope','chats','new','send','model','text','confirmed'];
function fixture(){
  const c=new SoloCopilot(),elements=Object.fromEntries(ids.map(id=>[id,{disabled:false,value:id==='text'?'Рабочий запрос':'',checked:true,focus(){}}]));
  c.epoch=1;c.$=id=>elements[id];c.status=()=>{};
  c.list=async keepBusy=>{assert.equal(keepBusy,true);assert.equal(c.busy,true);c.busy=keepBusy;};
  c.refresh=async()=>{assert.equal(c.busy,true);};
  return {c,elements};
}
{
  const {c,elements}=fixture();const calls=[];let release;
  const gate=new Promise(resolve=>release=resolve);
  c.call=async action=>{calls.push(action);await gate;return {id:'new-dialog'};};
  const creating=c.fresh();
  assert.equal(c.busy,true);assert.equal(elements.send.disabled,true);assert.equal(elements.model.disabled,true);
  await c.send();assert.deepEqual(calls,['create']);
  release();await creating;assert.equal(c.cid,'new-dialog');
  assert.equal(c.busy,false);assert.equal(elements.send.disabled,false);
}
{
  const {c,elements}=fixture();let release;const gate=new Promise(resolve=>release=resolve),saved=[];
  c.model='llama3.2:1b';elements.model.value='llama3.2:3b';c.catalog=[{name:'llama3.2:3b',external:false}];
  c.call=async(action,body)=>{
    if(action==='create')return {id:'model-dialog'};
    if(body.payload.op==='settings.get'){await gate;return {revision:4,spec:{memory:true,knowledge:true,enabled:true}};}
    saved.push(body.payload);return {revision:5};
  };
  const selecting=c.chooseModel();assert.equal(c.busy,true);assert.equal(elements.send.disabled,true);
  release();await selecting;
  assert.equal(saved[0].expected_revision,4);assert.equal(saved[0].data.memory,true);assert.equal(saved[0].data.knowledge,true);
  assert.equal(saved[0].data.fixed_model,'llama3.2:3b');assert.equal(c.cid,'model-dialog');assert.equal(c.busy,false);
}
{
  const {c,elements}=fixture();c.accessDenied=true;c.controls();assert.equal(elements.send.disabled,true);
}
console.log('Copilot transitions: new dialog, model selection, retained settings, denied access — passed');
