/* moAI Liquid Glass interactions: dock, compact header and touch gestures */
(()=>{
 const $=id=>document.getElementById(id);
 const icons={
  chat:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l1.7-3A7.5 7.5 0 1 1 20 11.5Z"/><path d="M8 11h8M8 14h5"/></svg>',
  profile:'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/></svg>',
  archive:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4h16v4H4zM5 8v12h14V8M9 12h6m-6 3h6"/></svg>',
  settings:'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="m19 13 2 1-2 4-2-1-2 1v2h-5v-2l-2-1-2 1-2-4 2-1v-2l-2-1 2-4 2 1 2-1V4h5v2l2 1 2-1 2 4-2 1v2Z"/></svg>'
 };
 function init(){
  const app=$('app'),main=app?.querySelector('.main');if(!app||!main||$('liquidGlassDock'))return;
  const dock=document.createElement('nav');dock.id='liquidGlassDock';dock.className='lg-dock';
  const translate=(key,fallback)=>window.moAIi18n?.translate(key,fallback)||fallback;
  dock.setAttribute('aria-label',translate('navLabel','Навигация moAI'));
  const items=[
   ['chat','navChat','Чат',()=>{if(window.moAIExperience?.Router)window.moAIExperience.Router.go('chat');else{if($('settingsOverlay'))$('settingsOverlay').classList.add('hidden');if($('profileOverlay'))$('profileOverlay').classList.add('hidden');if($('memoryOverlay'))$('memoryOverlay').classList.add('hidden');if(typeof toggleHistory==='function')toggleHistory(false);dockActive('chat')}}],
   ['archive','navArchive','Архив',()=>{if(window.moAIExperience?.Router)window.moAIExperience.Router.go('history');else if(typeof toggleHistory==='function')toggleHistory(true);dockActive('archive')}],
   ['settings','navSettings','Настройки',()=>{if(window.moAIExperience?.Router)window.moAIExperience.Router.go('settings');else if(typeof openFullSettings==='function')openFullSettings();else if(typeof openSettings==='function')openSettings();dockActive('settings')}]
  ];
  items.forEach(([id,key,fallback,action])=>{const b=document.createElement('button');b.type='button';b.dataset.view=id;b.dataset.navKey=key;b.innerHTML=icons[id]+'<span>'+translate(key,fallback)+'</span>';b.addEventListener('click',action);dock.append(b)});
  document.body.append(dock);dockActive('chat');
  document.addEventListener('moai:locale-changed',()=>{dock.setAttribute('aria-label',translate('navLabel','Навигация moAI'));dock.querySelectorAll('button[data-nav-key]').forEach(button=>{const span=button.querySelector('span');if(span)span.textContent=translate(button.dataset.navKey,span.textContent)})});
  main.querySelector('.top')?.classList.remove('lg-compact');

 }
 function dockActive(id){const dock=$('liquidGlassDock');if(!dock)return;dock.querySelectorAll('button').forEach(b=>{if(b.dataset.view===id)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')})}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
 
})();
