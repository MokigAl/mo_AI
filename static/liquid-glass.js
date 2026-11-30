/* moAI Liquid Glass interactions: dock, compact header and touch gestures */
(()=>{
 const $=id=>document.getElementById(id);
 const icons={
  chat:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M20 11.5a7.5 7.5 0 0 1-7.5 7.5H5l1.7-3A7.5 7.5 0 1 1 20 11.5Z"/><path d="M8 11h8M8 14h5"/></svg>',
  history:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 12a9 9 0 1 0 2.6-6.4L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/></svg>',
  memory:'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 3H5a2 2 0 0 0-2 2v4h3v6H3v4a2 2 0 0 0 2 2h4v-3h6v3h4a2 2 0 0 0 2-2v-4h-3V9h3V5a2 2 0 0 0-2-2h-4v3H9V3Z"/><path d="M9 9h6v6H9z"/></svg>',
  settings:'<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="m19 13 2 1-2 4-2-1-2 1v2h-5v-2l-2-1-2 1-2-4 2-1v-2l-2-1 2-4 2 1 2-1V4h5v2l2 1 2-1 2 4-2 1v2Z"/></svg>'
 };
 function init(){
  const app=$('app'),main=app?.querySelector('.main');if(!app||!main||$('liquidGlassDock'))return;
  const dock=document.createElement('nav');dock.id='liquidGlassDock';dock.className='lg-dock';dock.setAttribute('aria-label','Навигация moAI');
  const items=[
   ['chat','Чат',()=>{if($('settingsOverlay')&&!$('settingsOverlay').classList.contains('hidden'))$('settingsOverlay').classList.add('hidden');if($('memoryOverlay')&&!$('memoryOverlay').classList.contains('hidden'))$('memoryOverlay').classList.add('hidden');dockActive('chat');$('prompt')?.focus()}],
   ['history','История',()=>{if(typeof toggleHistory==='function')toggleHistory(true);dockActive('history')}],
   ['memory','Память',()=>{if(typeof showMemory==='function')showMemory();dockActive('memory')}],
   ['settings','Настройки',()=>{if(typeof openSettings==='function')openSettings();dockActive('settings')}]
  ];
  items.forEach(([id,label,action])=>{const b=document.createElement('button');b.type='button';b.dataset.view=id;b.innerHTML=icons[id]+'<span>'+label+'</span>';b.addEventListener('click',action);dock.append(b)});
  app.append(dock);dockActive('chat');
  const messages=$('messages'),header=main.querySelector('.top');
  let compact=false,raf=0;
  if(messages&&header){messages.addEventListener('scroll',()=>{if(raf)return;raf=requestAnimationFrame(()=>{raf=0;const next=messages.scrollTop>36;if(next!==compact){compact=next;header.classList.toggle('lg-compact',compact)}})},{passive:true})}
  app.addEventListener('click',e=>{const b=e.target.closest('button');if(!b||b.closest('.lg-dock'))return;const rect=b.getBoundingClientRect();if(!rect.width||!rect.height)return;const size=Math.max(rect.width,rect.height)*1.5;const ripple=document.createElement('span');ripple.className='lg-ripple';ripple.style.width=ripple.style.height=size+'px';ripple.style.left=(e.clientX-rect.left-size/2)+'px';ripple.style.top=(e.clientY-rect.top-size/2)+'px';const old=getComputedStyle(b).position;if(old==='static')b.style.position='relative';b.style.overflow='hidden';b.append(ripple);setTimeout(()=>ripple.remove(),600)},{passive:true});
  let startX=0,startY=0;main.addEventListener('touchstart',e=>{const t=e.touches[0];startX=t.clientX;startY=t.clientY},{passive:true});
  main.addEventListener('touchend',e=>{const t=e.changedTouches[0],dx=t.clientX-startX,dy=t.clientY-startY;if(Math.abs(dx)>95&&Math.abs(dx)>Math.abs(dy)*1.35&&startX<38&&dx>0){if(typeof toggleHistory==='function')toggleHistory(true)}},{passive:true});
  const observer=new MutationObserver(()=>{if($('settingsOverlay')&&!$('settingsOverlay').classList.contains('hidden'))dockActive('settings');else if($('memoryOverlay')&&!$('memoryOverlay').classList.contains('hidden'))dockActive('memory')});
  ['settingsOverlay','memoryOverlay'].forEach(id=>{const el=$(id);if(el)observer.observe(el,{attributes:true,attributeFilter:['class']})});
  const chatList=$('chatList');if(chatList)chatList.addEventListener('click',()=>dockActive('chat'));
  const closeButtons=app.querySelectorAll('.drawer-close');closeButtons.forEach(b=>b.addEventListener('click',()=>dockActive('chat')));
 }
 function dockActive(id){const dock=$('liquidGlassDock');if(!dock)return;dock.querySelectorAll('button').forEach(b=>{if(b.dataset.view===id)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')})}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
 window.addEventListener('moai:glass-view',e=>dockActive(e.detail?.view||'chat'));
})();
