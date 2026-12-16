"use strict";
(() => {
const $=id=>document.getElementById(id);
const app=window.AelitaApp;
const origin='https://aelprod.ru', host='aelprod.ru', prefix=origin+'/';
const refs={crew:'https://t.me/aelita_crew_bot?start=stats',reports:prefix+'analytics/book',team:prefix+'admin/',desk:'https://aelita-production.ru/admin/',privacy:prefix+'privacy'};
const codePattern=/^[a-z0-9][a-z0-9-]{0,47}$/;
const STORE='aelprod.private.1', encoder=new TextEncoder(), decoder=new TextDecoder();
let state, page='new',busy=false,starOnly=false,linked=false,online=null,conflict=false,seq=0,timer;
const callbacks=new Map();
const err=(m,n)=>Object.assign(new Error(m),{reason:n});
function native(op,v=''){
  return new Promise((resolve,reject)=>{
    const id=++seq;
    callbacks.set(id,{resolve,reject});
    try{app.call(id,op,v)}catch{callbacks.delete(id);reject(err('Не удалось выполнить действие на телефоне.'))}
  });
}
window.aelitaReply=(id,ok,body)=>{
  const rec=callbacks.get(id);if(!rec)return;callbacks.delete(id);
  if(ok)rec.resolve(body);else rec.reject(err(body || 'Операция отменена.'));
};
function el(tag,txt='',cls=''){
  const node=document.createElement(tag);node.textContent=txt;if(cls)node.className=cls;return node;
}
function icon(name){
  const n=document.createElementNS('http://www.w3.org/2000/svg','svg');
  const use=document.createElementNS(n.namespaceURI,'use');use.setAttribute('href','#i-'+name);
  n.setAttribute('aria-hidden','true');n.append(use);return n;
}
function message(e){
  const d=$('sheet').open?'feedback':'problem',s=e.message||String(e);
  if(d==='problem'&&page!=='new'){notify(s);return}
  $(d).textContent=s;$(d).hidden=false;
}
function notify(text){
  const t=$('toast');clearTimeout(timer);
  ($('sheet').open?$('sheet'):document.body).append(t);
  t.textContent=text;t.hidden=false;
  timer=setTimeout(()=>t.hidden=true,3200);
}
function close(){if($('sheet').open)$('sheet').close();$('contents').replaceChildren();$('feedback').hidden=true;$('toast').hidden=true}
function sheet(title,...nodes){
  $('toast').hidden=true;$('feedback').hidden=true;$('modal-title').translate=true;$('modal-title').textContent=title;
  $('contents').replaceChildren(...nodes);
  if(!$('sheet').open)$('sheet').showModal();
  $('sheet').scrollTop=0;
}
function note(text){return el('p',text,'note')}
async function run(fn){
  if(busy){notify('Дождитесь завершения операции.');return}
  busy=true;$('problem').hidden=true;$('feedback').hidden=true;
  const node=document.activeElement;
  if(node&&node.tagName==='BUTTON')node.disabled=true;
  try{await fn()}catch(e){message(e)}finally{busy=false;if(node&&node.tagName==='BUTTON')node.disabled=false}
}
function action(txt,fn,cls='row',sym){
  const b=el('button',txt,cls);b.type='button';
  if(sym)b.prepend(icon(sym));b.onclick=()=>run(fn);return b
}
function confirmBox(title,body,ok,fn){
  sheet(title,note(body),action(ok,fn,'primary'),action('Отмена',close,'secondary'));
}
function ask(title,body,initial,label,fn,secret=false){
  const input=el('input');input.value=initial;input.type=secret?'password':'text';input.autocomplete='off';input.spellcheck=false;input.autocapitalize='none';
  input.maxLength=secret?96:72;input.setAttribute('aria-label',title);
  const a=action(label,()=>fn(input.value.trim()),'primary');
  input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();a.click()}};
  sheet(title,note(body),input,a);input.focus()
}
async function copy(v){
  if(app)await native('copy',v);
  else try{await navigator.clipboard.writeText(v)}catch{
    const t=el('textarea');t.value=v;($('sheet').open?$('sheet'):document.body).append(t);t.select();const ok=document.execCommand('copy');t.remove();
    if(!ok)throw err('Выделите текст и скопируйте вручную.')
  }
  notify('Скопировано')
}
function ext(url){
  if(app)return native('open',url);
  const a=el('a');a.href=url;a.rel='noopener noreferrer';a.target='_blank';document.body.append(a);a.click();a.remove();
}
async function share(v){
  if(app)return native('share',v);
  if(navigator.share){try{await navigator.share({text:v})}catch(e){if(e.name!=='AbortError')await copy(v)}}else await copy(v)
}
const b64=bytes=>{
  let s='';for(let i=0;i<bytes.length;i+=16384)s+=String.fromCharCode(...bytes.slice(i,i+16384));return btoa(s)
};
const un64=s=>Uint8Array.from(atob(s),x=>x.charCodeAt(0));
function secret(){return b64(crypto.getRandomValues(new Uint8Array(24))).replaceAll('+','-').replaceAll('/','_')}
function normalize(v){
  const k=v.trim().replace(/^AL1\./,'').replace(/\s/g,'');
  if(!/^[A-Za-z0-9_-]{32}$/.test(k))throw err('Проверьте личный ключ целиком, включая регистр букв.');
  return k;
}
const digest=async(name,k)=>new Uint8Array(await crypto.subtle.digest('SHA-256',encoder.encode('AELITA/1/'+name+'/'+k)));
const proof=async k=>Array.from(await digest('book',k)).map(x=>x.toString(16).padStart(2,'0')).join('');
const aes=async k=>crypto.subtle.importKey('raw',await digest('data',k),'AES-GCM',false,['encrypt','decrypt']);
async function seal(content,k){
  const iv=crypto.getRandomValues(new Uint8Array(12));
  const ct=new Uint8Array(await crypto.subtle.encrypt({name:'AES-GCM',iv},await aes(k),encoder.encode(JSON.stringify(content))));
  const full=new Uint8Array(12+ct.length);full.set(iv);full.set(ct,12);return b64(full)
}
function validated(doc){
  if(doc?.v!==1||!Array.isArray(doc.items)||doc.items.length>300||typeof doc.name!=='string'||doc.name.length>42)throw err('Неподдерживаемый формат коллекции.');
  const codes=new Set();
  for(const item of doc.items){
    if(!item||typeof item.code!=='string'||!codePattern.test(item.code)||codes.has(item.code)||
       typeof item.title!=='string'||item.title.length>72||typeof item.url!=='string'||item.url.length>1600||
       !/^https?:\/\//i.test(item.url)||typeof item.star!=='boolean'||!Number.isSafeInteger(item.time))throw err('Некорректная запись в коллекции.');
    const u=new URL(item.url);if(!u.host||u.username||u.password)throw err('Неверный адрес.');codes.add(item.code)
  }
  return doc
}
async function unseal(blob,k){
  try{
    const bytes=un64(blob),plain=await crypto.subtle.decrypt({name:'AES-GCM',iv:bytes.slice(0,12)},await aes(k),bytes.slice(12));
    return validated(JSON.parse(decoder.decode(plain)));
  }catch{throw err('Ключ не подходит или копия повреждена. Текущие ссылки сохранены.')}
}
function fresh(){return {key:secret(),rev:0,dirty:false,doc:{v:1,name:'',items:[]}}}
function readLocal(){return app?app.load():localStorage.getItem(STORE)}
let snapshot=null;
function store(next){
  const raw=JSON.stringify(next);
  try{
    if(app){if(!app.store(raw))throw Error()}
    else{
      if(localStorage.getItem(STORE)!==snapshot)throw err('Кабинет изменился в другой вкладке. Обновите страницу.','stale');
      localStorage.setItem(STORE,raw);snapshot=raw;
    }
  }catch(e){if(e.reason)throw e;throw err('Не удалось сохранить запись. Проверьте свободное место и доступ к хранилищу.')}
  state=next;render()
}
function restoreLocal(){
  try{
    const raw=readLocal()||null;snapshot=raw;
    if(raw){const d=JSON.parse(raw);normalize(d.key);validated(d.doc);state=d}
    else store(fresh());
  }catch{throw err('Нет доступа к хранилищу. Перезапустите приложение или разрешите сохранение данных.')}
}
async function fetchBound(url,options){
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),18000);
  try{return await fetch(url,{referrerPolicy:'no-referrer',...options,signal:controller.signal,cache:'no-store',credentials:'omit'})}
  catch{throw err('Сервис недоступен. Проверьте интернет и повторите.','offline')}
  finally{clearTimeout(timeout)}
}
async function api(action,k=state.key,extra={}){
  const data=action?JSON.stringify({action,proof:await proof(k),...extra}):'';
  let reply;
  try {
    if(app)reply=JSON.parse(await native('book',data));
    else{
      const r=await fetchBound('/api/book',data?{method:'POST',headers:{'Content-Type':'application/json'},body:data,referrerPolicy:'same-origin'}:{});
      reply=await r.json()
    }
  }catch{throw err('Синхронизация пока недоступна. Локальная коллекция работает.','offline')}
  if(!reply || typeof reply!=='object')throw err('Нет подтверждения от сервера.');
  if(reply.error)throw err(({pin:'Проверьте код CREW или запросите новый.',unknown:'Кабинет не найден. Проверьте личный ключ.',origin:'Откройте кабинет на aelprod.ru.',changed:'На другом устройстве есть изменения.',exists:'Ключ уже используется. Войдите по нему.',linked:'Кабинет уже связан. Сначала отмените прежнюю связь в CREW.',staff:'Для передачи нужна активная связь с CREW.',link:'Ссылка отключена или не найдена.',limit:'Много регистраций. Попробуйте позже.',capacity:'Недостаточно места на сервере. Сохраните копию.',busy:'Сервер занят. Попробуйте позже.'})[reply.error]||'Действие не подтверждено сервером.',reply.error);
  return reply
}
async function access(){try{linked=!!state.rev&&(await api('staff')).linked===true}catch{linked=false}render()}
async function sync(force=false){
  if(!state.rev)return;
  if(state.dirty&&!force){
    const data=await seal(state.doc,state.key);
    if(data.length>393216)throw err('Коллекция велика для синхронизации. Сохраните копию и освободите место.');
    const r=await api('write',state.key,{data,revision:state.rev});
    if(r.revision!==state.rev+1)throw err('Сервер не подтвердил версию. Попробуйте ещё раз.');
    store({...state,rev:r.revision,dirty:false})
  }else{
    const r=await api('read');
    if(!Number.isSafeInteger(r.revision)||r.revision<1)throw err('Некорректная версия данных.');
    if(force||r.revision!==state.rev)store({...state,doc:await unseal(r.data,state.key),rev:r.revision,dirty:false})
  }
  conflict=false;online=true;render()
}
async function autoSync(){
  if(!state.rev)return;
  try{await sync()}catch(e){online=false;conflict=e.reason==='changed';render();notify(conflict?'Есть изменения на другом устройстве. Откройте «Кабинет».':'Сохранено на устройстве. Синхронизация отложена.')}
}
async function change(mutator){
  const doc=JSON.parse(JSON.stringify(state.doc));mutator(doc);
  validated(doc);
  if(encoder.encode(JSON.stringify(doc)).length>293000)throw err('Сохраните копию и освободите место в коллекции.');
  store({...state,doc,dirty:!!state.rev});await autoSync()
}
function merge(primary,secondary){
  const seen=new Set(primary.items.map(v=>v.code));
  const items=primary.items.concat(secondary.items.filter(v=>!seen.has(v.code))).sort((a,b)=>b.time-a.time);
  if(items.length>300)throw err('Вместе больше 300 ссылок. Сохраните копию и освободите место.');
  return validated({v:1,name:primary.name||secondary.name,items})
}
function keyView(enable=false){
  const key='AL1.'+state.key;
  const nodes=[note('Это ключ входа. Сохраните его в менеджере паролей. Любой, кто получит ключ, сможет открыть коллекцию. Восстановить ключ через поддержку нельзя.'),el('code',key,'key'),action('Копировать ключ',()=>copy(key),'secondary','copy')];
  if(enable)nodes.push(note('Включая синхронизацию, вы отправляете зашифрованную коллекцию на aelprod.ru. Копия хранится до удаления или 365 дней без синхронизации.'),action('Ключ сохранён · включить',async()=>{
    const r=await api('create',state.key,{data:await seal(state.doc,state.key)});
    if(r.revision!==1)throw err('Кабинет не подтверждён сервером.');
    online=true;conflict=false;store({...state,rev:1,dirty:false});close();notify('Синхронизация включена')
  },'primary'));
  else nodes.push(action('Готово',close,'primary'));
  sheet('Личный ключ',...nodes)
}
async function openProfile(key){
  const k=normalize(key),r=await api('read',k),doc=await unseal(r.data,k);
  if(!Number.isSafeInteger(r.revision)||r.revision<1)throw err('Не удалось открыть кабинет.');
  const apply=async combine=>{
    const joined=combine?merge(doc,state.doc):doc;
    if(encoder.encode(JSON.stringify(joined)).length>293000)throw err('Слишком много данных для объединения.');
    online=true;linked=false;conflict=false;
    store({key:k,rev:r.revision,dirty:combine,doc:joined});close();go('book');if(combine)await autoSync();await access()
  };
  if(state.doc.items.length||state.doc.name)sheet('Вход в кабинет',note('Найдено ссылок: '+doc.items.length+'. Открытие заменит текущую локальную копию. Сохраните её заранее. При объединении у совпадающих ссылок сохранятся названия из нового кабинета.'),action('Объединить коллекции',()=>apply(true),'primary'),action('Заменить локальную копию',()=>apply(false),'secondary'),action('Отмена',close,'plain'));
  else await apply(false)
}
async function manualSync(){
  if(!state.rev)return keyView(true);
  try{await sync();await access();notify('Коллекция обновлена')}
  catch(e){
    if(e.reason==='changed'){
      conflict=true;render();sheet('Две версии',note('Текущая версия хранится на этом устройстве. Сохраните копию перед загрузкой версии с сервера. При объединении вернутся удалённые на одном из устройств записи.'),action('Сохранить копию',backup,'secondary'),action('Сравнить и выбрать',()=>openProfile(state.key),'primary'))
    }else if(e.reason==='unknown'){
      confirmBox('Нет копии на сервере','Продолжить локально с новым ключом? Ссылки на устройстве сохранятся.','Оставить на устройстве',()=>{store({...fresh(),doc:state.doc});linked=false;conflict=false;close();render()})
    }else throw e
  }
}
function download(name,url){
  const a=el('a');a.download=name;a.href=url;document.body.append(a);a.click();a.remove()
}
async function backup(){
  const raw=JSON.stringify({format:'AELITA-Links-1',data:await seal(state.doc,state.key)});
  if(app)await native('save',raw);
  else{const url=URL.createObjectURL(new Blob([raw],{type:'application/json'}));download('AELITA-Links.aelita',url);setTimeout(()=>URL.revokeObjectURL(url),20000)}
  notify('Для восстановления нужен личный ключ')
}
function importFile(raw){
  let b;try{b=JSON.parse(raw)}catch{}
  if(!b||b.format!=='AELITA-Links-1'||typeof b.data!=='string'||b.data.length>410000)throw err('Выберите резервную копию «АЭЛИТА · Ссылки».');
  ask('Открыть копию','Введите личный ключ, с которым был сохранён файл.','','Открыть',async v=>{
    const doc=await unseal(b.data,normalize(v));
    confirmBox('Добавить ссылки','В копии '+doc.items.length+' ссылок. Совпадающие записи сохранят текущие названия. Ключ текущего кабинета не изменится.','Добавить',async()=>{await change(d=>Object.assign(d,merge(d,doc)));close();go('book');notify('Копия добавлена')})
  },true)
}
function employee(){
  if(linked)return confirmBox('Отвязать CREW','Связь с рабочим кабинетом и переданный черновик будут удалены.','Отвязать',async()=>{await api('unlink');linked=false;close();render()});
  if(!state.rev)return confirmBox('Подключение CREW','Сначала включите синхронизацию. Затем вернитесь в раздел «Для сотрудников» и введите одноразовый код из CREW.','Включить синхронизацию',()=>keyView(true));
  ask('Связь с CREW','В боте @aelita_crew_bot откройте /stats → «Открыть статистику» → «Мои ссылки и CREW». Получите код и введите его в течение 10 минут. Никому не передавайте личный ключ.','','Связать',async v=>{
    const r=await api('pair',state.key,{pin:v.replace(/[\s-]/g,'').toUpperCase()});if(!r.linked)throw err('Связь не подтверждена.');
    linked=true;render();close();notify('Кабинет связан с CREW')
  },true);
  $('contents').append(action('Открыть CREW',()=>ext(refs.crew),'secondary'))
}

function clock(v){return new Date(v).toLocaleDateString(window.AelitaUI?.en?'en-GB':'ru-RU',{day:'numeric',month:'short'})}
function tagged(){
  const raw=$('url').value.trim(),values={};for(const k of UTM.keys)values[k]=$(k).value;
  return UTM.build(raw,values)
}
function existing(raw){
  if(codePattern.test(raw))return raw;
  const m=raw.match(/^(?:https?:\/\/)?(?:aelprod\.ru|aelprod-aelita-production\.msk1\.amvera\.tech)\/(?:check\/)?([a-z0-9][a-z0-9-]{0,47})\/?(?:[?#].*)?$/);
  return m&&m[1]
}
function refreshForm(){
  const on=$('tags').checked;$('tagform').hidden=!on;
  $('shorten').firstElementChild.textContent=existing($('url').value.trim())?'Проверить и сохранить':'Сократить';
  $('paste').setAttribute('aria-label',$('url').value?'Очистить адрес':'Вставить ссылку');
  $('paste').replaceChildren(icon($('url').value?'close':'paste'));
  if(on){
    try{$('tagpreview').textContent=tagged();$('copylong').hidden=false}
    catch(e){$('tagpreview').textContent=e.message;$('copylong').hidden=true}
    for(const b of document.querySelectorAll('[data-channel]')){
      const [s,m]=UTM.presets[b.dataset.channel];
      b.setAttribute('aria-pressed',String($('utm_source').value===s&&$('utm_medium').value===m))
    }
  }
}
function preset(name){[$('utm_source').value,$('utm_medium').value]=UTM.presets[name];refreshForm()}
function inject(raw){
  if(!raw)return;
  const url=raw.trim().match(/https?:\/\/[^\s<>]+/i)?.[0]||raw.trim();
  const apply=()=>{close();go('new');$('create').reset();$('url').value=url;$('problem').hidden=true;refreshForm()};
  if($('url').value&&$('url').value!==url)confirmBox('Заменить черновик','В форме уже есть адрес. Открыть переданную ссылку вместо него?','Заменить',apply);else apply()
}
function linkError(status){
  const messages={400:'Адрес отклонён. Проверьте ссылку и параметры.',403:'Нет доступа к выпуску ссылки.',404:'Такого кода нет.',410:'Переход по этой ссылке отключён.',429:'Слишком много запросов. Повторите через минуту.'};
  return err(messages[status]||'Сервис временно недоступен. Повторите позже.')
}
async function resolve(input,code){
  let html,confirmed;
  if(app){
    const reply=JSON.parse(await native(code?'check':'shorten',code||input));
    if(reply.status!==200)throw linkError(reply.status);
    html=reply.html;confirmed=reply.code;
  }else{
    const r=code?await fetchBound('/check/'+code,{}):await fetchBound('/api/shorten',{method:'POST',body:new URLSearchParams({link:input}),referrerPolicy:'same-origin'});
    if(!r.ok)throw linkError(r.status);
    const parsed=new URL(r.url);if(parsed.origin!==location.origin)throw err('Не удалось подтвердить домен.');
    confirmed=parsed.pathname.match(/^\/check\/([a-z0-9-]+)$/)?.[1];html=await r.text()
  }
  if(!confirmed||!codePattern.test(confirmed)||code&&confirmed!==code)throw err('Код не подтверждён сервером.');
  const result=new DOMParser().parseFromString(html,'text/html');
  const dest=result.querySelector('p.target')?.textContent?.trim();
  const actual=result.querySelector('#public-short-url')?.value;
  if(!actual||!dest||!/^https?:\/\//i.test(dest))throw err('Сервис не подтвердил адрес.');
  const share=new URL(actual);
  if(!([origin,location.origin].includes(share.origin))||!codePattern.test(share.pathname.slice(1)))throw err('Короткий адрес не подтверждён.');
  return {code:code||share.pathname.slice(1),url:dest};
}
async function create(){
  const raw=$('url').value.trim(),title=$('title').value.trim(),code=existing(raw);
  if(!raw||raw.length>1600)throw err('Проверьте длину адреса.');
  if(code&&$('tags').checked)throw err('Для UTM-меток укажите исходный адрес.');
  const input=$('tags').checked?tagged():raw;
  if(!code)UTM.parse(input);
  const btn=$('shorten');btn.disabled=true;btn.firstElementChild.textContent='Проверяем…';
  const signature=JSON.stringify(Array.from($('create').querySelectorAll('input'),x=>[x.value,x.checked]));
  try{
    const found=await resolve(input,code);
    const same=state.doc.items.find(r=>r.code===found.code);
    const item={...found,title:title||same?.title||'',time:Date.now(),star:same?.star||false};
    try{
      await change(d=>{
        d.items=d.items.filter(x=>x.code!==item.code);
        if(d.items.length>=300)throw err('В кабинете 300 ссылок. Удалите лишние записи.');
        d.items.unshift(item)
      })
    }catch(e){openItem(item,'Ссылка готова',e.message);return}
    if(signature===JSON.stringify(Array.from($('create').querySelectorAll('input'),x=>[x.value,x.checked])))$('create').reset();
    openItem(item,same?'Уже в коллекции':code?'Ссылка добавлена':'Ссылка готова')
  }finally{btn.disabled=false;refreshForm()}
}
function saveQR(canvas,code){
  const png=canvas.toDataURL('image/png');
  if(app)return native('image',JSON.stringify({code,data:png.split(',')[1]}));
  download('aelprod-'+code+'.png',png)
}
function qr(item){
  const link=prefix+item.code,qr=qrcode(0,'M');qr.addData(link,'Byte');qr.make();
  const n=qr.getModuleCount(),canvas=el('canvas'),scale=16;canvas.width=canvas.height=(n+8)*scale;
  const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.fillStyle='black';
  for(let y=0;y<n;y++)for(let x=0;x<n;x++)if(qr.isDark(y,x))ctx.fillRect((x+4)*scale,(y+4)*scale,scale,scale);
  canvas.setAttribute('aria-label','QR-код для '+link);
  sheet('QR-код',canvas,el('div',host+'/'+item.code,'url'),action('Сохранить PNG',()=>saveQR(canvas,item.code),'primary'),action('К ссылке',()=>openItem(item),'secondary'))
}
function favor(code){return change(d=>{const x=d.items.find(r=>r.code===code);if(x)x.star=!x.star})}
function openItem(item,label,warning){
  const link=prefix+item.code;
  const bar=el('div','','actionbar');
  bar.append(action('Копировать',()=>copy(link),'','copy'),action('Поделиться',()=>share(link),'','share'),action('QR-код',()=>qr(item),'','qr'));
  const fields=[el('div',host+'/'+item.code,'url'),el('div',item.url,'full'),bar];
  if(warning)fields.push(el('p','История не сохранена. '+warning,'error'));
  fields.push(action('Проверить назначение',()=>ext(prefix+'check/'+item.code)));
  if(!warning){
    fields.push(action(item.star?'Убрать из избранного':'В избранное',async()=>{await favor(item.code);close()}),
      action('Переименовать',()=>ask('Название','Видно только в вашей коллекции.',item.title,'Сохранить',async name=>{await change(d=>d.items.find(x=>x.code===item.code).title=name);close()})));
    if(linked)fields.push(action('Передать в CREW',()=>confirmBox('Передать в CREW','Код '+item.code+' заменит предыдущий черновик в вашем рабочем кабинете. Личное название не передаётся.','Передать',async()=>{
      const r=await api('stage',state.key,{code:item.code});
      if(!r.staged)throw err('Черновик не подтверждён.');
      sheet('Черновик передан',note('Откройте /stats в CREW и выберите «Мои ссылки и CREW». Для выпуска от команды потребуется рабочий вход.'),action('Открыть CREW',()=>ext(refs.crew),'primary'),action('Готово',close,'secondary'))
    })));
    fields.push(action('Убрать из коллекции',()=>confirmBox('Убрать ссылку','Сам адрес останется доступен по коду. Удалится только запись из вашей коллекции.','Убрать',async()=>{await change(d=>{d.items=d.items.filter(x=>x.code!==item.code)});close();notify('Убрано из коллекции')}),'row danger'))
  }
  sheet(label||item.title||'Короткая ссылка',...fields);if(!label&&item.title)$('modal-title').translate=false;
}
function paint(where,rows,empty){
  const node=$(where);node.replaceChildren();
  if(!rows.length){
    const message=el('div','','empty');message.append(icon('book'),el('p',empty));node.append(message);return
  }
  const frag=document.createDocumentFragment();
  for(const item of rows){
    const entry=el('div','','entry'),details=action('',()=>openItem(item),'item');
    const savedTitle=el('span',item.title||new URL(item.url).hostname);savedTitle.translate=false;details.append(savedTitle,el('small',host+'/'+item.code+'  ·  '+clock(item.time)));
    const copyLink=action('',()=>copy(prefix+item.code),'icon','copy');copyLink.setAttribute('aria-label','Копировать '+item.code);
    const star=action('',()=>favor(item.code),'icon','star');star.setAttribute('aria-label',item.star?'Убрать из избранного':'В избранное');star.setAttribute('aria-pressed',String(item.star));
    entry.append(details,star,copyLink);frag.append(entry)
  }
  node.append(frag)
}
function render(){
  const {name,items}=state.doc;
  $('who').translate=!name;$('my-name').translate=!name;
  $('who').textContent=name||(state.rev?'Мой кабинет':'На устройстве');
  $('signal').dataset.state=state.dirty?'dirty':state.rev&&online?'online':'local';
  $('my-name').textContent=name||'Мой кабинет';
  $('numbers').textContent='Ссылок · '+items.length+'     /     В избранном · '+items.filter(x=>x.star).length;
  $('sync-label').textContent=state.rev?(conflict?'На другом устройстве есть изменения. Выберите версию.':state.dirty?'Есть локальные изменения. Синхронизируйте перед выходом.':online===false?'Нет соединения. Показана последняя сохранённая копия.':'Синхронизация включена. Для входа с другого устройства нужен личный ключ.'):'Пока только на этом устройстве. Включите синхронизацию, чтобы открыть ссылки на другом телефоне или компьютере.';
  $('linkup').textContent=state.rev?(conflict?'Выбрать версию':'Синхронизировать'):'Включить синхронизацию';
  $('signin').hidden=!!state.rev;$('drop').hidden=!state.rev;
  $('exit').textContent=state.rev?'Выйти на этом устройстве':'Очистить кабинет на устройстве';
  $('staff-note').textContent=linked?'Связь с CREW подтверждена. Передать одну ссылку можно из её карточки.':'Вход по одобрению через /stats. Для связи с CREW включите синхронизацию и получите одноразовый код в рабочих отчётах.';
  $('pairing').textContent=linked?'Отвязать CREW':'Связать с CREW';
  $('favs').setAttribute('aria-pressed',String(starOnly));
  const q=$('search').value.toLowerCase().trim();
  const filtered=items.filter(x=>(!starOnly||x.star)&&[x.title,x.url,prefix+x.code].some(v=>{let s=v;try{s+=' '+decodeURIComponent(v)}catch{}return s.toLowerCase().includes(q)}));
  $('total').textContent='Найдено · '+filtered.length;
  paint('recent',items.slice(0,3),'Здесь появятся созданные и сохранённые ссылки.');
  paint('library',filtered,q?'Попробуйте другое название, адрес или метку.':starOnly?'Отметьте ссылку звёздочкой, чтобы быстро её найти.':'Создайте первую ссылку или вставьте готовый код aelprod.ru.')
}
function go(next){
  page=next;for(const screen of document.querySelectorAll('.screen'))screen.hidden=screen.id!==page;
  for(const btn of document.querySelectorAll('nav button')){btn.removeAttribute('aria-current');if(btn.dataset.go===next)btn.setAttribute('aria-current','page')}
  const labels={new:['Короткие ','ссылки'],book:['Мои ','ссылки'],me:['Личный ','кабинет']};
  $('page-title').replaceChildren(document.createTextNode(labels[page][0]),el('em',labels[page][1]));
  render();window.scrollTo(0,0)
}
window.aelitaBack=()=>{
  if(busy)return true;
  if($('sheet').open){close();return true}if(page!=='new'){go('new');return true}return false
};
window.aelitaShared=value=>{if(!busy)inject(value);else notify('Завершите текущее действие и повторите передачу.')};
function init(){
  restoreLocal();
  for(const btn of document.querySelectorAll('[data-go]'))btn.onclick=()=>go(btn.dataset.go);
  for(const btn of document.querySelectorAll('[data-channel]'))btn.onclick=()=>preset(btn.dataset.channel);
  $('close').onclick=()=>{if(!busy)close()};
  $('sheet').oncancel=e=>{if(busy)e.preventDefault()};
  $('sheet').addEventListener('close',()=>{if(!$('sheet').open)$('contents').replaceChildren()});
  $('create').onsubmit=e=>{e.preventDefault();run(create)};
  $('url').oninput=()=>{$('problem').hidden=true};
  $('create').addEventListener('input',refreshForm);
  $('tags').onchange=()=>{
    if($('tags').checked){
      if(!$('utm_source').value)preset('telegram');
      try{const orig=UTM.parse($('url').value);for(const [k,v] of Object.entries(orig.tags))$(k).value=v}catch{}
    }refreshForm()
  };
  $('paste').onclick=()=>run(async()=>{
    if($('url').value)$('url').value='';
    else try{const v=app?await native('paste'):await navigator.clipboard.readText();if(!v)throw Error();$('url').value=v.trim()}catch{throw err('Нажмите и удерживайте поле адреса, затем выберите «Вставить».')}
    $('url').focus();refreshForm()
  });
  $('copylong').onclick=()=>run(()=>copy(tagged()));
  $('favs').onclick=()=>{starOnly=!starOnly;render()};
  $('search').oninput=render;
  $('rename').onclick=()=>ask('Имя в кабинете','Можно указать псевдоним или оставить поле пустым.',state.doc.name,'Сохранить',async v=>{
    if(v.length>42)throw err('Используйте до 42 символов.');await change(d=>d.name=v);close()
  });
  $('linkup').onclick=()=>run(manualSync);
  $('signin').onclick=()=>ask('Вход по ключу','Введите личный ключ с другого устройства. Код сотрудника для этого не подходит.','','Открыть кабинет',openProfile,true);
  $('reveal').onclick=()=>keyView();$('export').onclick=()=>run(backup);
  $('restore').onclick=()=>{if(app)run(async()=>importFile(await native('restore')));else $('backup').click()};
  $('backup').onchange=()=>run(async()=>{const f=$('backup').files[0];$('backup').value='';if(!f)return;if(f.size>450000)throw err('Файл слишком большой.');importFile(await f.text())});
  $('exit').onclick=()=>confirmBox('Удалить локальную копию?',(state.dirty?'Есть несинхронизированные изменения. ':'')+'Сохраните файл и личный ключ. Несохранённые данные на этом устройстве будут потеряны. Облачная копия сохранится, если она была создана.','Очистить и выйти',()=>{linked=false;online=null;conflict=false;starOnly=false;$('search').value='';$('create').reset();refreshForm();store(fresh());close();go('new')});
  $('drop').onclick=()=>confirmBox('Удалить с сервера?', 'Облачная копия и привязка CREW удалятся. На этом устройстве ссылки сохранятся с новым личным ключом.','Удалить с сервера',async()=>{
    const r=await api('delete',state.key,{revision:state.rev});if(!r.deleted)throw err('Удаление не подтверждено.');
    linked=false;online=null;conflict=false;store({...fresh(),doc:state.doc});close();notify('Облачная копия удалена.')
  });
  $('pairing').onclick=()=>run(employee);
  for(const [id,url] of Object.entries(refs))$(id).onclick=()=>run(()=>ext(url));
  if(app)$('edition').textContent='Android · 1.0';
  if(!app)window.addEventListener('storage',e=>{if(e.key===STORE||!e.key){if(busy){notify('Кабинет изменился в другой вкладке. Обновите страницу.');return}close();restoreLocal();linked=false;render();notify('Кабинет обновлён в другой вкладке')}});
  const toAdd=new URLSearchParams(location.search).get('add');
  if(toAdd&&codePattern.test(toAdd)){$('url').value=prefix+toAdd;history.replaceState(null,'',location.pathname)}
  refreshForm();go('new');
  if(state.rev)run(async()=>{await autoSync();await access()});
  if(app){const v=app.take();if(v)inject(v)}
}
try{init()}catch(e){$('shorten').disabled=true;message(e)}
})();
