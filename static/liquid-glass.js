/* moAI Liquid Glass interactions: dock, compact header and touch gestures */
(()=>{
 const $=id=>document.getElementById(id);
 const icons={
  chat:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l1.7-3A7.5 7.5 0 1 1 20 11.5Z"/><path d="M8 11h8M8 14h5"/></svg>',
  archive:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 4h18v4H3zM5 8v12h14V8M9 12h6M9 16h6"/></svg>',
  settings:'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="m19 13 2 1-2 4-2-1-2 1v2h-5v-2l-2-1-2 1-2-4 2-1v-2l-2-1 2-4 2 1 2-1V4h5v2l2 1 2-1 2 4-2 1v2Z"/></svg>'
 };
 function init(){
  const app=$('app'),main=app?.querySelector('.main');if(!app||!main||$('liquidGlassDock'))return;
  const dock=document.createElement('nav');dock.id='liquidGlassDock';dock.className='lg-dock';dock.setAttribute('aria-label','Навигация moAI');
  const items=[
   ['chat','Чат',()=>{if(window.moAIExperience?.Router)window.moAIExperience.Router.go('chat');else{if($('settingsOverlay'))$('settingsOverlay').classList.add('hidden');if($('memoryOverlay'))$('memoryOverlay').classList.add('hidden');if(typeof toggleHistory==='function')toggleHistory(false);dockActive('chat')}$('prompt')?.focus()}],
   ['archive','Архив',()=>{if(window.moAIExperience?.Router)window.moAIExperience.Router.go('history');else{if($('settingsOverlay'))$('settingsOverlay').classList.add('hidden');if($('memoryOverlay'))$('memoryOverlay').classList.add('hidden');if(typeof toggleHistory==='function')toggleHistory(true);dockActive('archive')}}],
   ['settings','Настройки',()=>{if(window.moAIExperience?.Router)window.moAIExperience.Router.go('settings');else{if($('memoryOverlay'))$('memoryOverlay').classList.add('hidden');if(typeof openSettings==='function')openSettings();dockActive('settings')}}]
  ];
  items.forEach(([id,label,action])=>{const b=document.createElement('button');b.type='button';b.dataset.view=id;b.innerHTML=icons[id]+'<span>'+label+'</span>';b.addEventListener('click',action);dock.append(b)});
  document.body.append(dock);dockActive('chat');
  main.querySelector('.top')?.classList.remove('lg-compact');
  const observer=new MutationObserver(()=>{if($('settingsOverlay')&&!$('settingsOverlay').classList.contains('hidden'))dockActive('settings');else if($('memoryOverlay')&&!$('memoryOverlay').classList.contains('hidden'))dockActive('archive')});
  ['settingsOverlay','memoryOverlay'].forEach(id=>{const el=$(id);if(el)observer.observe(el,{attributes:true,attributeFilter:['class']})});
  const chatList=$('chatList');if(chatList)chatList.addEventListener('click',()=>dockActive('chat'));
  const closeButtons=app.querySelectorAll('.drawer-close');closeButtons.forEach(b=>b.addEventListener('click',()=>dockActive('chat')));
  const scrim=$('scrim');if(scrim)scrim.addEventListener('click',()=>dockActive('chat'));
 }
 function dockActive(id){const dock=$('liquidGlassDock');if(!dock)return;dock.querySelectorAll('button').forEach(b=>{if(b.dataset.view===id)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')})}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
 window.addEventListener('moai:glass-view',e=>dockActive(e.detail?.view||'chat'));
})();
