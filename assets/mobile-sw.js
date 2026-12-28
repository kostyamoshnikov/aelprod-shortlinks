'use strict';
const CACHE='pwa-links-1',FAMILY=CACHE.slice(0,CACHE.lastIndexOf('-')+1);
const pages=new Set([]);
const fixed=['/assets/pwa-192.png','/assets/pwa-512.png','/assets/app.webmanifest','/assets/mobile-register.js'];
self.addEventListener('install',event=>event.waitUntil((async()=>{
 const c=await caches.open(CACHE);
 await c.addAll(fixed);
 await self.skipWaiting();
})()));
self.addEventListener('activate',event=>event.waitUntil((async()=>{
 for(const name of await caches.keys())if(name.startsWith(FAMILY)&&name!==CACHE)await caches.delete(name);
 await self.clients.claim();
})()));
self.addEventListener('fetch',event=>{
 const r=event.request,u=new URL(r.url);
 if(r.method!=='GET'||u.origin!==location.origin||u.search||r.headers.has('authorization'))return;
 const asset=fixed.includes(u.pathname),publicHome=pages.has(u.pathname)&&r.mode==='navigate';
 if(!asset&&!publicHome&&!(r.mode==='navigate'&&u.pathname==='/'))return;
 event.respondWith((async()=>{
  try{
   const result=await fetch(r);
   if((asset||publicHome)&&result.status===200&&!result.redirected&&result.type==='basic'&&!/private|no-store/i.test(result.headers.get('cache-control')||'')){
     try{await (await caches.open(CACHE)).put(r,result.clone())}catch{}
   }
   return result
  }catch{
   const previous=await (await caches.open(CACHE)).match(r);
   if(previous)return previous;
   if(!asset)return new Response('<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AELITA Links</title><main><h1>AELITA Links</h1><p>Нет связи. Подключитесь к интернету и откройте страницу ещё раз.</p><p lang="en">You are offline. Reconnect and retry.</p><a href="/">Повторить · Retry</a></main></html>',{status:503,headers:{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store'}});
   return Response.error()
  }
 })())
});
