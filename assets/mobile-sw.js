'use strict';
const CACHE='pwa-links-24';
const pages=new Set(['/','/links/','/qr/','/utm/','/telegram/','/telegram.html','/assets/telegram.html']);
const files=new Set(['page-reader.js','pwa-192.png','pwa-512.png','icon.png','hero.jpg','app.webmanifest',
 'developer-credit.css','developer-credit.js','locale-ru-en.css','locale-ru-en.js','fonts.css','service.css?v=20','home.js?v=10','utm.js?v=12',
 'mobile-register.js','qrcode.js','links.js'].map(x=>'/assets/'+x));
for(const lang of ['latin','cyrillic'])for(const weight of [300,400,500])
 for(const font of ['inter','montserrat'])files.add('/assets/fonts/'+font+'-'+lang+'-'+weight+'-normal.woff2');
function canonical(p) {
 if(p==='/links/')return '/';
 if(p==='/telegram.html'||p==='/assets/telegram.html')return '/telegram/';
 return p;
}
function requestFor(p){
 return new Request(new URL(p,self.location.origin),{credentials:'omit',referrerPolicy:'no-referrer',
   cache:'no-store',mode:'same-origin',redirect:'error'});
}
async function load(p){
 const key=requestFor(p),r=await fetch(key);
 if(r.status!==200||r.type!=='basic'||r.redirected||/private|no-store/i.test(r.headers.get('cache-control')||'')||
    /cookie|authorization|\*/i.test(r.headers.get('vary')||''))throw Error('Unavailable static file '+p);
 return [key,r];
}
self.addEventListener('install',e=>e.waitUntil((async()=>{
 const keys=new Set([...Array.from(pages,canonical),...files]);
 const responses=await Promise.all(Array.from(keys,load));
 const c=await caches.open(CACHE);
 await Promise.all(responses.map(([k,r])=>c.put(k,r)));
 await self.skipWaiting();
})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{
 for(const k of await caches.keys())if(/^pwa-links-\d+$/.test(k)&&k!==CACHE)await caches.delete(k);
 await self.clients.claim();
})()));
self.addEventListener('fetch',e=>{
 const r=e.request,u=new URL(r.url);
 if(r.method!=='GET'||u.origin!==self.location.origin)return;
 const page=r.mode==='navigate'&&pages.has(u.pathname)&&['','?lang=en','?lang=ru'].includes(u.search);
 const asset=files.has(u.pathname+u.search);
 if((!page&&!asset)||r.headers.has('authorization')||r.headers.has('range')||r.cache==='no-store')return;
 // Only fixed public release files. Never persist a user's request or a runtime response.
 const key=requestFor(page?canonical(u.pathname):u.pathname+u.search);
 e.respondWith((async()=>{
   let cached;
   try{cached=await (await caches.open(CACHE)).match(key)}catch{}
   if(asset&&cached)return cached;
   try{
     const response=await fetch(key);
     if(response.status<500||!cached)return response;
   }catch(err){if(!cached)throw err}
   return cached;
 })());
});
