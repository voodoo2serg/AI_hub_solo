/** Same-origin native editor adapter. Only an explicit click applies a verified preview. */
export async function openWriter({base,scope,revision,text,isCurrent,apply,undo}){
 if(!base.startsWith('/')||base.startsWith('//'))throw Error('Недопустимый адрес помощника.');
 const host=document.createElement('div'),shadow=host.attachShadow({mode:'open'});document.body.append(host);
 const style=document.createElement('style');style.textContent=':host{position:fixed;inset:0;z-index:10000;background:#24343f99;display:grid;place-items:center;font:16px/1.5 system-ui;color:#293d49}section{background:#fdf5e6;border-radius:16px;padding:20px;width:min(680px,90vw);max-height:88vh;overflow:auto;box-sizing:border-box}button,select,textarea{font:inherit;min-height:44px;border:1px solid #b9b8ad;border-radius:10px;padding:9px;max-width:100%;box-sizing:border-box}textarea{width:100%;min-height:110px}button{cursor:pointer;background:white;color:#293d49;margin:6px 6px 0 0}.accent{background:#a65343;color:white}label{display:grid;gap:6px;margin:12px 0}label.check{display:flex}h2{font-size:24px;margin-top:0}p{overflow-wrap:anywhere}button:focus-visible,select:focus-visible,textarea:focus-visible{outline:3px solid #daa520}';shadow.append(style);
 const el=(tag,value)=>{const n=document.createElement(tag);if(value!==undefined)n.textContent=value;return n;};
 const panel=el('section');panel.role='dialog';panel.setAttribute('aria-modal','true');panel.setAttribute('aria-label','Работа с текстом');shadow.append(panel);
 const title=el('h2','Работа с текстом'),source=el('textarea'),preview=el('textarea'),notice=el('p');source.value=text;source.readOnly=true;source.setAttribute('aria-label','Исходный текст');preview.readOnly=true;preview.setAttribute('aria-label','Вариант');notice.role='status';
 function select(label,values){const l=el('label',label),s=el('select');s.setAttribute('aria-label',label);for(const[v,t]of values){const o=el('option',t);o.value=v;s.append(o);}l.append(s);panel.append(l);return s;}
 panel.append(title,source);
 const operation=select('Действие',[['rewrite','Перефразировать'],['shorten','Сократить'],['expand','Дополнить'],['tone','Изменить тон']]);
 const tone=select('Тон',[['neutral','Нейтральный'],['warm','Доброжелательный'],['formal','Официальный']]);
 const label=el('label','Это учебный текст без персональных данных');label.className='check';const confirm=el('input');confirm.type='checkbox';label.prepend(confirm);panel.append(label,notice,preview);
 let closed=false,timer,job,meta,generating=false,applied=false,generationEpoch=0,returnFocus=document.activeElement;
 async function request(action,payload){const r=await fetch(base+'/request',{method:'POST',credentials:'same-origin',headers:{'content-type':'application/json','x-hub-csrf':meta.csrf},body:JSON.stringify({action,scope_id:scope,...payload})});const value=await r.json();if(!r.ok)throw Error('Не удалось подготовить вариант. Проверьте права, размер текста и доступность помощника.');return value;}
 const call=(op,data={},id=null)=>request('workspace',{payload:{op,data,id}});
 function refresh(){generate.disabled=generating||applied;replace.disabled=generating||applied||!preview.value;restore.disabled=!applied;cancel.disabled=!generating;}
 function button(text,run){const b=el('button',text);b.type='button';b.onclick=async()=>{b.disabled=true;try{await run();}catch(e){if(!closed)notice.textContent=e.message;}finally{if(!closed)refresh();}};panel.append(b);return b;}
 const generate=button('Подготовить вариант',async()=>{
  if(generating)return;
  if(!confirm.checked)throw Error('Подтвердите, что текст учебный.');
  if(!isCurrent())throw Error('Документ изменился. Откройте помощника заново.');
  generating=true;const token=++generationEpoch;preview.value='';replace.disabled=true;cancel.disabled=false;notice.textContent='Готовим вариант…';
  try{
   const r=await fetch(base+'/meta',{credentials:'same-origin',cache:'no-store'});if(!r.ok)throw Error('Войдите в сервис заново.');meta=await r.json();
   if(!meta.enabled||!meta.scopes.some(x=>x.id===scope))throw Error('Помощник недоступен для этого проекта.');
   job=await call('writer.create',{operation:operation.value,tone:tone.value,text,document_revision:String(revision),request_key:crypto.randomUUID(),synthetic_confirmed:true});
   if(closed||token!==generationEpoch){request('cancel',{conversation_id:job.conversation_id,job_id:job.job_id}).catch(()=>{});return;}
   async function poll(){
    if(closed||token!==generationEpoch)return;
    try{const answer=await call('writer.get',{},job.job_id);if(closed||token!==generationEpoch)return;
     if(answer.state==='COMPLETED'){preview.value=answer.text;generating=false;refresh();notice.textContent='Вариант готов. Изменения ещё не внесены.';return;}
     if(['FAILED','CANCELLED'].includes(answer.state)){generating=false;refresh();notice.textContent='Вариант не подготовлен. Исходный текст сохранён.';return;}
     timer=setTimeout(poll,1500);
    }catch(e){if(!closed&&token===generationEpoch){notice.textContent=e.message;generating=false;refresh();}}
   }
   await poll();
  }catch(e){generating=false;cancel.disabled=true;throw e;}
 });generate.className='accent';
 const replace=button('Заменить текст',async()=>{if(applied||!isCurrent())throw Error('Документ изменился. Откройте помощника заново.');apply(preview.value);applied=true;replace.disabled=true;restore.disabled=false;notice.textContent='Вариант перенесён в черновик.';});replace.disabled=true;
 const restore=button('Отменить замену',async()=>{undo();applied=false;restore.disabled=true;notice.textContent='Исходный текст восстановлен.';});restore.disabled=true;
 const cancel=button('Остановить',async()=>{generationEpoch++;clearTimeout(timer);if(job)await request('cancel',{conversation_id:job.conversation_id,job_id:job.job_id});generating=false;preview.value='';notice.textContent='Подготовка остановлена.';});cancel.disabled=true;
 async function close(){if(closed)return;closed=true;clearTimeout(timer);if(generating&&job&&meta)request('cancel',{conversation_id:job.conversation_id,job_id:job.job_id}).catch(()=>{});host.remove();returnFocus?.focus();}
 button('Закрыть',close);shadow.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();close();}if(e.key==='Tab'){const nodes=[...panel.querySelectorAll('button:not(:disabled),input,select,textarea')];const first=nodes[0],last=nodes.at(-1);if(e.shiftKey&&shadow.activeElement===first){e.preventDefault();last.focus();}else if(!e.shiftKey&&shadow.activeElement===last){e.preventDefault();first.focus();}}});generate.focus();
 return close;
}
