const CACHE='moai-static-v49';
const STATIC_ASSETS=['/static/core/api.js','/static/core/markdown.js','/static/i18n.js','/static/moai-icon.svg','/static/moai-logo-light.svg','/static/moai-logo-dark.svg','/static/moai-premium.css'];
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(STATIC_ASSETS)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(key=>key.startsWith('moai-static-')&&key!==CACHE).map(key=>caches.delete(key)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',event=>{
 const request=event.request,url=new URL(request.url);
 if(request.method!=='GET'||url.origin!==self.location.origin||url.pathname.startsWith('/api/'))return;
 if(url.pathname.startsWith('/static/')){
  event.respondWith(caches.match(request).then(cached=>cached||fetch(request).then(response=>{if(response.ok){const copy=response.clone();caches.open(CACHE).then(cache=>cache.put(request,copy))}return response})));
 }
});

self.addEventListener('push',event=>{
 let payload={};
 try{payload=event.data?event.data.json():{}}catch{payload={body:event.data?.text()||''}}
 const title=String(payload.title||'moAI · Официальное сообщение').slice(0,120);
 const body=String(payload.body||'Открой moAI, чтобы проверить официальный источник.').slice(0,220);
 const tag=String(payload.tag||'moai-emergency-alert').slice(0,120);
 const url=typeof payload.url==='string'&&payload.url.startsWith('/')?payload.url:'/?view=emergency';
 event.waitUntil(self.registration.showNotification(title,{body,tag,data:{url},icon:'/static/moai-icon.svg',badge:'/static/moai-icon.svg',renotify:false})); 
});
self.addEventListener('notificationclick',event=>{
 event.notification.close();
 const target=event.notification.data?.url;
 const safeUrl=typeof target==='string'&&target.startsWith('/')?new URL(target,self.location.origin).href:new URL('/',self.location.origin).href;
 event.waitUntil(self.clients.matchAll({type:'window',includeUncontrolled:true}).then(clients=>{
  const existing=clients.find(client=>new URL(client.url).origin===self.location.origin);
  if(existing){existing.navigate(safeUrl);return existing.focus()}
  return self.clients.openWindow(safeUrl);
 }));
});
