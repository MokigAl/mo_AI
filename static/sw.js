const CACHE='moai-static-v7';
const STATIC_ASSETS=['/static/core/api.js','/static/core/markdown.js','/static/moai-icon.svg','/static/moai-logo-light.svg','/static/moai-logo-dark.svg','/static/app.css','/static/app-refresh.css','/static/liquid-glass.css','/static/chatgpt-refresh.css','/static/app-experience.css','/static/app-unified-glass.css','/static/brand.css','/static/auth-dark.css','/static/app-2026.css','/static/moai-premium.css'];
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(cache=>cache.addAll(STATIC_ASSETS)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(key=>key.startsWith('moai-static-')&&key!==CACHE).map(key=>caches.delete(key)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',event=>{
 const request=event.request,url=new URL(request.url);
 if(request.method!=='GET'||url.origin!==self.location.origin||url.pathname.startsWith('/api/'))return;
 if(url.pathname.startsWith('/static/')){
  event.respondWith(caches.match(request).then(cached=>cached||fetch(request).then(response=>{if(response.ok){const copy=response.clone();caches.open(CACHE).then(cache=>cache.put(request,copy))}return response})));
 }
});
