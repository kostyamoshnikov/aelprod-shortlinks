/* Read aloud 1.0 · Public articles and fixed interface instructions. No autoplay or tracking. */
(() => {
  'use strict';
  if (!window.customElements || customElements.get('page-narrator') || document.querySelector('theatre-reader')) return;
  const entry=document.currentScript;
  const kind=entry?.getAttribute('data-guide')||'';
  const pageLang=()=>document.documentElement.lang || (/\/en\/|[?&]lang=en\b/i.test(location.href)?'en':'ru');
  const guides={
    desk:['Пульт. Выберите проект или воспользуйтесь поиском. В технических проверках откройте раздел доступности, чтобы посмотреть результаты проверки озвучки.','Project dashboard. Select a project or use search. Open Accessibility in technical checks to see the read-aloud results.'],
    finance:['Финансы. Закрытый кабинет. Для входа введите логин и пароль. Доступ предоставляет владелец проекта.','Finance. Private workspace. Enter your username and password to sign in. The project owner can provide access.'],
    random:['Рандомайзер. Выберите режим. Для розыгрыша вставьте список, по одному участнику в строке. Проверьте настройки и нажмите «Выбрать победителя».','Randomizer. Choose a mode. For a giveaway, enter one participant per line. Check your settings and select Pick a winner.'],
    replica:['Реплика. Студия стикеров. Загрузите фото или выберите персонажа. Настройте кадр, текст и стиль. Проверьте результат в предпросмотре. Ваши коллекции доступны в разделе «Мои наборы».','Replika. Sticker studio. Upload a photo or choose a character. Adjust the crop, text and style. Preview your sticker. Find your collections under My packs.'],
    media:['Медиа. Личная медиатека. Сохраните ссылку или выберите раздел для поиска по коллекции. Для доступа к своей медиатеке откройте приложение из бота в Телеграме.','Media. Personal library. Save a link or select a section to search your collection. Open the app from the Telegram bot to access your library.'],
    crew:['Аэлита. Команда. Выберите доступный рабочий раздел. Для доступа к личным данным используйте свой подтверждённый аккаунт.','Aelita Crew. Choose an available workspace. Use your verified account to access personal information.'],
    links:['Аэлита Линкс. Вставьте адрес страницы и нажмите «Сократить». Дополнительные инструменты позволяют сделать QR-код и добавить метки для статистики.','Aelita Links. Paste a web address and select Shorten. Additional tools let you make a QR code or add tracking tags.'],
    account:['Личный кабинет. Для входа используйте предложенный на экране способ авторизации. Не сообщайте другим людям коды подтверждения.','Account. Use the sign-in options shown on screen. Keep your verification codes private.'],
    checkout:['Билеты и заказы. Проверьте выбранное событие и условия заказа. Заполните обязательные поля и проверьте данные перед подтверждением.','Tickets and orders. Check your event and order terms. Complete the required fields and review your details before confirming.'],
    staff:['Рабочий кабинет. Выберите раздел в меню. Если требуется вход, воспользуйтесь своей учётной записью.','Team workspace. Choose a section from the menu. Use your own account if prompted to sign in.'],
    tools:['Выберите нужное действие на экране. Для перехода между элементами с клавиатуры используйте клавишу Таб.','Choose an action on screen. Use Tab to move between controls with a keyboard.']
  };
  // Only predefined phrases may leave a workspace. Never collect field values or dynamic records.
  const allowed=['Главная','Home','Профиль','Profile','Войти','Sign in','Выйти','Sign out','Поиск','Search','История','History','Помощь','Help','Сохранить','Save','Отменить','Undo','Отмена','Cancel','Закрыть','Close','Как пользоваться','How to use','Открыть','Open','Настройки','Settings','Текст','Text','Фото','Photo','Стиль','Style','Предпросмотр','Preview','Загрузить фото','Upload photo','Мои наборы','My packs','Мои ссылки','My links','Сократить','Shorten','Вставить','Paste','Импорт','Import','Пример','Example','Список','List','Розыгрыш','Giveaway','Числа','Numbers','Перемешать','Shuffle','Команды','Teams','Выбрать победителя','Pick a winner','Как это работает','How it works','Добавить ссылку','Add link','Афиша','Билеты','Tickets','Проекты','Projects','Проверить сейчас','Check now','Скачать APK','Download APK','Админка','CRM','Календарь','Calendar','Мои треки','My tracks','Подборки','Collections','Избранное','Favourites','Назад','Back','Далее','Next','Продолжить','Continue','Экспорт','Export'];
  const restricted=kind || (/\/(?:admin|account|kabinet|ticket|tickets-buy|ticket-refund|tickets-scan|events-scan|login|me|checkout|matrix-online|event-online|online-invitation|sale-notice|payment|order|profile|crm|private)(?:[/.]|$)/i.test(location.pathname)?'tools':'');
  function guide(en){
    const labels=new Set();
    for(const node of document.querySelectorAll('button,a,summary,[role=tab],h1,h2')){
      if(node.closest('[aria-hidden=true],[hidden],[inert],[data-private],[contenteditable],dialog,form')||!node.getClientRects().length)continue;
      const label=tidy(node.getAttribute('aria-label')||node.innerText);
      const safe=allowed.find(s=>s===label);
      if(safe&&(/[а-яё]/i.test(safe)!==en||safe==='CRM'))labels.add(safe);
    }
    const parts=[{title:en?'How to use this page':'Как пользоваться страницей',lines:[(guides[restricted]||guides.tools)[en?1:0]]}];
    if(labels.size)parts.push({title:en?'On this screen':'На этом экране',lines:Array.from(labels)});
    return parts.map(row=>({...row,clips:row.lines.flatMap(s=>fragments(s,en))}));
  }
  const skip = [
    'script','style','template','noscript','iframe','video','audio','svg','canvas','dialog',
    'nav','form','label','input','textarea','select','option','output','[contenteditable]',
    '[aria-hidden=true]','[hidden]','[inert]','[role=alert]','[role=status]','[role=dialog]',
    'page-narrator','[role=textbox]','[aria-live]','[data-user]','[data-personal]','[data-sensitive]','[data-secret]','[autocomplete]','.user-info','.user-menu','.profile','.cart','.personal','.payment','.orders','.auth','.login','.ticket-code','.toast','.cookie-banner','.cookie-notice','.modal','[data-no-speech]','[data-private]','[data-reader-ignore]','theatre-reader',
    'button:not(.dateRow):not(.picture):not(.chronBar):not([data-read-aloud])',
    '#mobile-offer','.actions','.counter','.k-tools','.tools-row','.mo-row','.filters',
    '.chronNav','.chronFoot','.visitorLinks','.pathLine','.copyPerson','.workLinks',
    '.tabs','.thumbs','.dock','.preview','.sampleProfile','.development-credit','.share',
    'a[download]','a[href*="simulator"]','.more:not([href*="maps"])','.k-button',
    '.backteam','.cta','.ctas','.jump','.k-eyebrow','.controls','.sr-only','.visually-hidden','.initials','.photo-counter'
  ].join(',');
  const tidy = value => String(value||'').replace(/[\u00ad\u200b]/g,'').replace(/\s+/gu,' ').trim();
  function heading(el){
    const c=el.cloneNode(true);
    c.querySelectorAll(skip).forEach(n=>n.remove());
    c.querySelectorAll('br').forEach(n=>n.replaceWith(' '));
    return tidy(c.textContent);
  }
  const fragments = (s,en) => {
    const parts=[];
    let tail=tidy(s).replace(/[→↗↓↑←＋]/g,'').replace(/\s+[·|/]\s+/g,', ').trim();
    if (!en) tail=tail.replace(/А\.\s*П\.\s*Чехова/gu,'Антона Павловича Чехова')
      .replace(/А\.\s*П\.\s*Чехов/gu,'Антон Павлович Чехов')
      .replace(/стр\.\s*(?=\d)/gu,'строение ').replace(/МСК/gu,'по московскому времени');
    if (!/[\p{L}\p{N}]/u.test(tail)) return parts;
    while (tail.length>145) {
      const prefix=tail.slice(0,146);
      let cut=Math.max(...['. ','! ','? ','… '].map(p=>prefix.lastIndexOf(p)))+1;
      if(cut<45) cut=Math.max(prefix.lastIndexOf(', '),prefix.lastIndexOf(' — '))+1;
      if(cut<45) cut=prefix.lastIndexOf(' ');
      if(cut<=0) cut=144;
      if(/[\uD800-\uDBFF]/.test(tail[cut-1])) --cut;
      parts.push(tail.slice(0,cut).trim()); tail=tail.slice(cut).trim();
    }
    if(tail) parts.push(tail);
    return parts;
  };

  // Rebuild from the currently displayed edition and filters, only on explicit open.
  function chapters(host,en,photos){
    if(restricted)return guide(en);
    const modal=null;
    const roots=Array.from(document.querySelectorAll('main, [role=main], body > section, body > article, footer#contacts'))
      .filter(el=>!el.parentElement.closest('main,[role=main],section,article,'+skip));
    if(!roots.length)roots.push(document.body);
    const out=[];
    const first=en?'Introduction':'Вступление';
    let part={title:first,lines:[]},line='',lastImage='';
    function finish(){
      const value=tidy(line).replace(/ +([.,!?;:»])/g,'$1').replace(/« +/g,'«').replace(/ +’s/g,'’s');line='';
      if(!value||value===part.lines.at(-1))return;
      if(fragments(value,en).length)part.lines.push(value);
    }
    function section(name){
      finish();
      if(part.lines.length)out.push(part);
      part={title:tidy(name)||first,lines:[]};
    }
    function walk(node){
      if(node.nodeType===3){line+=node.nodeValue;return}
      if(node.nodeType!==1||node.matches(skip))return;
      const style=getComputedStyle(node);
      if(style.display==='none'||style.visibility==='hidden'||style.visibility==='collapse')return;
      if(node.tagName==='IMG'){
        const alt=tidy(node.alt);
        if(alt===tidy(node.closest('figure')?.querySelector('figcaption')?.textContent))return;
        if(photos&&alt&&alt!==part.title&&alt!==lastImage&&!/^(?:logo|логотип|портрет|фото|photo)$/i.test(alt)){
          finish();lastImage=alt;
          part.lines.push((en?'Image. ':'Изображение. ')+alt);
        }
        return;
      }
      if(node.tagName==='BR'){line+=' ';return}
      const h=node.matches('h1,h2');
      const block=h||node.matches('article,section,div,p,h3,h4,h5,h6,dt,dd,li,ul,ol,figure,figcaption,dl,details,summary,blockquote,tr,caption,.dateRow,.picture,.chronBar,.directoryRow,.staffrow,.stories a,.people a,.creditNames a')||/^(grid|flex|block|list-item)$/.test(style.display);
      if(block)finish();
      if(node.matches('#afisha[aria-label]')){
        const label=node.getAttribute('aria-label');
        section(label);line=label;finish();
      }
      if(node.tagName==='ARTICLE' && node.closest('.journal') && node.querySelector('h2')){
        section(heading(node.querySelector('h2')));
      }
      if(h){
        let title=heading(node);
        if(!title)return;
        if(node.tagName==='H1' && !out.length && part.title===first){
          part.title=title;
          part.lines=part.lines.filter(l=>l!==title&&l!==(en?'Image. ':'Изображение. ')+title);
          part.lines.unshift(title);
          return;
        }
        else if(!node.closest('#afisha[aria-label],.journal article')) section(title);
        line=title;finish();return;
      }
      if(node.tagName==='DETAILS'&&!node.open){
        const summary=node.querySelector('summary');
        if(summary)walk(summary);
      }else{
        const spaced=node.matches('a,span,b,strong,small,time,em,td,th');
        if(spaced)line+=' ';
        for(const child of node.childNodes)walk(child);
        if(spaced)line+=' ';
      }
      if(block)finish();
    }
    for(const root of roots) {
      if(root.matches('footer #contact'))section(en?'Contact':'Контакты');
      if(root===modal)Array.from(root.children).forEach(walk);else walk(root);
      finish();
    }
    if(part.lines.length)out.push(part);
    return out.map(p=>({...p,clips:p.lines.flatMap(s=>fragments(s,en))})).filter(p=>p.clips.length);
  }
  const css=`
  :host{display:block;color:inherit;min-width:0;width:100%;font:inherit;letter-spacing:normal;text-transform:none;text-align:left}
  *{box-sizing:border-box} [hidden]{display:none!important}
  .strip{display:flex;align-items:center;justify-content:center;gap:14px;max-width:var(--size, min(91%,1280px));margin:auto}
  .strip:before,.strip:after{content:"";flex:1;height:1px;background:currentColor;opacity:.17}
  button,select{font:inherit;letter-spacing:normal;text-transform:none;color:inherit;min-width:0;min-height:44px;cursor:pointer}
  button{border:1px solid var(--rule);border-radius:14px;background:none;padding:9px 13px;font-weight:600;display:flex;align-items:center;gap:9px;justify-content:center;overflow-wrap:anywhere}
  .opener{color:inherit;font-weight:600;font-family:inherit;font-size:max(.91rem,14px);line-height:1.35;border:0;padding:5px 10px}
  .opener svg{color:inherit;flex-shrink:0}
  .opener:hover{text-decoration:underline;text-underline-offset:4px}
  :focus-visible{outline:3px solid currentColor;outline-offset:3px}
  dialog{--bg:#181817;--fg:#fffaf0;--soft:#d1cec6;--rule:#605f59;color-scheme:dark;position:fixed;inset:0;margin:auto;max-width:none;width:min(34rem,calc(100vw - 20px));max-height:calc(100vh - 24px);max-height:calc(100dvh - 24px);background:var(--bg);color:var(--fg);border:1px solid var(--rule);box-shadow:0 20px 88px #0007;border-radius:22px;padding:clamp(16px,4vw,27px);font-weight:400;font-family:inherit;font-size:1rem;line-height:1.45;overflow:auto;overscroll-behavior:contain}
  dialog::backdrop{background:rgb(8 8 8 / .73)}
  dialog.light{--bg:white;--fg:#111;--rule:#666;--soft:#343434;color-scheme:light}
  dialog.blue{--bg:#d6edff;--fg:#002659;--soft:#123560}
  dialog.dark{--bg:black;--fg:white;--rule:#999;--soft:#eee}
  dialog button:hover,summary:hover{background:color-mix(in srgb,currentColor 10%,transparent)}
  dialog button[disabled]{opacity:.47;cursor:default}
  .head,.foot,.opts{display:flex;align-items:center;gap:12px;justify-content:space-between;flex-wrap:wrap}
  h2{margin:0;font:inherit;font-size:1.35rem;font-weight:700;line-height:1.25}
  .close{font-size:.92rem;min-height:44px}
  label{display:block;margin-top:14px;color:var(--soft);font-size:max(.9rem,14px);font-weight:500;min-width:0}
  select{display:block;width:100%;color:var(--fg);border:1px solid var(--rule);background:var(--bg);border-radius:10px;padding:9px 34px 9px 11px;appearance:none;font-size:1rem;text-overflow:ellipsis}
  .sel{position:relative;display:block;margin-top:4px}
  .sel:after{content:"";position:absolute;right:16px;top:calc(50% - 6px);height:7px;width:7px;border:solid currentColor;border-width:0 2px 2px 0;transform:rotate(45deg);pointer-events:none}
  .opts label{flex:1 1 11rem}.opts label:first-child{flex:1 1 8rem}
  .controls{display:flex;gap:9px;flex-wrap:wrap;margin:15px 0 10px}
  .controls button{flex:1 1 6rem;min-height:48px}
  .controls .main,.controls .main:hover{flex:2 1 11rem;background:var(--fg);color:var(--bg);outline-color:var(--fg)}
  .step{flex:1;min-width:6.4rem}
  .check{display:flex;align-items:center;gap:10px;cursor:pointer;min-height:44px;margin:6px 0 0}
  input{width:20px;height:20px;flex:none;accent-color:var(--fg)}
  .hint,.pos,.status{font-size:max(.9rem,14px);color:var(--soft);margin:8px 0;overflow-wrap:anywhere}
  .status{color:var(--fg);font-weight:600}
  .now{margin:13px 0;font-size:1.06rem;line-height:1.5;overflow-wrap:anywhere;max-height:8.5em;overflow:auto}
  .track{height:4px;border-radius:10px;background:var(--rule);overflow:hidden}.track div{height:100%;background:var(--fg)}
  details{margin-top:12px;border-top:1px solid var(--rule)}
  summary{cursor:pointer;padding:12px 0;min-height:44px;font-weight:600}
  .copy{overflow-wrap:anywhere;line-height:1.65}
  .copy p{margin:0 0 .85em}
  @media(max-width:440px){.controls .main,.controls .main:hover{flex-basis:100%}.opts{gap:0}.opts label{flex-basis:100%}.head{gap:5px}h2{font-size:1.14rem}.step{font-size:.94rem;padding:8px}}
  :host{position:fixed;left:max(12px,env(safe-area-inset-left));bottom:calc(16px + env(safe-area-inset-bottom,0px) + var(--reader-lift,0px));z-index:1020;width:auto;max-width:calc(100vw - 24px);font:500 16px/1.35 system-ui,sans-serif;pointer-events:none}
  .strip{max-width:none;gap:0;pointer-events:auto}.strip:before,.strip:after{display:none}
  dialog{pointer-events:auto}
  .opener{background:#181818;color:white;border:1px solid #fff9;border-radius:32px;min-width:46px;min-height:46px;box-shadow:0 2px 9px #0003;padding:10px 16px;font-size:15px;line-height:1.35}
  .opener:focus-visible{outline:3px solid #1476e3;outline-offset:3px}
  :host([compact]) .opener{padding:10px}
  :host([compact]) .opener span{display:none}
  :host([editing]) .strip{display:none}
  @media(forced-colors:active){button,select{border:1px solid ButtonText}.controls .main{outline-color:Highlight}.track div{background:Highlight}}
  `;
  const wave='<svg aria-hidden="true" focusable="false" width="23" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.1" stroke-linecap="round"><path d="M2 10v4m4-8v12m4-15v18m4-14v10m4-12v14m4-10v6"/></svg>';
  const settings={rate:1,ru:'',en:'',photos:true};
  class PageNarrator extends HTMLElement {
    connectedCallback(){
      if(!this.shadowRoot)this.attachShadow({mode:'open'});
      this.init();
      this.langWatcher=new MutationObserver(()=>{if(this.locale!==pageLang()){this.pref='';this.init()}});
      this.langWatcher.observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    }
    disconnectedCallback(){this.langWatcher?.disconnect();this.clean?.()}
    init(){
      this.clean?.();
      this.locale=pageLang();
      const en=/^en/i.test(this.pref||this.locale), language=en?'en':'ru', t=(ru,eng)=>en?eng:ru;
      const root=this.shadowRoot;
      const picker=(id,label)=>'<label>'+label+'<span class="sel"><select id="'+id+'"></select></span></label>';
      const label=this.hasAttribute('scope')?t('Слушать раздел','Listen to this section'):t('Слушать страницу','Listen to this page');
      root.innerHTML=`
      <div class="strip"><button type="button" class="opener" aria-label="${label}" title="${label}" aria-haspopup="dialog">${wave}<span>${label}</span></button></div>
      <dialog aria-labelledby="reader-title">
        <div class="head"><h2 id="reader-title">${t('Чтение вслух','Read aloud')}</h2>${restricted?'<button class="swap" type="button">'+t("English","Русский")+"</button>":""}<button class="close">${t('Закрыть','Close')}</button></div>
        ${picker('chapter',t('Раздел','Section'))}
        <p class="pos"></p><div class="track" aria-hidden="true"><div></div></div>
        <p class="now" aria-live="off"></p>
        <div class="controls"><button autofocus class="main"></button><button class="stop">${t('Стоп','Stop')}</button></div>
        <div class="foot"><button class="step prev">${t('Назад','Previous')}</button><button class="step next">${t('Далее','Next')}</button></div>
        <p class="status" role="status" aria-atomic="true"></p>
        <div class="opts">${picker('rate',t('Скорость','Speed'))}${picker('voice',t('Голос','Voice'))}</div>
        <label class="check"><input type="checkbox">${t('Читать описания изображений','Read image descriptions')}</label>
        <p class="hint">${t('Читаются открытые разделы. Сетевой голос может передавать публичный текст службе синтеза речи.','Open sections are read. An online voice may send public text to the speech service.')}</p>
        <details><summary>${t('Текст раздела','Section text')}</summary><div class="copy"></div></details>
      </dialog>`;
      let styled=false;
      try{const sheet=new CSSStyleSheet();sheet.replaceSync(css);root.adoptedStyleSheets=[sheet];styled=true}catch{}
      if(!styled){const style=document.createElement('style');style.textContent=css;root.prepend(style)}
      this.setAttribute('translate','no');
      this.lang=language;
      const $=s=>root.querySelector(s), opener=$('.opener'), box=$('dialog'), play=$('.main'),
        stop=$('.stop'), prev=$('.prev'), next=$('.next'), photo=$('input'), rate=$('#rate'),
        voice=$('#voice'), chap=$('#chapter'), status=$('.status'), copy=$('.copy');
      let synth;try{synth=window.speechSynthesis}catch{} const capable=!!(synth?.speak&&window.SpeechSynthesisUtterance);
      const signal=new AbortController(), listen=(target,type,fn)=>target?.addEventListener?.(type,fn,{signal:signal.signal});
      let list=[],i=0,k=0,mode='idle',current=null,seq=0,timer,voices=[],word=0,previous=-1;
      const unavailable=t('Голос недоступен. Выберите другой голос или откройте текст раздела для экранного диктора.','Voice unavailable. Choose another voice or open the section text for your screen reader.');
      const notFound=t('Установите русский голос в настройках устройства или откройте текст раздела.','Install an English voice on your device or open the section text.');
      const noAPI=t('В этом браузере нет синтеза речи. Откройте текст раздела для экранного диктора.','Speech synthesis is unavailable in this browser. Open the section text for your screen reader.');
      const option=(node,name,value)=>node.add(new Option(name,value));
      for(const r of [.65,.8,1,1.15,1.3,1.5,1.75,2])option(rate,r.toLocaleString(language)+'×',r);
      rate.value=settings.rate;photo.checked=settings.photos;
      const key=v=>v.voiceURI||v.name;
      function updateVoices(){
        let all=[];
        try{all=synth?.getVoices()||[]}catch{}
        const neural=v=>/neural|natural|нейро|естествен/i.test(v.name);
        const score=v=>(v.localService?20:0)+(neural(v)?15:/premium|enhanced/i.test(v.name)?8:0)+(v.default?2:0)+(v.lang==='en-GB'?1:0);
        voices=all.filter(v=>v.lang.toLowerCase().split(/[-_]/)[0]===language).sort((a,b)=>score(b)-score(a));
        const active=settings[language];
        voice.replaceChildren();
        const local=t('устройство','device'), net=t('сеть','online');
        for(const v of voices)option(voice,v.name+' · '+(v.localService?local:net),key(v));
        if(!voices.length)option(voice,all.length||!capable?t('Нет голоса','No voice'):t('Системный','System'),'');
        if(voices.some(v=>key(v)===active))voice.value=active;
        voice.disabled=!voices.length;
        play.disabled=!list.length||!capable||!!(all.length&&!voices.length);
        if(play.disabled)status.textContent=!list.length?t('Нет доступного текста','No text available'):!capable?noAPI:notFound;
        else if([notFound,noAPI,unavailable].includes(status.textContent))status.textContent='';
      }
      function paint(){
        const row=list[i],reading=mode==='reading';
        play.textContent=reading?t('Пауза','Pause'):mode==='paused'?t('Продолжить','Resume'):mode==='end'?t('С начала','Replay'):t('Слушать','Play');
        stop.disabled=!reading&&mode!=='paused';prev.disabled=i<=0;next.disabled=i>=list.length-1;
        chap.disabled=!row;
        if(!row)return;
        chap.value=String(i);
        $('.pos').textContent=t('Раздел ','Section ')+(i+1)+t(' из ',' of ')+list.length+' · '+t('Фрагмент ','Passage ')+(k+1)+' / '+row.clips.length;
        $('.track div').style.width=((i+(k+(mode==='end'?1:0))/row.clips.length)/list.length*100)+'%';
        $('.now').textContent=row.clips[k];$('.now').scrollTop=0;
        if(previous!==i){
          previous=i;copy.replaceChildren();
          for(const line of row.lines){const p=document.createElement('p');p.textContent=line;copy.append(p)}
        }
      }
      function cancel(){
        seq++;clearTimeout(timer);
        if(current){current=null;try{synth.cancel()}catch{}}
      }
      function halt(message='',state='idle'){
        cancel();mode=state;
        if(state==='idle'){k=0;word=0}
        status.textContent=message;paint();
      }
      function speak(){
        cancel();
        if(!box.open||!list.length||play.disabled)return;
        const id=seq;
        mode='reading';status.textContent='';paint();
        const clip=list[i].clips[k],start=word;
        const fail=()=>{if(id===seq)halt(unavailable,'paused')};
        try{
          const u=current=new SpeechSynthesisUtterance(clip.slice(start));
          const selected=voices.find(v=>key(v)===voice.value);
          if(selected)u.voice=selected;
          u.lang=selected?.lang||(en?'en-GB':'ru-RU');u.rate=Number(rate.value);
          u.onboundary=e=>{if(id===seq&&e.name==='word'&&e.charIndex>0&&e.charIndex+start<clip.length)word=start+e.charIndex};
          u.onend=()=>{
            if(id!==seq||!current)return;
            clearTimeout(timer);current=null;word=0;
            if(k+1<list[i].clips.length)k++;
            else if(i+1<list.length){i++;k=0}
            else {halt(t('Чтение завершено','Reading complete'),'end');return}
            timer=setTimeout(()=>{if(id===seq)speak()},k===0?280:90);
          };
          u.onerror=fail;
          timer=setTimeout(fail,15000);
          u.onstart=()=>{if(id===seq){clearTimeout(timer);timer=setTimeout(fail,60000)}};
          synth.speak(u);
        }catch{fail()}
      }
      function jump(to){
        if(!list[to])return;
        const keep=mode==='reading';
        cancel();i=to;k=word=0;
        if(keep)speak();else{mode='idle';if(!play.disabled)status.textContent='';paint()}
      }
      const rebuild=preserve=>{
        const title=preserve?list[i]?.title:null;
        list=chapters(this,en,photo.checked);if(!list.length)list=guide(en);
        previous=-1;k=word=0;
        i=Math.max(0,list.findIndex(p=>p.title===title));
        chap.replaceChildren();list.forEach((v,n)=>option(chap,(n+1)+'. '+v.title,n));
        updateVoices();paint();
      }

      opener.onclick=()=>{
        mode='idle';status.textContent='';$('details').open=false;
        rate.value=settings.rate;photo.checked=settings.photos;
        box.className=document.documentElement.dataset.palette||'';
        rebuild(false);
        if(box.showModal)box.showModal();else box.setAttribute('open','');
        box.scrollTop=0;
        (play.disabled?(list.length?$('summary'):$('.close')):play).focus({preventScroll:true});
      };
      if(restricted){
        $('.check').hidden=true;
        $('.hint').textContent=t('Читаются только подсказки и названия действий. Личные данные и содержимое полей пропускаются.','Only instructions and action labels are read. Personal details and form entries are skipped.');
        $('.swap').onclick=()=>{close();this.pref=en?'ru':'en';this.init();this.shadowRoot.querySelector('.opener').click()};
      }
      play.onclick=()=>{
        if(mode==='reading'){halt(t('Пауза','Paused'),'paused');return}
        if(mode==='end')i=k=word=0;
        speak();
      };
      stop.onclick=()=>{halt(t('Остановлено','Stopped'));play.focus()};
      next.onclick=()=>{jump(i+1);if(next.disabled)prev.focus()};
      prev.onclick=()=>{jump(i-1);if(prev.disabled)next.focus()};
      chap.onchange=()=>jump(Number(chap.value));
      rate.onchange=()=>{settings.rate=Number(rate.value);if(mode==='reading')speak()};
      voice.onchange=()=>{settings[language]=voice.value;status.textContent='';if(mode==='reading')speak()};
      photo.onchange=()=>{settings.photos=photo.checked;halt();rebuild(true)};
      function close(){
        halt();
        if(box.open){if(box.close)box.close();else box.removeAttribute('open')}
        if(opener.isConnected)opener.focus({preventScroll:true});
      }
      $('.close').onclick=close;
      box.oncancel=e=>{e.preventDefault();close()};
      box.onclose=()=>{if(!box.open)cancel()};
      box.onkeydown=e=>{
        if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close()}
      };
      listen(synth,'voiceschanged',()=>{if(box.open)updateVoices()});
      listen(window,'pagehide',()=>{if(box.open)close()});
      listen(window,'hashchange',()=>{if(box.open)close()});
      listen(document,'visibilitychange',()=>{if(document.hidden&&mode==='reading')halt(t('Пауза','Paused'),'paused')});
      listen(document,'play',e=>{if(mode==='reading'&&e.target.matches?.('video,audio'))halt(t('Пауза','Paused'),'paused')});
      this.clean=()=>{signal.abort();cancel();if(box.open)box.close?.()};
    }
  }
  customElements.define('page-narrator',PageNarrator);
  function mount(){
    if(!document.body||document.querySelector('page-narrator,theatre-reader'))return;
    const host=document.createElement('page-narrator');
    document.body.append(host);
    const compact=()=>host.toggleAttribute('compact',scrollY>60 || innerWidth<560 || !!restricted);
    compact();
    window.addEventListener('scroll',compact,{passive:true});
    window.addEventListener('resize',compact,{passive:true});
    let pending=false;
    function fit(){
      pending=false;
      if(host.shadowRoot?.querySelector('dialog[open]'))return;
      // Leave space for bottom navigation, cookie notices and primary actions.
      const x=host.getBoundingClientRect().left+22;
      const under=(x,y)=>document.elementsFromPoint(x,y).some(n=>n!==host && (n.closest('a,button,input,textarea,select,[role=button]')||(['fixed','sticky'].includes(getComputedStyle(n).position)&&n.offsetHeight<innerHeight*0.42)));
      let lift=0;
      for(;lift<Math.min(190,innerHeight/2);lift+=48){
        const y=innerHeight-38-lift;
        if(![x,x+18,...(host.hasAttribute('compact')?[]:[x+70,x+145])].some(left=>[y-15,y,y+15].some(top=>under(left,top))))break;
      }
      host.style.setProperty('--reader-lift',lift+'px');
    }
    const queue=()=>{if(!pending){pending=true;requestAnimationFrame(fit)}};
    queue();window.addEventListener('load',queue);window.addEventListener('resize',queue);window.addEventListener('scrollend',queue,{passive:true});
    document.addEventListener('click',queue,{passive:true});
    if(window.ResizeObserver)new ResizeObserver(queue).observe(document.body);
    const focus=()=>host.toggleAttribute('editing',!!document.activeElement?.matches('input,textarea,select,[contenteditable=true]'));
    document.addEventListener('focusin',focus);
    document.addEventListener('focusout',()=>requestAnimationFrame(focus));
    new MutationObserver(()=>{if(!host.isConnected&&!document.querySelector('page-narrator,theatre-reader'))document.body.append(host)}).observe(document.body,{childList:true});
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mount,{once:true});else mount();
})();
