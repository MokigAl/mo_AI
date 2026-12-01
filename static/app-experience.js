/* moAI Experience modules: UI, Router, Store, App. No external dependencies. */
(()=>{
'use strict';
const $=id=>document.getElementById(id);
const Store={
  attachments:[],nextId:1,previousTitle:'Новый чат',glass:68,reduceMotion:false,
  owner:'',dbPromise:null,ownerEpoch:0,
  openDatabase(){
    if(!('indexedDB' in window))return Promise.resolve(null);
    if(this.dbPromise)return this.dbPromise;
    this.dbPromise=new Promise((resolve,reject)=>{
      const request=indexedDB.open('moai-gallery-v1',1);
      request.onupgradeneeded=()=>{
        const db=request.result;
        if(!db.objectStoreNames.contains('attachments')){
          const store=db.createObjectStore('attachments',{keyPath:'key'});
          store.createIndex('owner','owner',{unique:false});
        }
      };
      request.onsuccess=()=>resolve(request.result);
      request.onerror=()=>reject(request.error||new Error('Не удалось открыть локальную галерею'));
      request.onblocked=()=>reject(new Error('Хранилище галереи занято другой вкладкой'));
    });
    this.dbPromise=this.dbPromise.catch(error=>{this.dbPromise=null;throw error});
    return this.dbPromise;
  },
  requestResult(request){return new Promise((resolve,reject)=>{request.onsuccess=()=>resolve(request.result);request.onerror=()=>reject(request.error||new Error('Ошибка локального хранилища'))})},
  async setOwner(username){
    const epoch=++this.ownerEpoch;
    this.attachments.forEach(item=>{try{URL.revokeObjectURL(item.url)}catch{}});
    this.attachments=[];this.owner=String(username||'').trim().toLowerCase();this.nextId=1;
    if(!this.owner){UI.renderGallery();return}
    try{
      const db=await this.openDatabase();if(!db||epoch!==this.ownerEpoch)return;
      const tx=db.transaction('attachments','readonly');
      const rows=await this.requestResult(tx.objectStore('attachments').index('owner').getAll(this.owner));
      if(epoch!==this.ownerEpoch)return;
      rows.sort((a,b)=>(b.createdAt||0)-(a.createdAt||0));
      for(const row of rows.slice(0,24)){
        const url=URL.createObjectURL(row.file);
        this.attachments.push({id:row.id,file:row.file,url,name:row.name,size:row.size,lastModified:row.lastModified,type:row.type,key:row.key});
        this.nextId=Math.max(this.nextId,Number(row.id)+1);
      }
    }catch(error){console.warn('Gallery restore failed',error);UI.toast('Не удалось восстановить локальную галерею')}
    if(epoch===this.ownerEpoch)UI.renderGallery();
  },
  async addFiles(files){
    if(document.documentElement.dataset.agent==='mark')return;
    const added=[];let totalBytes=this.attachments.reduce((sum,item)=>sum+(item.size||0),0);
    for(const file of Array.from(files||[])){
      if(!file||(!/^image\//.test(file.type)&&!/^video\//.test(file.type)))continue;
      if(file.size>25*1024*1024){UI.toast('Файл «'+(file.name||'без названия')+'» больше 25 МБ и не добавлен в галерею');continue}
      if(totalBytes+file.size>150*1024*1024){UI.toast('Лимит галереи — 150 МБ на аккаунт. Удали часть файлов и попробуй снова.');continue}
      if(this.attachments.some(item=>item.name===file.name&&item.size===file.size&&item.lastModified===file.lastModified))continue;
      let url;try{url=URL.createObjectURL(file)}catch{continue}
      const id=this.nextId++,key=this.owner?this.owner+':'+id:null;
      const item={id,file,url,name:file.name||'Без названия',size:file.size||0,lastModified:file.lastModified||Date.now(),type:file.type||'',key};
      this.attachments.unshift(item);added.push(item);totalBytes+=item.size;
    }
    while(this.attachments.length>24){const old=this.attachments.pop();totalBytes-=old.size||0;try{URL.revokeObjectURL(old.url)}catch{}if(old.key)this.deleteRecord(old.key).catch(()=>{})}
    UI.renderGallery();
    const owner=this.owner,epoch=this.ownerEpoch;
    if(owner&&added.length){
      try{
        const db=await this.openDatabase();if(!db||epoch!==this.ownerEpoch||owner!==this.owner)return;
        const tx=db.transaction('attachments','readwrite'),store=tx.objectStore('attachments');
        added.forEach(item=>store.put({key:item.key,owner,id:item.id,file:item.file,name:item.name,size:item.size,lastModified:item.lastModified,type:item.type,createdAt:Date.now()}));
        await new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error||new Error('Сохранение отменено'))});
      }catch(error){console.warn('Gallery persistence failed',error);UI.toast('Файлы добавлены до закрытия вкладки, но не удалось сохранить их локально')}
    }
  },
  async deleteRecord(key){
    const db=await this.openDatabase();if(!db)return;
    const tx=db.transaction('attachments','readwrite');tx.objectStore('attachments').delete(key);
    await new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error||new Error('Удаление отменено'))});
  },
  async remove(id){
    const index=this.attachments.findIndex(item=>item.id===id);if(index<0)return;
    if(document.documentElement.dataset.agent==='mark'){UI.toast('Управление медиа доступно только Анне');return}
    const [item]=this.attachments.splice(index,1);try{URL.revokeObjectURL(item.url)}catch{}
    UI.renderGallery();if(item.key)try{await this.deleteRecord(item.key)}catch(error){console.warn('Gallery item delete failed',error);UI.toast('Не удалось удалить файл из локального хранилища')}
  },
  async clear(){
    if(document.documentElement.dataset.agent==='mark'){UI.toast('Управление медиа доступно только Анне');return}
    this.attachments.forEach(item=>{try{URL.revokeObjectURL(item.url)}catch{}});
    const keys=this.attachments.map(item=>item.key).filter(Boolean);this.attachments=[];UI.renderGallery();
    if(keys.length)try{const db=await this.openDatabase();if(db){const tx=db.transaction('attachments','readwrite');keys.forEach(key=>tx.objectStore('attachments').delete(key));await new Promise((resolve,reject)=>{tx.oncomplete=resolve;tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error)})}}catch(error){console.warn('Gallery clear failed',error);UI.toast('Не удалось полностью очистить локальную галерею')}
  },
  loadPreferences(){
    try{this.glass=Math.max(0,Math.min(90,Number(localStorage.getItem('moai_glass_strength')||55)));this.reduceMotion=localStorage.getItem('moai_reduce_motion')==='1'}catch{}
    this.applyPreferences();
  },
  applyPreferences(){
    document.documentElement.style.setProperty('--experience-glass-alpha',(this.glass/100).toFixed(2));document.documentElement.style.setProperty('--experience-glass-blur',Math.round(this.glass*.24)+'px');
    document.documentElement.dataset.reduceMotion=this.reduceMotion?'true':'false';
  }
};
const UI={
  toastTimer:0,galleryFilter:'all',
  toast(message){
    let node=$('experienceToast');if(!node){node=document.createElement('div');node.id='experienceToast';node.className='experience-toast';node.setAttribute('role','status');node.setAttribute('aria-live','polite');document.body.append(node)}
    node.textContent=message;node.classList.add('visible');clearTimeout(this.toastTimer);this.toastTimer=setTimeout(()=>node.classList.remove('visible'),2200);
  },
  createGallery(){
    const sidebar=$('sidebar');if(!sidebar||!$('chatList')||$('moaiGalleryScreen'))return;
    const screen=document.createElement('section');screen.id='moaiGalleryScreen';screen.className='moai-gallery-screen experience-hidden';screen.setAttribute('aria-label','Медиаархив moAI');
    const head=document.createElement('header');head.className='moai-gallery-head';
    const copy=document.createElement('div');const title=document.createElement('h1');title.textContent='Медиа';const desc=document.createElement('p');desc.id='galleryDescription';desc.textContent='Твои фото и видео. Файлы хранятся на этом устройстве отдельно для каждого аккаунта.';copy.append(title,desc);
    const actions=document.createElement('div');actions.className='moai-gallery-actions';
    const add=document.createElement('button');add.id='galleryAddBtn';add.type='button';add.disabled=document.documentElement.dataset.agent==='mark';add.textContent='＋ Добавить файлы';add.addEventListener('click',()=>{$('galleryMediaInput')?.click()});
    const clear=document.createElement('button');clear.id='galleryClearBtn';clear.type='button';clear.disabled=document.documentElement.dataset.agent==='mark';clear.textContent='Очистить';clear.addEventListener('click',()=>{if(clear.disabled||!Store.attachments.length)return;if(clear.dataset.confirming!=='true'){clear.dataset.confirming='true';clear.textContent='Подтвердить';clear.setAttribute('aria-label','Подтвердить очистку галереи');setTimeout(()=>{clear.dataset.confirming='false';clear.textContent='Очистить';clear.setAttribute('aria-label','Очистить галерею')},3000);return}clear.dataset.confirming='false';clear.textContent='Очистить';clear.setAttribute('aria-label','Очистить галерею');Store.clear();this.toast('Галерея очищена')});clear.setAttribute('aria-label','Очистить галерею');
    actions.append(add,clear);head.append(copy,actions);
    const filters=document.createElement('nav');filters.className='moai-gallery-filters';filters.setAttribute('aria-label','Фильтр вложений');
    [['all','Все'],['image','Фото'],['video','Видео']].forEach(([value,label])=>{const button=document.createElement('button');button.type='button';button.dataset.galleryFilter=value;button.textContent=label;button.setAttribute('aria-pressed',String(value===this.galleryFilter));button.addEventListener('click',()=>{this.galleryFilter=value;filters.querySelectorAll('button').forEach(item=>item.setAttribute('aria-pressed',String(item.dataset.galleryFilter===value)));this.renderGallery()});filters.append(button)});
    const grid=document.createElement('div');grid.id='moaiGalleryGrid';grid.className='moai-gallery-grid';
    screen.append(head,filters,grid);const footer=sidebar.querySelector('.side-footer');sidebar.insertBefore(screen,footer||null);this.renderGallery();
  },
  renderGallery(){
    const grid=$('moaiGalleryGrid');if(!grid)return;grid.replaceChildren();
    const items=Store.attachments.filter(item=>this.galleryFilter==='all'||(this.galleryFilter==='video'?item.type.startsWith('video/'):item.type.startsWith('image/')));
    if(!items.length){
      const empty=document.createElement('div');empty.className='moai-gallery-empty';
      const inner=document.createElement('div');const symbol=document.createElement('div');symbol.className='empty-symbol';symbol.textContent='▧';
      const title=document.createElement('strong');title.textContent='Пока здесь пусто';
      const text=document.createElement('p');text.textContent=Store.attachments.length?'В этой категории пока нет файлов.':'Добавь фото и видео — все вложения появятся в одной галерее.';
      const add=document.createElement('button');add.type='button';add.disabled=document.documentElement.dataset.agent==='mark';add.textContent='Выбрать фото и видео';add.addEventListener('click',()=>{$('galleryMediaInput')?.click()});
      inner.append(symbol,title,text,add);empty.append(inner);grid.append(empty);return;
    }
    items.forEach(item=>{
      const card=document.createElement('article');card.className='moai-gallery-card';
      const preview=document.createElement('button');preview.type='button';preview.className='moai-gallery-preview';preview.setAttribute('aria-label','Открыть '+item.name);
      if(item.type.startsWith('image/')){const image=document.createElement('img');image.src=item.url;image.alt=item.name;image.loading='lazy';preview.append(image)}
      else{const video=document.createElement('video');video.src=item.url;video.muted=true;video.playsInline=true;video.preload='metadata';preview.append(video)}
      preview.addEventListener('click',()=>this.openPreview(item));
      const meta=document.createElement('div');meta.className='moai-gallery-meta';const copy=document.createElement('div');copy.className='moai-gallery-meta-copy';
      const name=document.createElement('span');name.className='moai-gallery-name';name.textContent=item.name;
      const sub=document.createElement('span');sub.className='moai-gallery-sub';sub.textContent=(item.type.startsWith('video/')?'Видео':'Фото')+' · '+this.formatSize(item.size);
      copy.append(name,sub);const remove=document.createElement('button');remove.type='button';remove.className='moai-gallery-remove';remove.disabled=document.documentElement.dataset.agent==='mark';remove.textContent='×';remove.title='Убрать из галереи';remove.setAttribute('aria-label','Убрать '+item.name);remove.addEventListener('click',()=>Store.remove(item.id));
      meta.append(copy,remove);card.append(preview,meta);grid.append(card);
    });
  },
  formatSize(size){if(size<1024)return size+' Б';if(size<1048576)return (size/1024).toFixed(1)+' КБ';return (size/1048576).toFixed(1)+' МБ'},
  openPreview(item){
    this.closePreview();const overlay=document.createElement('div');overlay.id='moaiGalleryPreview';overlay.className='moai-gallery-preview-overlay';overlay.addEventListener('click',event=>{if(event.target===overlay)this.closePreview()});
    const panel=document.createElement('div');panel.className='moai-gallery-preview-panel';const close=document.createElement('button');close.type='button';close.className='moai-gallery-preview-close';close.textContent='×';close.setAttribute('aria-label','Закрыть просмотр');close.addEventListener('click',()=>this.closePreview());
    let media;if(item.type.startsWith('image/')){media=document.createElement('img');media.src=item.url;media.alt=item.name}else{media=document.createElement('video');media.src=item.url;media.controls=true;media.autoplay=false;media.playsInline=true}
    panel.append(close,media);overlay.append(panel);document.body.append(overlay);document.addEventListener('keydown',this.escapePreview);
  },
  escapePreview(event){if(event.key==='Escape')UI.closePreview()},
  closePreview(){$('moaiGalleryPreview')?.remove();document.removeEventListener('keydown',this.escapePreview)},
  exportChat(){
    const title=$('chatTitle')?.textContent||'moAI';const messages=Array.from($('messages')?.querySelectorAll('.message-wrap')||[]).map(wrap=>{
      const msg=wrap.querySelector('.msg.user,.msg.assistant');if(!msg)return null;
      const role=msg.classList.contains('user')?'Ты':(msg.querySelector('.assistant-meta')?.textContent||'moAI');
      const body=(msg.innerText||msg.textContent||'').trim();return body?role+':\n'+body:null;
    }).filter(Boolean);
    if(!messages.length){this.toast('В этом чате пока нет сообщений.');return}
    const text='moAI · '+title+'\nЭкспортировано: '+new Date().toLocaleString()+'\n\n'+messages.join('\n\n---\n\n');
    try{const blob=new Blob([text],{type:'text/plain;charset=utf-8'}),url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download=(title.replace(/[^\p{L}\p{N}_-]+/gu,'_').slice(0,48)||'moai-chat')+'.txt';document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1200);this.toast('История чата подготовлена к сохранению.')}
    catch{this.toast('Не удалось экспортировать чат в этом браузере.')}
  },
  addExportButton(){
    const actions=document.querySelector('.top-actions');if(!actions||$('experienceExport'))return;
    const button=document.createElement('button');button.id='experienceExport';button.type='button';button.className='experience-export';button.textContent='↓';button.title='Экспортировать чат';button.setAttribute('aria-label','Экспортировать чат');button.addEventListener('click',()=>this.exportChat());
    actions.insertBefore(button,actions.firstChild);
  },
  injectAppearanceControls(){
    const panel=document.querySelector('.settings-hub-content');if(!panel||$('experienceAppearance'))return;
    const card=document.createElement('div');card.id='experienceAppearance';card.className='experience-appearance-card';
    const title=document.createElement('div');title.className='experience-appearance-title';title.textContent='Внешний вид приложения';
    const row=document.createElement('div');row.className='experience-appearance-row';const label=document.createElement('label');label.htmlFor='experienceGlassStrength';label.textContent='Эффект стекла';
    const range=document.createElement('input');range.id='experienceGlassStrength';range.type='range';range.min='0';range.max='90';range.step='5';range.value=String(Store.glass);
    range.addEventListener('input',()=>{Store.glass=Number(range.value);Store.applyPreferences()});
    const colorWrap=document.createElement('div');colorWrap.className='experience-setting-row';const colorLabel=document.createElement('label');colorLabel.htmlFor='experienceAccent';colorLabel.textContent='Цвет акцента';
    const color=document.createElement('select');color.id='experienceAccent';[['blue','Синий'],['purple','Фиолетовый'],['cyan','Бирюзовый'],['pink','Розовый'],['green','Зелёный']].forEach(([v,t])=>{const o=document.createElement('option');o.value=v;o.textContent=t;color.append(o)});
    let savedAccent='blue';try{savedAccent=localStorage.getItem('moai_accent')||'blue'}catch{}color.value=savedAccent;document.documentElement.dataset.accent=savedAccent;color.addEventListener('change',()=>{document.documentElement.dataset.accent=color.value;try{localStorage.setItem('moai_accent',color.value)}catch{}});
    const densityWrap=document.createElement('div');densityWrap.className='experience-setting-row';const densityLabel=document.createElement('label');densityLabel.htmlFor='experienceDensity';densityLabel.textContent='Плотность интерфейса';
    const density=document.createElement('select');density.id='experienceDensity';[['comfortable','Комфортная'],['compact','Компактная']].forEach(([v,t])=>{const o=document.createElement('option');o.value=v;o.textContent=t;density.append(o)});
    let savedDensity='comfortable';try{savedDensity=localStorage.getItem('moai_density')||'comfortable'}catch{}density.value=savedDensity;document.documentElement.dataset.density=savedDensity;density.addEventListener('change',()=>{document.documentElement.dataset.density=density.value;try{localStorage.setItem('moai_density',density.value)}catch{}});
    const toggle=document.createElement('label');toggle.className='experience-toggle';const check=document.createElement('input');check.type='checkbox';check.checked=Store.reduceMotion;check.addEventListener('change',()=>{Store.reduceMotion=check.checked;Store.applyPreferences();try{localStorage.setItem('moai_reduce_motion',check.checked?'1':'0')}catch{}});
    const caption=document.createElement('span');caption.textContent='Уменьшить анимации';toggle.append(check,caption);row.append(label,range);colorWrap.append(colorLabel,color);densityWrap.append(densityLabel,density);card.append(title,row,colorWrap,densityWrap,toggle);
    range.addEventListener('change',()=>{try{localStorage.setItem('moai_glass_strength',String(Store.glass))}catch{};this.toast('Внешний вид обновлён')});
    panel.append(card);
  }};
const Router={
  current:'chat',archiveTab:'chats',
  setActive(id){const dock=$('liquidGlassDock');dock?.querySelectorAll('button[data-view]').forEach(button=>{if(button.dataset.view===id)button.setAttribute('aria-current','page');else button.removeAttribute('aria-current')})},
  setArchiveTab(tab){
    const requested=tab==='media'?'media':'chats',selected=requested,media=selected==='media';this.archiveTab=selected;
    $('archiveTabs')?.querySelectorAll('[data-archive-tab]').forEach(button=>button.setAttribute('aria-current',button.dataset.archiveTab===selected?'page':'false'));
    $('chatList')?.classList.toggle('experience-hidden',media);$('chatSearch')?.classList.toggle('experience-hidden',media);$('archiveNewChat')?.classList.toggle('experience-hidden',media);
    $('moaiGalleryScreen')?.classList.toggle('experience-hidden',!media);$('sidebar')?.classList.toggle('archive-media-mode',media);const archiveHeading=$('archiveListTitle');if(archiveHeading)archiveHeading.textContent=media?'Медиафайлы':'Недавние чаты';$('chatSearch')?.setAttribute('aria-label',media?'Поиск по архиву чатов':'Поиск по архиву');
    if(media)UI.renderGallery();this.setActive(media?'gallery':'chat');
    window.dispatchEvent(new CustomEvent('moai:archive-tab',{detail:{tab:selected}}));
  },
  go(view){
    const allowed=['chat','history','gallery','memory','settings'];if(!allowed.includes(view))view='chat';
    $('settingsOverlay')?.classList.add('hidden');$('memoryOverlay')?.classList.add('hidden');$('memoryEditOverlay')?.classList.add('hidden');
    $('agentMenu')?.classList.add('hidden');$('mediaMenu')?.classList.add('hidden');$('agentBadge')?.setAttribute('aria-expanded','false');$('photoAttachBtn')?.setAttribute('aria-expanded','false');
    if(view==='settings'){this.current='settings';if(typeof window.openSettings==='function')window.openSettings();this.setActive('settings');return}
    if(view==='memory'){this.current='memory';if(typeof window.showMemory==='function')window.showMemory();this.setActive('settings');return}
    if(view==='history'){this.current='history';if(typeof window.toggleHistory==='function')window.toggleHistory(true);this.setArchiveTab('chats');this.setActive('chat');return}
    if(view==='gallery'){if(typeof window.toggleHistory==='function')window.toggleHistory(true);this.current='gallery';this.setArchiveTab('media');this.setActive('gallery');return}
    this.current='chat';if(typeof window.toggleHistory==='function')window.toggleHistory(false);
    this.setArchiveTab('chats');$('moaiGalleryScreen')?.classList.add('experience-hidden');$('messages')?.classList.remove('experience-hidden');$('chatForm')?.classList.remove('experience-hidden');$('imagePreview')?.classList.remove('experience-hidden');
    this.setActive('chat');
  }
};
function removeWhatsNew(){
  const selectors=['#releaseOverlay','#whatsNewOverlay','#releaseNotesOverlay','.release-overlay','.release-notes-overlay','[data-release-modal]'];
  document.querySelectorAll(selectors.join(',')).forEach(node=>node.remove());
  document.querySelectorAll('.release-card').forEach(card=>{const overlay=card.closest('[role="dialog"],.onboarding-overlay,.modal,.overlay');if(overlay)overlay.remove();else card.remove()});
}
const App={
  init(){
    if(!$('app')||!$('messages'))return;
    removeWhatsNew();
    Store.loadPreferences();UI.injectAppearanceControls();if(window.moAIActiveUsername)Store.setOwner(window.moAIActiveUsername);
    document.addEventListener('change',event=>{if(['cameraInput','galleryInput','fileInput','galleryMediaInput'].includes(event.target?.id)){if(document.documentElement.dataset.agent==='mark')return;Store.addFiles(event.target.files)}},true);
    UI.createGallery();
    window.addEventListener('moai:agent-change',event=>{
      const agent=event.detail?.agent||document.documentElement.dataset.agent||'anna';
      const addButton=$('galleryAddBtn'),clearButton=$('galleryClearBtn');if(addButton)addButton.disabled=agent==='mark';if(clearButton)clearButton.disabled=agent==='mark';
      const description=$('galleryDescription');if(description)description.textContent=agent==='mark'?'Режим просмотра. Добавлять, удалять и очищать медиа может только Анна.':'Твои фото и видео. Файлы хранятся на этом устройстве отдельно для каждого аккаунта.';
      UI.renderGallery();
    });
    window.addEventListener('moai:history-toggle',event=>{
      if(event.detail?.open){Router.current='history';Router.setArchiveTab('chats')}
      else if(Router.current==='history'||Router.current==='gallery'){Router.current='chat';Router.setArchiveTab('chats')}
    });
    $('archiveTabs')?.addEventListener('click',event=>{const button=event.target.closest('[data-archive-tab]');if(button)Router.setArchiveTab(button.dataset.archiveTab)});
    const originalOpen=window.openChat;if(typeof originalOpen==='function')window.openChat=function(...args){Router.go('chat');return originalOpen.apply(this,args)};
    const originalNew=window.newChat;if(typeof originalNew==='function')window.newChat=function(...args){Router.go('chat');return originalNew.apply(this,args)};
    document.addEventListener('keydown',event=>{
      const target=event.target,editing=target&&(/INPUT|TEXTAREA|SELECT/.test(target.tagName)||target.isContentEditable);
      if(event.key==='Escape')UI.closePreview();
      if(editing)return;
      if((event.ctrlKey||event.metaKey)&&event.key.toLowerCase()==='e'){event.preventDefault();UI.exportChat()}
      if(event.altKey&&event.key==='1'){event.preventDefault();Router.go('chat')}
    });
    window.moAIExperience={UI,Router,Store,App};
  },
  themeTimer:0
};
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',App.init,{once:true});else App.init();
})();