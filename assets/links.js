'use strict';
(() => {
  const $ = id => document.getElementById(id);
  const quick = $('link-entry'), form = quick || $('utm-form');
  const make = $('make-qr'), result = $('local-result'), tag = $('add-tags');
  const field = $('link'), message = $('link-feedback') || $('utm-feedback');
  const mini = $('tg-api');
  function reset() {
    result.hidden = true;
    $('local-value').value = '';
    $('local-code').width = 1;
    $('local-png').removeAttribute('href');
    $('local-copy').textContent = 'Скопировать';
    if (tag) $('quick-tags').hidden = !tag.checked;
  }
  function validate() {
    if (!quick) return $('utm-link').value;
    const raw = field.value.trim();
    if (tag.checked) {
      if (linkAction(raw) !== 'shorten') throw Error();
      const [utm_source, utm_medium] = UTM.presets[$('channel-choice').value];
      return UTM.build(raw,{utm_source,utm_medium,utm_campaign:$('campaign-name').value});
    }
    if (/^[a-z0-9][a-z0-9-]{0,47}$/.test(raw)) return 'https://aelprod.ru/'+raw;
    if (!linkAction(raw)) throw Error();
    const u = new URL(/^https?:\/\//i.test(raw) ? raw : 'https://'+raw);
    if (!['http:','https:'].includes(u.protocol) || u.username || u.password || !u.hostname.includes('.')) throw Error();
    return u.href;
  }
  function problem() {
    message.dataset.state='error';
    message.textContent=tag && !tag.checked ? 'Укажите ссылку без логина и пароля.' : 'Проверьте адрес и название кампании.';
  }
  function connect() {
    $('offline-notice').hidden = navigator.onLine;
    if (quick) $('submit-link').disabled = !navigator.onLine;
    else $('utm-shorten').hidden = !navigator.onLine;
  }
  form.addEventListener('input',reset);
  form.addEventListener('click',e=>{
    if (e.target.closest('[data-channel],#brand-address,#paste-link,#clear-link')) reset();
  });
  if (quick) {
    tag.parentElement.hidden=false;
    $('paste-link').addEventListener('click',reset);
    form.addEventListener('submit',e=>{
      if (!navigator.onLine) { e.preventDefault(); connect(); return; }
      if (!tag.checked) return;
      try { validate(); } catch { e.preventDefault(); problem(); }
    });
    form.addEventListener('formdata',e=>{
      if (tag.checked) {
        e.formData.delete('link');
        e.formData.set('link',validate());
      }
    });
    if (location.pathname==='/qr/') {
      $('main-title').textContent='QR-код для ссылки';
      make.classList.remove('secondary');
      $('submit-link').classList.add('secondary');
    }
    const installed=matchMedia('(display-mode: standalone)').matches ||
      /^android-app:\/\/ru\.aelprod\.links\.web(?:\/|$)/.test(document.referrer);
    if (!installed && !mini && navigator.onLine && /Android/i.test(navigator.userAgent))
      $('apk').parentElement.hidden=$('apk').hidden=false;
    window.addEventListener('beforeinstallprompt',e=>{
      if(installed||mini)return;
      e.preventDefault();
      $('install').parentElement.hidden=$('install').hidden=false;
      $('install').onclick=async()=>{await e.prompt();$('install').hidden=true};
    });
    if (!mini && /iP(hone|ad|od)/.test(navigator.userAgent) && !navigator.standalone)
      $('ios').parentElement.hidden=$('ios').hidden=false;
  }
  make.hidden=false;
  make.onclick=()=>{
    reset();
    try {
      const value=validate();
      if (!value || value.length>1600) throw Error();
      const qr=qrcode(0,'M');
      qr.addData(value,'Byte'); qr.make();
      const c=$('local-code'),g=c.getContext('2d'),n=qr.getModuleCount(),unit=10;
      c.width=c.height=(n+8)*unit;
      g.fillStyle='#fff';g.fillRect(0,0,c.width,c.width);g.fillStyle='#000';
      for(let i=0;i<n;i++)for(let j=0;j<n;j++)
        if(qr.isDark(i,j))g.fillRect((j+4)*unit,(i+4)*unit,unit,unit);
      $('local-value').value=value;
      $('local-png').href=c.toDataURL('image/png');
      message.textContent=''; result.hidden=false;
      result.scrollIntoView({block:'nearest'});
    } catch { problem(); }
  };
  $('local-copy').onclick=async()=>{
    const out=$('local-value');
    try {await navigator.clipboard.writeText(out.value);$('local-copy').textContent='Скопировано'}
    catch {out.focus();out.select();$('local-copy').textContent='Выделено'}
  };
  if (mini) {
    let started=false;
    function init() {
      const tg=window.Telegram?.WebApp;
      if (!tg || started) return;
      started=true;
      tg.ready();tg.expand();
      if (tg.isVersionAtLeast?.('6.1')) {
        tg.BackButton.onClick(()=>{reset();tg.BackButton.hide()});
        make.addEventListener('click',()=>{if(!result.hidden)tg.BackButton.show()});
        form.addEventListener('input',()=>tg.BackButton.hide());
      }
      if (!tg.initData) return;
      for(const a of document.querySelectorAll('header a,footer a,.builder-link')){
        if (!/^https?:/.test(a.protocol)) continue;
        a.addEventListener('click',e=>{
          const target=new URL(a.href);
          if (target.origin===location.origin) target.searchParams.set('lang', document.documentElement.lang);
          tg.openLink(target.href);e.preventDefault();
        });
      }
    }
    mini.addEventListener('load',init,{once:true});init();
  }
  window.addEventListener('online',connect);
  window.addEventListener('offline',connect);
  window.addEventListener('pageshow',connect);
  connect();
})();
