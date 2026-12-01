let mode='login',currentChat=null,busy=false,selectedImages=[],allChats=[],baseChats=[],userSettings={},searchTimer=null,searchRequestId=0,chatHasMore=false,chatLoadingOlder=false,chatBefore=null,chatOpenToken=0,voiceRecognition=null,themeSaving=false,agentUsage=null;
const $=id=>document.getElementById(id);

function showAppDialog(message,{prompt=false,defaultValue='',inputType='text',autocomplete='off'}={}){
 return new Promise(resolve=>{
  const dialog=document.createElement('dialog');dialog.className='moai-dialog';
  const form=document.createElement('form');form.method='dialog';
  const text=document.createElement('p');text.className='moai-dialog-message';text.textContent=String(message);
  form.append(text);
  let input=null;
  if(prompt){input=document.createElement('input');input.className='moai-dialog-input';input.type=inputType;input.autocomplete=autocomplete;input.value=defaultValue;input.maxLength=120;input.setAttribute('aria-label',inputType==='password'?'Пароль':'Значение');form.append(input)}
  const actions=document.createElement('div');actions.className='moai-dialog-actions';
  const cancel=document.createElement('button');cancel.type='button';cancel.className='secondary';cancel.textContent='Отмена';cancel.addEventListener('click',()=>dialog.close('cancel'));
  const accept=document.createElement('button');accept.type='submit';accept.className='primary';accept.value='ok';accept.textContent='Подтвердить';
  actions.append(cancel,accept);form.append(actions);dialog.append(form);document.body.append(dialog);
  dialog.addEventListener('close',()=>{const ok=dialog.returnValue==='ok';resolve(prompt?(ok?input.value:null):ok);dialog.remove()},{once:true});
  dialog.addEventListener('click',event=>{if(event.target===dialog)dialog.close('cancel')});
  dialog.showModal();if(input){input.focus();input.select()}
 });
}
const uiConfirm=message=>showAppDialog(message);
const uiPrompt=(message,value='',options={})=>showAppDialog(message,{prompt:true,defaultValue:value,...options});
function notify(message){
 let host=document.getElementById('moaiToastHost');
 if(!host){host=document.createElement('div');host.id='moaiToastHost';host.className='moai-toast-host';host.setAttribute('role','status');host.setAttribute('aria-live','polite');document.body.append(host)}
 const toast=document.createElement('div');toast.className='moai-toast';toast.textContent=String(message);host.append(toast);
 requestAnimationFrame(()=>toast.classList.add('visible'));
 setTimeout(()=>{toast.classList.remove('visible');setTimeout(()=>toast.remove(),220)},4200);
}

async function api(url,opts={}){
 const {timeoutMs=30000,...fetchOptions}=opts;
 const method=(fetchOptions.method||'GET').toUpperCase(),safeToRetry=method==='GET'||method==='HEAD';
 const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),timeoutMs);
 try{
  let response,attempt=0;
  while(true){
   try{response=await fetch(url,{...fetchOptions,signal:controller.signal,credentials:'same-origin',headers:{...(fetchOptions.body?{'Content-Type':'application/json'}:{}),...(fetchOptions.headers||{})}})}
   catch(error){
    if(error.name==='AbortError')throw Error('Сервер слишком долго не отвечает. Попробуй ещё раз.');
    if(!safeToRetry||attempt>=2)throw Error('Не удалось связаться с сервером. Проверь интернет и доступность moAI.');
    await new Promise(resolve=>setTimeout(resolve,350*Math.pow(2,attempt++)));continue;
   }
   if(safeToRetry&&[408,429,500,502,503,504].includes(response.status)&&attempt<2){
    const header=Number(response.headers.get('Retry-After'));
    const delay=Number.isFinite(header)&&header>0?Math.min(header*1000,8000):350*Math.pow(2,attempt);
    await new Promise(resolve=>setTimeout(resolve,delay));attempt++;continue;
   }
   break;
  }
  const raw=await response.text();let data=null;
  try{data=raw?JSON.parse(raw):{}}catch{}
  const detail=data&&typeof data.detail==='string'?data.detail:'';
  const html=/<!doctype|<html|<head|<body|<script|<style/i.test(detail)||/text\/html/i.test(response.headers.get('content-type')||'')||/^\s*(?:<!doctype html|<html\b)/i.test(raw);
  if(!response.ok){
   let message='';
   if(response.status===502)message='Сервер moAI временно недоступен (502). Подожди немного и попробуй снова.';
   else if(response.status===503)message='Сервис moAI временно недоступен (503). Попробуй ещё раз чуть позже.';
   else if(!html&&detail.length>0&&detail.length<500)message=detail;
   else if(html)message='Сервер вернул страницу ошибки вместо ответа. Попробуй обновить страницу.';
   else message='Ошибка сервера HTTP '+response.status+'. Попробуй ещё раз.';
   const error=new Error(message);error.status=response.status;throw error;
  }
  if(html||data===null)throw Error('Сервер вернул некорректный ответ. Обнови страницу и попробуй снова.');
  return data??{};
 }catch(error){if(error.name==='AbortError')throw Error('Сервер слишком долго не отвечает. Попробуй ещё раз.');throw error}
 finally{clearTimeout(timeout)}
}
function tabs(){
 const login=mode==='login';
 $('loginTab').style.opacity=login?1:.55;$('regTab').style.opacity=login?.55:1;
 $('loginTab').setAttribute('aria-selected',String(login));$('regTab').setAttribute('aria-selected',String(!login));
 $('authBtn').textContent=login?'Войти':'Создать аккаунт';
 $('password').autocomplete=login?'current-password':'new-password';
 $('password').minLength=login?8:12;
 $('password').placeholder=login?'Твой пароль':'Не менее 12 символов';
 $('registerFields').classList.toggle('hidden',login);$('authError').textContent='';
}
function getKnownAccounts(){try{const value=JSON.parse(localStorage.getItem('moai_accounts')||'[]');return Array.isArray(value)?value.filter(x=>typeof x==='string').slice(0,3):[]}catch{return []}}
function rememberAccount(username){const items=[username,...getKnownAccounts().filter(x=>x.toLowerCase()!==username.toLowerCase())].slice(0,3);try{localStorage.setItem('moai_accounts',JSON.stringify(items))}catch{}}
async function authSubmit(e){
 e.preventDefault();$('authBtn').disabled=true;$('authError').textContent='';
 try{
  const data={username:$('username').value.trim(),password:$('password').value};
  const result=await api('/api/'+(mode==='register'?'register':'login'),{method:'POST',body:JSON.stringify(data)});
  rememberAccount(result.username||data.username);$('password').value='';await start();
 }catch(e){$('authError').textContent=e.message}
 finally{$('authBtn').disabled=false}
}
async function start(){
 try{
  const me=await api('/api/me');$('auth').classList.add('hidden');$('app').classList.remove('hidden');restoreSidebarState();const identity=$('accountIdentity');if(identity)identity.textContent='Текущий аккаунт · '+me.username;rememberAccount(me.username);renderAccountControls(me);
  const results=await Promise.allSettled([loadSettings(),loadChats(),loadAgentUsage()]);
  updateAgentDescription();
  const failed=results.find(x=>x.status==='rejected');if(failed)console.error('App initialization failed',failed.reason);
  if(userSettings.onboarding_completed===false)showOnboarding();
 }catch(error){$('auth').classList.remove('hidden');$('app').classList.add('hidden');$('authError').textContent=error.message||'Не удалось открыть аккаунт.'}
}
function resetAccountView(){chatOpenToken++;currentChat=null;userSettings={};allChats=[];baseChats=[];$('chatList').innerHTML='';$('messages').innerHTML='<div class="welcome"><div class="welcome-mark">✦</div><h1>Привет! Я Анна.</h1><p>Главный ИИ-агент moAI. С чего начнём?</p></div>'}
async function logout(){try{await api('/api/logout',{method:'POST'})}catch{}resetAccountView();$('app').classList.add('hidden');$('auth').classList.remove('hidden');$('password').value=''}
function toggleHistory(open){
 const app=$('app'),sidebar=$('sidebar'),scrim=$('scrim');
 if(!app||!sidebar)return;
 app.classList.toggle('archive-view',!!open);
 sidebar.classList.toggle('mobile-open',!!open);
 if(scrim)scrim.classList.toggle('visible',false);
 const dock=document.getElementById('liquidGlassDock');
 dock?.querySelectorAll('button[data-view]').forEach(button=>{if(button.dataset.view==='archive')button.setAttribute('aria-current',open?'page':'false');else if(open)button.removeAttribute('aria-current');else if(button.dataset.view==='chat')button.setAttribute('aria-current','page')});
}
function toggleSidebarCollapsed(force){
 if(window.matchMedia('(max-width:760px)').matches){toggleHistory(true);return}
 const app=$('app');if(!app)return;
 const collapsed=typeof force==='boolean'?force:!app.classList.contains('sidebar-collapsed');
 app.classList.toggle('sidebar-collapsed',collapsed);
 try{localStorage.setItem('moai_sidebar_collapsed',collapsed?'1':'0')}catch{}
 const button=document.querySelector('.sidebar-toggle');
 if(button){button.setAttribute('aria-label',collapsed?'Развернуть боковую панель':'Свернуть боковую панель');button.title=collapsed?'Развернуть панель':'Свернуть панель'}
}
function restoreSidebarState(){
 if(window.matchMedia('(max-width:760px)').matches)return;
 let collapsed=false;try{collapsed=localStorage.getItem('moai_sidebar_collapsed')==='1'}catch{}
 toggleSidebarCollapsed(collapsed);
}
function renderAccountControls(me){
 const root=$('accountControls');if(!root)return;root.innerHTML='';
 const accounts=[...new Set([...getKnownAccounts(),me.username])].slice(0,3);
 if(accounts.length>1){
  const select=document.createElement('select');select.setAttribute('aria-label','Переключить аккаунт');
  for(const username of accounts){const option=document.createElement('option');option.value=username;option.textContent=username+(username===me.username?' · текущий':'');option.selected=username===me.username;select.append(option)}
  select.addEventListener('change',async()=>{if(select.value===me.username)return;const password=await uiPrompt('Введи пароль аккаунта '+select.value,'',{inputType:'password',autocomplete:'current-password'});if(password===null){select.value=me.username;return}try{await api('/api/accounts/switch',{method:'POST',body:JSON.stringify({username:select.value,password})});rememberAccount(select.value);resetAccountView();await start()}catch(e){notify(e.message);select.value=me.username}});
  root.append(select);
 }
 if(accounts.length<3){
  const add=document.createElement('button');add.type='button';add.className='secondary';add.textContent='＋ Добавить аккаунт';
  add.onclick=async()=>{await logout();mode='register';$('username').value='';$('password').value='';$('app').classList.add('hidden');$('auth').classList.remove('hidden');tabs()};
  root.append(add);
 }
 const idBox=document.createElement('div');idBox.className='account-id-controls';
 const idInput=document.createElement('input');idInput.type='text';idInput.minLength=3;idInput.maxLength=24;idInput.autocomplete='username';idInput.placeholder='Новый ID';idInput.setAttribute('aria-label','Новый ID пользователя');idInput.value=me.username;
 const idPassword=document.createElement('input');idPassword.type='password';idPassword.autocomplete='current-password';idPassword.placeholder='Текущий пароль';idPassword.setAttribute('aria-label','Пароль для смены ID');
 const idButton=document.createElement('button');idButton.type='button';idButton.className='secondary';
 const availableAt=me.username_change_available_at;const cooldown=availableAt?Math.max(0,availableAt*1000-Date.now()):0;
 if(cooldown>0){idInput.disabled=true;idPassword.disabled=true;idButton.disabled=true;idButton.textContent='ID доступен '+new Date(availableAt*1000).toLocaleDateString()}
 else{idButton.textContent='Изменить ID';idButton.onclick=async()=>{try{await api('/api/account/username',{method:'PATCH',body:JSON.stringify({username:idInput.value.trim(),password:idPassword.value})});resetAccountView();await start()}catch(e){notify(e.message)}}}
 idBox.append(idInput,idPassword,idButton);root.append(idBox);
 const del=document.createElement('button');del.type='button';del.className='secondary';del.textContent='Удалить аккаунт';
 del.onclick=async()=>{if(!await uiConfirm('Удалить аккаунт '+me.username+' вместе с его чатами, памятью и настройками? Это действие нельзя отменить.'))return;const password=await uiPrompt('Для удаления введи пароль этого аккаунта:','',{inputType:'password',autocomplete:'current-password'});if(password===null)return;try{await api('/api/account',{method:'DELETE',body:JSON.stringify({password})});try{localStorage.setItem('moai_accounts',JSON.stringify(getKnownAccounts().filter(x=>x.toLowerCase()!==me.username.toLowerCase())))}catch{}resetAccountView();$('app').classList.add('hidden');$('auth').classList.remove('hidden');$('password').value='';$('username').value=''}catch(e){notify(e.message)}};
 root.append(del);
}
async function loadChats(){baseChats=await api('/api/chats');allChats=baseChats;renderChats()}
async function searchChats(){clearTimeout(searchTimer);const q=$('chatSearch').value.trim();const requestId=++searchRequestId;if(q.length<2){allChats=baseChats;renderChats();return}searchTimer=setTimeout(async()=>{try{const results=await api('/api/search?q='+encodeURIComponent(q));if(requestId!==searchRequestId)return;allChats=results.map(c=>({...c,search_match:true}));renderChats()}catch(e){if(requestId===searchRequestId)console.warn('Search failed',e)}},320)}
function iconSvg(name){const paths={sun:'<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42"/>',moon:'<path d="M20.5 14.2A8.5 8.5 0 0 1 9.8 3.5 8.7 8.7 0 1 0 20.5 14.2Z"/>',copy:'<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V5a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h3"/>',mic:'<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10v2a7 7 0 0 0 14 0v-2m-7 9v3m-4 0h8"/>',camera:'<path d="M14 5h-4l-1.5 2H5a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3L14 5Z"/><circle cx="12" cy="13" r="3"/>',image:'<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/>',send:'<path d="M12 19V5m-7 7 7-7 7 7"/>',thumbup:'<path d="M7 10v11H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3Zm0 0 5-8a3 3 0 0 1 2 3l-1 5h5a2 2 0 0 1 2 2l-2 7a2 2 0 0 1-2 2H7"/>',thumbdown:'<path d="M7 14V3H4a2 2 0 0 0-2 2v7a2 2 0 0 0 2 2h3Zm0 0 5 8a3 3 0 0 0 2-3l-1-5h5a2 2 0 0 0 2-2l-2-7a2 2 0 0 0-2-2H7"/>',check:'<path d="m5 12 4 4L19 6"/>',agents:'<rect x="3" y="7" width="18" height="13" rx="4"/><path d="M12 3v4M8 13h.01M16 13h.01M9 17h6"/>',settings:'<path d="M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8Z"/><path d="m19.4 15 .1.1 1.4 1.1-1.4 2.4-1.7-.7a8 8 0 0 1-1.7 1l-.3 1.8h-2.8l-.3-1.8a8 8 0 0 1-1.7-1l-1.7.7-1.4-2.4 1.4-1.1a7 7 0 0 1 0-2l-1.4-1.1 1.4-2.4 1.7.7a8 8 0 0 1 1.7-1l.3-1.8h2.8l.3 1.8a8 8 0 0 1 1.7 1l1.7-.7 1.4 2.4-1.4 1.1a7 7 0 0 1 0 2Z"/>',memory:'<path d="M9 3H5a2 2 0 0 0-2 2v4h3v6H3v4a2 2 0 0 0 2 2h4v-3h6v3h4a2 2 0 0 0 2-2v-4h-3V9h3V5a2 2 0 0 0-2-2h-4v3H9V3Z"/><path d="M9 9h6v6H9z"/>'};return '<svg class="icon-svg" viewBox="0 0 24 24" aria-hidden="true">'+(paths[name]||'')+'</svg>'}
function applyTheme(theme){const selected=theme==='light'?'light':'dark';if(document.documentElement.dataset.theme===selected)return;document.documentElement.dataset.theme=selected;const button=$('themeToggle');if(button){button.innerHTML=iconSvg(selected==='dark'?'sun':'moon');button.title=selected==='dark'?'Включить светлую тему':'Включить тёмную тему';button.setAttribute('aria-label',button.title)}}
function applyAgentUI(){
 const a=userSettings.agent||'anna',name=a==='mark'?'Марк':'Анна';
 document.documentElement.dataset.agent=a;
 $('agentBadge').dataset.agent=a;
 $('agentBadge').innerHTML=iconSvg('agents')+'<span class="agent-picker-dot"></span>';
 $('agentBadge').setAttribute('aria-label','Выбрать агента. Сейчас: '+name);
 $('agentBadge').title='Выбрать агента · '+name;
 $('prompt').placeholder=a==='anna'?'Спроси Анну или добавь фото/видео…':'Напиши сообщение Марку…';
 document.querySelectorAll('#agentMenu button[data-agent]').forEach(button=>button.classList.toggle('active',button.dataset.agent===a));
 const welcome=$('messages').querySelector('.welcome');
 if(welcome){
  welcome.querySelector('.welcome-mark').textContent=a==='anna'?'✦':'М';
  welcome.querySelector('h1').textContent='Привет! Я '+name+'.';
  welcome.querySelector('p').textContent=a==='anna'?'Главный ИИ-агент moAI. Решаю сложные задачи и анализирую фото и видео.':'Твой повседневный ИИ-помощник от moAI. С чего начнём?';
 }
}
function toggleAgentMenu(){const menu=$('agentMenu');menu.classList.toggle('hidden');$('agentBadge').setAttribute('aria-expanded',String(!menu.classList.contains('hidden')))}
async function activateAgentChat(agent){
 clearSelectedImages();chatOpenToken++;clearTimeout(searchTimer);searchRequestId++;chatHasMore=false;chatBefore=null;chatLoadingOlder=false;
 $('chatSearch').value='';
 userSettings.agent=agent;$('settingAgent').value=agent;applyAgentUI();newChat(true);
 const recent=baseChats.find(chat=>(chat.agent||'mark')===agent);
 if(recent)await openChat(recent.id,{refreshList:false});
}
let agentSwitchBusy=false;
async function selectAgent(agent){
 if(!['mark','anna'].includes(agent)||agentSwitchBusy)return;
 const previous=userSettings.agent||'anna';
 $('agentMenu').classList.add('hidden');$('agentBadge').setAttribute('aria-expanded','false');
 if(previous===agent)return;
 agentSwitchBusy=true;
 const buttons=[...document.querySelectorAll('#agentMenu button[data-agent]')];
 buttons.forEach(button=>button.disabled=true);
 userSettings.agent=agent;$('settingAgent').value=agent;applyAgentUI();
 try{
  await activateAgentChat(agent);
  const result=await api('/api/settings',{method:'PATCH',body:JSON.stringify({agent})});
  if(result.settings)userSettings={...userSettings,...result.settings,agent};
  applyAgentUI();
 }catch(error){
  userSettings.agent=previous;$('settingAgent').value=previous;applyAgentUI();
  try{await activateAgentChat(previous)}catch(restoreError){console.warn('Could not restore previous agent chat',restoreError)}
  notify('Не удалось переключить агента: '+error.message);
 }finally{
  agentSwitchBusy=false;
  buttons.forEach(button=>button.disabled=false);
 }
}
function toggleMediaMenu(force){
 const menu=$('mediaMenu'),open=typeof force==='boolean'?force:menu.classList.contains('hidden');
 menu.classList.toggle('hidden',!open);
 $('photoAttachBtn').setAttribute('aria-expanded',String(open));
}
function toggleToolFolder(force){const menu=$('toolFolderMenu'),open=typeof force==='boolean'?force:menu.classList.contains('hidden');menu.classList.toggle('hidden',!open);$('toolFolderToggle').setAttribute('aria-expanded',String(open))}
document.addEventListener('click',e=>{if(!e.target.closest('.agent-picker')){$('agentMenu').classList.add('hidden');$('agentBadge').setAttribute('aria-expanded','false')}if(!e.target.closest('.media-picker'))toggleMediaMenu(false);if(!e.target.closest('.tool-folder'))toggleToolFolder(false)});

async function toggleTheme(){
 if(themeSaving)return;
 themeSaving=true;
 const previous=userSettings.theme==='light'?'light':'dark',next=previous==='dark'?'light':'dark';
 applyTheme(next);$('themeToggle').disabled=true;
 try{const result=await api('/api/settings',{method:'PATCH',body:JSON.stringify({theme:next})});userSettings=result.settings;$('settingTheme').value=next}
 catch(e){applyTheme(previous);notify('Не удалось сохранить тему: '+e.message)}
 finally{themeSaving=false;$('themeToggle').disabled=false}
}
async function loadSettings(){try{userSettings=await api('/api/settings');applyTheme(userSettings.theme);fillSettings()}catch(e){console.warn('Could not load personalization settings',e)}}
function fillSettings(){const v=userSettings;$('settingTheme').value=v.theme||'dark';$('settingAgent').value=v.agent||'anna';$('settingTone').value=v.response_tone||'natural';$('settingExplanation').value=v.explanation_level||'normal';$('settingNickname').value=v.nickname||'';$('settingAbout').value=v.about||'';$('settingInstructions').value=v.custom_instructions||'';$('settingStyle').value=v.response_style||'friendly';$('settingLength').value=v.response_length||'balanced';$('settingEmojis').checked=v.use_emojis!==false;$('settingProactive').checked=v.proactive!==false;$('settingWeb').checked=v.web_search_enabled!==false;updateAgentDescription();applyAgentUI()}
function openSettings(){closeMemory();toggleHistory(false);fillSettings();setSettingsTab('settings');$('settingsStatus').textContent='Изменения применятся к следующим ответам.';$('settingsOverlay').classList.remove('hidden');document.getElementById('liquidGlassDock')?.querySelectorAll('button[data-view]').forEach(button=>{if(button.dataset.view==='settings')button.setAttribute('aria-current','page');else button.removeAttribute('aria-current')})}
function setSettingsTab(tab){const selected=['settings','personalization'].includes(tab)?tab:'settings';document.querySelectorAll('[data-settings-tab]').forEach(button=>button.classList.toggle('active',button.dataset.settingsTab===selected));document.querySelectorAll('.settings-tab-panel').forEach(panel=>panel.classList.toggle('hidden',panel.dataset.settingsPanel!==selected));}
async function loadAgentUsage(){try{agentUsage=await api('/api/usage')}catch(error){agentUsage=null;console.warn('Could not load agent usage',error)}}
function updateAgentDescription(){
 const agent=$('settingAgent').value==='anna'?'anna':'mark';
 const descriptions={anna:'Главный агент moAI · Глубокий анализ, математика, программирование, исследования, фото и видео.',mark:'Повседневный помощник moAI · Короткие ответы на обычные вопросы.'};
 const usage=agentUsage?.agents?.[agent];
 let quota='';
 if(usage){quota=usage.unlimited?' Без дневного лимита.':` Сегодня использовано ${usage.used} из ${usage.limit}; осталось ${usage.remaining}. Сброс по UTC.`}
 else if(agent==='anna')quota=' Не удалось загрузить дневной лимит.';
 $('agentDescription').textContent=descriptions[agent]+quota;
 const annaOption=$('agentMenu')?.querySelector('button[data-agent="anna"] small');
 if(annaOption){const annaUsage=agentUsage?.agents?.anna;annaOption.textContent='Главный агент · сложные задачи, фото и видео'+(annaUsage?' · осталось '+annaUsage.remaining+' из '+annaUsage.limit:'')}
 const badge=$('agentBadge');if(badge){const base='Выбрать агента. Сейчас: '+(agent==='anna'?'Анна':'Марк');badge.setAttribute('aria-label',base+(usage&&!usage.unlimited?'; осталось запросов сегодня: '+usage.remaining:''));badge.title=base+(usage&&!usage.unlimited?' · осталось '+usage.remaining+' запросов сегодня':'')}
}
$('settingAgent').addEventListener('change',updateAgentDescription);
let onboardingStep=0;
const RELEASE_VERSION='3.5.0';
const onboardingSteps=[
  ['Добро пожаловать в moAI','Твоя AI-платформа с Анной и Марком.'],
  ['Твои чаты','Общайся с ИИ-агентами и продолжай диалоги в любое время.'],
  ['Архив','Сохранённые чаты и поиск по истории собраны в одном месте.'],
  ['Твой аккаунт','Управляй профилем и безопасностью в настройках.'],
  ['Персонализация','Настрой внешний вид и поведение moAI под себя.']
 ];
function showOnboarding(){onboardingStep=0;renderOnboarding();$('onboardingOverlay').classList.remove('hidden')}
function renderOnboarding(){const step=onboardingSteps[onboardingStep];$('onboardingTitle').textContent=step[0];$('onboardingText').textContent=step[1];$('onboardingIllustration').textContent=['✦','▤','◉','✧','⚙'][onboardingStep];for(let i=0;i<5;i++)$('onboardDot'+i).classList.toggle('active',i===onboardingStep);$('onboardingNext').textContent=onboardingStep===4?'Начать':'Далее'}
async function finishOnboarding(){try{const result=await api('/api/settings',{method:'PATCH',body:JSON.stringify({onboarding_completed:true})});userSettings=result.settings||userSettings;$('onboardingOverlay').classList.add('hidden')}catch(e){notify('Не удалось сохранить знакомство: '+e.message)}}
function nextOnboarding(){if(onboardingStep<4){onboardingStep++;renderOnboarding()}else finishOnboarding()}
function skipOnboarding(){finishOnboarding()}
function closeSettings(){$('settingsOverlay').classList.add('hidden');document.getElementById('liquidGlassDock')?.querySelectorAll('button[data-view]').forEach(button=>{if(button.dataset.view==='chat')button.setAttribute('aria-current','page');else button.removeAttribute('aria-current')})}
async function saveSettings(event){
 event.preventDefault();
 const previousAgent=userSettings.agent||'anna';
 const values={theme:$('settingTheme').value,agent:$('settingAgent').value,response_tone:$('settingTone').value,explanation_level:$('settingExplanation').value,nickname:$('settingNickname').value.trim(),about:$('settingAbout').value.trim(),custom_instructions:$('settingInstructions').value.trim(),response_style:$('settingStyle').value,response_length:$('settingLength').value,use_emojis:$('settingEmojis').checked,proactive:$('settingProactive').checked,web_search_enabled:$('settingWeb').checked};
 const button=$('settingsOverlay').querySelector('button[type="submit"]');button.disabled=true;$('settingsStatus').textContent='Сохраняю…';
 try{
  const result=await api('/api/settings',{method:'PATCH',body:JSON.stringify(values)});userSettings=result.settings||values;applyTheme(userSettings.theme);
  if(previousAgent!==userSettings.agent)await activateAgentChat(userSettings.agent);else applyAgentUI();
  $('settingsStatus').textContent='Сохранено в аккаунте ✓';setTimeout(closeSettings,550)
 }catch(e){$('settingsStatus').textContent='Не удалось сохранить: '+e.message}
 finally{button.disabled=false}
}
function renderChats(){
 const q=($('chatSearch')?.value||'').trim().toLowerCase();
 const visible=allChats.filter(c=>c.search_match||!q||(c.title||'').toLowerCase().includes(q));
 const fragment=document.createDocumentFragment();
 const groups=[
  {id:'anna',name:'Анна',kind:'Главный агент'},
  {id:'mark',name:'Марк',kind:'Обычный'}
 ];
 groups.forEach(group=>{
  const chats=visible.filter(c=>(c.agent||'mark')===group.id);
  if(!chats.length)return;
  const section=document.createElement('section');section.className='chat-group';
  const heading=document.createElement('div');heading.className='chat-group-title';heading.dataset.agent=group.id;
  heading.textContent=group.name+' · '+group.kind;section.append(heading);
  chats.forEach(c=>{
   const row=document.createElement('div');row.className='chatrow';
   const b=document.createElement('button');b.type='button';b.className='chatitem'+(c.id===currentChat?' active':'');b.textContent=c.title;b.onclick=()=>openChat(c.id);row.append(b);
   const tools=document.createElement('div');tools.className='chattools';
   const rename=document.createElement('button');rename.className='secondary';rename.textContent='✎';rename.title='Переименовать';rename.onclick=()=>renameChat(c.id,c.title);
   const del=document.createElement('button');del.className='secondary';del.textContent='×';del.title='Удалить чат';del.onclick=()=>removeChat(c.id);
   tools.append(rename,del);row.append(tools);section.append(row);
  });
  fragment.append(section);
 });
 if(!visible.length){const empty=document.createElement('div');empty.className='small chat-empty';empty.textContent=q?'Ничего не найдено.':'Пока нет сохранённых чатов.';fragment.append(empty)}
 $('chatList').replaceChildren(fragment);
}
async function renameChat(id,title){const next=await uiPrompt('Новое название чата:',title);if(!next||!next.trim())return;try{await api('/api/chats/'+id,{method:'PATCH',body:JSON.stringify({title:next.trim()})});if(currentChat===id)$('chatTitle').textContent=next.trim();await loadChats()}catch(e){notify(e.message)}}
async function removeChat(id){if(!await uiConfirm('Удалить этот чат без возможности восстановления?'))return;try{await api('/api/chats/'+id,{method:'DELETE'});if(currentChat===id)newChat();await loadChats()}catch(e){notify(e.message)}}
function newChat(skipRefresh=false){clearSelectedImages();currentChat=null;chatOpenToken++;chatHasMore=false;chatBefore=null;chatLoadingOlder=false;$('chatTitle').textContent='Новый чат';$('messages').innerHTML='<div class="welcome"><div class="welcome-mark">✦</div><h1>Привет! Я Анна.</h1><p>Главный ИИ-агент moAI. С чего начнём?</p></div>';applyAgentUI();$('messages').scrollTop=0;toggleHistory(false);if(!skipRefresh)loadChats()}
function renderMarkdown(source){
 const esc=s=>String(s).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
 const safeUrl=s=>{try{const u=new URL(s);return /^https?:$/.test(u.protocol)?u.href:null}catch(e){return null}};
 const blocks=[];
 let x=String(source||"").replace(/```([a-zA-Z0-9_+-]*)\n([\s\S]*?)```/g,(m,lang,code)=>{const id=blocks.length;blocks.push('<pre><code'+(lang?' class="language-'+esc(lang)+'"':'')+'>'+esc(code.replace(/\n$/,''))+'</code></pre>');return '\n@@BLOCK'+id+'@@\n'});
 x=esc(x);
 x=x.replace(/(^\|.+\|\n\|[\s:|\-]+\|\n(?:\|.+\|(?:\n|$))*)/gm,raw=>{const rows=raw.trim().split('\n').filter((_,i)=>i!==1).map(line=>line.replace(/^\||\|$/g,'').split('|').map(cell=>cell.trim()));if(!rows.length)return raw;return '<table><thead><tr>'+rows[0].map(cell=>'<th>'+cell+'</th>').join('')+'</tr></thead><tbody>'+rows.slice(1).map(row=>'<tr>'+row.map(cell=>'<td>'+cell+'</td>').join('')+'</tr>').join('')+'</tbody></table>'});
 x=x.replace(/!\[([^\]]*)\]\((https?:\/\/[^)\s]+)\)/g,(m,a,u)=>{const v=safeUrl(u);return v?'<img src="'+esc(v)+'" alt="'+a+'" loading="lazy">':a});
 x=x.replace(/\[(?:video|видео)\]\((https?:\/\/[^)\s]+)\)/gi,(m,u)=>{const v=safeUrl(u);if(!v)return m;const path=new URL(v).pathname.toLowerCase();return /\.(mp4|webm|mov|m4v|ogv)$/.test(path)?'<video class="shared-video" controls playsinline preload="metadata"><source src="'+esc(v)+'"></video>':'<a href="'+esc(v)+'" target="_blank" rel="noopener noreferrer">Открыть видео</a>'});
 x=x.replace(/\[(?:audio|music|музыка|аудио)\]\((https?:\/\/[^)\s]+)\)/gi,(m,u)=>{const v=safeUrl(u);if(!v)return m;const path=new URL(v).pathname.toLowerCase();return /\.(mp3|m4a|aac|wav|ogg|flac)$/.test(path)?'<audio class="shared-audio" controls preload="metadata"><source src="'+esc(v)+'"></audio>':'<a href="'+esc(v)+'" target="_blank" rel="noopener noreferrer">Открыть аудио</a>'});
 x=x.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,(m,a,u)=>{const v=safeUrl(u);return v?'<a href="'+esc(v)+'" target="_blank" rel="noopener noreferrer">'+a+'</a>':a});
 x=x.replace(/`([^`\n]+)`/g,'<code>$1</code>');
 x=x.replace(/\*\*(.+?)\*\*/g,"<strong>$1</strong>").replace(/(^|[^*])\*([^*\n]+)\*/g,"$1<em>$2</em>");
 x=x.replace(/^### (.+)$/gm,"<h3>$1</h3>").replace(/^## (.+)$/gm,"<h2>$1</h2>").replace(/^# (.+)$/gm,"<h1>$1</h1>");
 x=x.replace(/^&gt; ?(.+)$/gm,'<blockquote>$1</blockquote>').replace(/^---+$/gm,'<hr>');
 x=x.replace(/^[-*] (.+)$/gm,"<li>$1</li>").replace(/(?:<li>.*<\/li>\n?)+/g,m=>"<ul>"+m+"</ul>");
 x=x.replace(/^\d+\. (.+)$/gm,"<li>$1</li>");
 x=x.split(/\n{2,}/).map(p=>{if(/^@@BLOCK\d+@@$/.test(p.trim()))return p.trim();if(/^<(h[1-3]|ul|ol|li|img|table|blockquote|hr|pre)/.test(p))return p;return "<p>"+p.replace(/\n/g,"<br>")+"</p>"}).join("");
 return x.replace(/@@BLOCK(\d+)@@/g,(m,id)=>blocks[Number(id)]||"");
}
async function copyMessage(content,button){try{navigator.clipboard.writeText(content).then(()=>{button.innerHTML=iconSvg('check');button.title='Скопировано';setTimeout(()=>{button.innerHTML=iconSvg('copy');button.title='Скопировать ответ'},1400)})}catch(e){notify('Не удалось скопировать. Проверь разрешение буфера обмена.')}}
function escapeCodeHtml(value){return String(value).replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function highlightCode(source,language){
 const lang=(language||'').toLowerCase();
 const keywords=lang==='python'?'and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield True False None':'const let var function return if else for while do class extends new this async await try catch finally throw import from export default switch case break continue null undefined true false';
 const pattern=/(\/\/[^\n]*|#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|<\/?[A-Za-z][^>]*>|\b\d+(?:\.\d+)?\b|\b[A-Za-z_$][\w$]*\b)/g;
 return String(source).split(pattern).map(part=>{
  if(!part)return '';
  let kind='';
  if(part.startsWith('//')||(lang==='python'&&part.startsWith('#')))kind='comment';
  else if((part[0]==='"'||part[0]==="'"||part[0]==='`'))kind='string';
  else if(part.startsWith('<')&&part.endsWith('>'))kind='tag';
  else if(/^\d/.test(part))kind='number';
  else if((' '+keywords+' ').includes(' '+part+' '))kind='keyword';
  const safe=escapeCodeHtml(part);return kind?'<span class="code-token-'+kind+'">'+safe+'</span>':safe;
 }).join('');
}
function enhanceCodeBlocks(root){
 root.querySelectorAll('pre').forEach(pre=>{
  if(pre.dataset.enhanced==='1')return;pre.dataset.enhanced='1';
  const code=pre.querySelector('code');if(!code)return;
  const match=(code.className||'').match(/language-([\w+-]+)/),language=match?match[1]:'';
  const raw=code.textContent||'';
  if(language)code.innerHTML=highlightCode(raw,language);
  const copy=document.createElement('button');copy.type='button';copy.className='code-copy';copy.textContent='Копировать';
  copy.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(raw);copy.textContent='Скопировано';setTimeout(()=>{copy.textContent='Копировать'},1300)}catch{copy.textContent='Не удалось'}});
  pre.append(copy);
 });
}
function streamAssistantMessage(wrap,content){
 const node=wrap&&wrap.querySelector('.msg.assistant');if(!node)return Promise.resolve();
 const full=String(content||'');
 if(window.matchMedia('(prefers-reduced-motion: reduce)').matches){node.innerHTML=renderMarkdown(full);enhanceCodeBlocks(node);return Promise.resolve()}
 node.textContent='';node.classList.add('stream-cursor');
 let index=0,last=performance.now();
 return new Promise(resolve=>{
  const tick=now=>{
   if(!node.isConnected){resolve();return}
   const elapsed=Math.max(0,now-last);last=now;
   index=Math.min(full.length,index+Math.max(1,Math.floor(elapsed*.075)));
   node.textContent=full.slice(0,index);
   if(index<full.length){requestAnimationFrame(tick);return}
   node.classList.remove('stream-cursor');node.innerHTML=renderMarkdown(full);enhanceCodeBlocks(node);
   const messages=$('messages');messages.scrollTop=messages.scrollHeight;resolve();
  };
  requestAnimationFrame(tick);
 });
}

function startVoiceInput(){const SpeechRecognition=window.SpeechRecognition||window.webkitSpeechRecognition;if(!SpeechRecognition){notify('Голосовой ввод пока не поддерживается этим браузером. Попробуй Chrome или используй диктовку клавиатуры.');return}if(voiceRecognition){voiceRecognition.stop();return}const recognition=new SpeechRecognition();voiceRecognition=recognition;recognition.lang='ru-RU';recognition.interimResults=false;recognition.maxAlternatives=1;$('voiceBtn').classList.add('listening');$('voiceBtn').innerHTML='●';recognition.onresult=e=>{const transcript=e.results[0][0].transcript;$('prompt').value=($('prompt').value.trim()+' '+transcript).trim()};recognition.onerror=()=>{};recognition.onend=()=>{voiceRecognition=null;$('voiceBtn').classList.remove('listening');$('voiceBtn').innerHTML=iconSvg('mic')};try{recognition.start()}catch(e){voiceRecognition=null;$('voiceBtn').classList.remove('listening');$('voiceBtn').innerHTML=iconSvg('mic')}}
function addMsg(role,content,messageId=null,existingRating=null,shouldScroll=true,target=$('messages'),messageAgent=null){
  const welcome=$('messages').querySelector('.welcome');
  if(welcome)welcome.remove();
  const wrap=document.createElement('div');
  wrap.className='message-wrap'+(shouldScroll?' msg-enter':'');
  const d=document.createElement('div');
  d.className='msg '+role;
  if(role==='assistant'){
    const agent=(messageAgent||userSettings.agent||'anna');
    const identity={mark:['М','Марк'],anna:['✦','Анна']}[agent]||['✦','Анна'];
    const meta=document.createElement('div');meta.className='assistant-meta';
    const avatar=document.createElement('span');avatar.className='assistant-avatar';avatar.textContent=identity[0];
    const label=document.createElement('span');label.textContent=identity[1];
    meta.append(avatar,label);wrap.append(meta);
    d.innerHTML=renderMarkdown(content);
  }else d.textContent=content;
  wrap.append(d);
  if(role==='assistant'){
    const tools=document.createElement('div');
    tools.className='msg-tools';
    const copy=document.createElement('button');copy.type='button';copy.className='secondary icon-btn';copy.title='Скопировать ответ';copy.setAttribute('aria-label','Скопировать ответ');copy.innerHTML=iconSvg('copy');copy.onclick=()=>copyMessage(content,copy);tools.append(copy);
    const choices=[];
    for(const [label,rating,icon] of [['Полезно',1,'thumbup'],['Не помогло',-1,'thumbdown']]){
      const b=document.createElement('button');
      b.type='button';
      b.className='secondary';
      b.title=label;b.setAttribute('aria-label',label);b.innerHTML=iconSvg(icon);
      b.setAttribute('aria-pressed','false');
      if(existingRating!==null){b.disabled=true;if(existingRating===rating){b.classList.add('selected');b.innerHTML=iconSvg('check');b.title=rating===1?'Оценено: полезно':'Оценено: не помогло';b.setAttribute('aria-pressed','true');}}
      b.onclick=async()=>{
        if(choices.some(x=>x.disabled))return;
        choices.forEach(x=>x.disabled=true);
        b.classList.add('selected');
        b.setAttribute('aria-pressed','true');
        b.innerHTML=iconSvg('check');b.title='Спасибо за оценку';
        try{
          await api('/api/feedback',{method:'POST',body:JSON.stringify({rating,chat_id:currentChat,message_id:messageId})});
        }catch(e){
          choices.forEach(x=>{x.disabled=false;x.classList.remove('selected');x.setAttribute('aria-pressed','false')});
          b.innerHTML=iconSvg(icon);
          notify(e.message);
        }
      };
      choices.push(b);
      tools.append(b);
    }
    wrap.append(tools);
  }
  target.append(wrap);
  if(shouldScroll&&target===$('messages'))$('messages').scrollTo({top:$('messages').scrollHeight,behavior:window.matchMedia('(prefers-reduced-motion: reduce)').matches?'auto':'smooth'});
  return wrap;
}
async function openChat(id,options={}){
 clearSelectedImages();const token=++chatOpenToken;
 try{
  const d=await api('/api/chats/'+id+'?limit=80');if(token!==chatOpenToken)return;
  const chatAgent=d.chat.agent||'anna';const changedAgent=(userSettings.agent||'anna')!==chatAgent;
  currentChat=id;chatHasMore=!!d.has_more;chatBefore=d.next_before;
  if(changedAgent){userSettings.agent=chatAgent;$('settingAgent').value=chatAgent;applyAgentUI();api('/api/settings',{method:'PATCH',body:JSON.stringify({agent:chatAgent})}).catch(e=>console.warn('Could not persist active agent',e))}
  $('chatTitle').textContent=d.chat.title;$('messages').replaceChildren();
  const fragment=document.createDocumentFragment();d.messages.forEach(m=>addMsg(m.role,m.content,m.id,m.feedback_rating,false,fragment,m.agent));
  $('messages').replaceChildren(fragment);$('messages').scrollTop=$('messages').scrollHeight;toggleHistory(false);
  if(options.refreshList!==false){if($('chatSearch').value.trim().length>=2)await searchChats();else await loadChats()}
 }catch(e){if(token===chatOpenToken)notify(e.message)}
}
async function loadOlderMessages(){if(!currentChat||!chatHasMore||chatLoadingOlder||!chatBefore)return;chatLoadingOlder=true;const chatId=currentChat,before=chatBefore,oldHeight=$('messages').scrollHeight,oldTop=$('messages').scrollTop;try{const d=await api('/api/chats/'+chatId+'?before='+before+'&limit=80');if(currentChat!==chatId)return;const fragment=document.createDocumentFragment();d.messages.forEach(m=>addMsg(m.role,m.content,m.id,m.feedback_rating,false,fragment,m.agent));$('messages').prepend(fragment);chatHasMore=!!d.has_more;chatBefore=d.next_before;$('messages').scrollTop=$('messages').scrollHeight-oldHeight+oldTop}catch(e){console.warn('Could not load older messages',e)}finally{chatLoadingOlder=false}}
function clearSelectedImages(){
 selectedImages=[];
 const preview=$('imagePreview');
 if(preview){preview.replaceChildren();preview.classList.add('hidden')}
}
function renderSelectedImages(){
 const preview=$('imagePreview');preview.replaceChildren();
 if(!selectedImages.length){preview.classList.add('hidden');return}
 preview.classList.remove('hidden');
 selectedImages.forEach((item,index)=>{
  const tile=document.createElement('div');tile.className='image-preview-item';
  const img=document.createElement('img');img.src=item.data;img.alt='Выбранное фото '+(index+1);
  const remove=document.createElement('button');remove.type='button';remove.className='image-remove';remove.textContent='×';remove.setAttribute('aria-label','Удалить фото');
  remove.onclick=()=>{selectedImages.splice(index,1);renderSelectedImages()};
  tile.append(img,remove);preview.append(tile);
 });
}
function compressImage(file){
 return new Promise((resolve,reject)=>{
  const reader=new FileReader();
  reader.onerror=()=>reject(Error('Не удалось прочитать файл.'));
  reader.onload=()=>{
   const img=new Image();
   img.onerror=()=>reject(Error('Не удалось открыть изображение. Попробуй сохранить его как JPG или PNG.'));
   img.onload=()=>{
    const maxSide=1800,scale=Math.min(1,maxSide/Math.max(img.naturalWidth,img.naturalHeight));
    const canvas=document.createElement('canvas');
    canvas.width=Math.max(1,Math.round(img.naturalWidth*scale));
    canvas.height=Math.max(1,Math.round(img.naturalHeight*scale));
    const ctx=canvas.getContext('2d');
    if(!ctx){reject(Error('Не удалось обработать изображение.'));return}
    ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,0,0,canvas.width,canvas.height);
    let quality=.88,data=canvas.toDataURL('image/jpeg',quality);
    while(data.length>11_000_000&&quality>.5){quality-=.1;data=canvas.toDataURL('image/jpeg',quality)}
    if(data.length>11_200_000){reject(Error('Фото слишком большое. Выбери изображение поменьше.'));return}
    resolve(data);
   };
   img.src=reader.result;
  };
  reader.readAsDataURL(file);
 });
}
async function handleImageSelection(event){
 const files=[...(event.target.files||[])];event.target.value='';
 if(!files.length)return;
 if((userSettings.agent||'anna')!=='anna'){notify('Фото и видео доступны только Анне.');return}
 if(selectedImages.length+files.length>3){notify('За один запрос можно добавить не больше 3 фото.');return}
 const button=$('photoAttachBtn');
 button.disabled=true;
 try{
  for(const file of files){
   if(!file.type.startsWith('image/'))throw Error('Можно выбрать только изображения.');
   selectedImages.push({data:await compressImage(file)});
  }
  renderSelectedImages();
 }catch(error){notify(error.message)}
 finally{button.disabled=false}
}

async function extractVideoFrames(file){
 if(file.size>30*1024*1024)throw Error('Видео должно быть не больше 30 МБ.');
 const url=URL.createObjectURL(file),video=document.createElement('video');video.preload='metadata';video.muted=true;video.playsInline=true;video.src=url;
 try{
  await new Promise((resolve,reject)=>{video.onloadedmetadata=resolve;video.onerror=()=>reject(Error('Не удалось открыть видео.'));});
  if(!Number.isFinite(video.duration)||video.duration<=0||video.duration>60)throw Error('Пока можно анализировать видео длительностью до 60 секунд.');
  const frames=[];
  for(const time of [...new Set([Math.min(.1,video.duration/4),video.duration/2,Math.max(0,video.duration-.15)])]){
   await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>finish(Error('Видео слишком долго обрабатывается. Попробуй короткий MP4 или WebM.')),12000);
    const finish=error=>{clearTimeout(timer);video.removeEventListener('seeked',onSeeked);video.removeEventListener('error',onError);error?reject(error):resolve()};
    const onSeeked=()=>finish();
    const onError=()=>finish(Error('Не удалось прочитать кадр видео.'));
    video.addEventListener('seeked',onSeeked,{once:true});video.addEventListener('error',onError,{once:true});
    try{video.currentTime=time}catch(error){finish(Error('Не удалось перейти к кадру видео.'))}
   });
   const scale=Math.min(1,1280/Math.max(video.videoWidth,video.videoHeight)),canvas=document.createElement('canvas');
   canvas.width=Math.max(1,Math.round(video.videoWidth*scale));canvas.height=Math.max(1,Math.round(video.videoHeight*scale));
   const ctx=canvas.getContext('2d');if(!ctx)throw Error('Не удалось обработать кадр видео.');
   ctx.drawImage(video,0,0,canvas.width,canvas.height);frames.push({data:canvas.toDataURL('image/jpeg',.82),fromVideo:true});
  }
  return frames;
 }finally{URL.revokeObjectURL(url);video.removeAttribute('src');video.load();}
}
async function handleVideoSelection(event){
 const file=event.target.files?.[0];event.target.value='';if(!file)return;
 if((userSettings.agent||'anna')!=='anna'){notify('Анализ видео доступен только Анне.');return}
 if(!file.type.startsWith('video/')){notify('Выбери видеофайл.');return}
 const button=$('videoBtn');button.disabled=true;
 try{selectedImages=await extractVideoFrames(file);renderSelectedImages()}
 catch(error){notify(error.message)}finally{button.disabled=false}
}

async function send(e){
 e.preventDefault();if(busy)return;
 const message=$('prompt').value.trim(),requestAgent=userSettings.agent||'anna';
 if(requestAgent!=='anna'&&selectedImages.length){notify('Фото и видео доступны только Анне.');return}
 if(!message&&!selectedImages.length)return;
 const hasVideoFrames=selectedImages.some(item=>item.fromVideo);const finalMessage=(message||(requestAgent==='anna'?'Подробно проанализируй приложенные материалы.':'Подробно проанализируй приложенное изображение.'))+(hasVideoFrames?'\n\nЭто последовательные кадры из одного видео. Проанализируй происходящее и изменения между кадрами; звук видео не передан.':'');
 const requestImages=selectedImages.map(item=>item.data);
 const requestChatId=currentChat,requestOpenToken=chatOpenToken;
 busy=true;$('sendBtn').disabled=true;$('prompt').value='';resizeComposer();
 const userWrap=addMsg('user',finalMessage+(requestImages.length?'  📎 '+(hasVideoFrames?'кадры видео: ':'фото: ')+requestImages.length:''));
 if(requestImages.length&&userWrap){
  const bubble=userWrap.querySelector('.msg.user'),media=document.createElement('div');media.className='sent-media';
  requestImages.forEach((src,index)=>{const image=document.createElement('img');image.src=src;image.alt=hasVideoFrames?'Кадр видео '+(index+1):'Прикреплённое фото '+(index+1);image.loading='lazy';media.append(image)});
  bubble.append(media);
 }
 const waitWrap=document.createElement('div');waitWrap.className='message-wrap msg-enter';
 const wait=document.createElement('div');wait.className='msg assistant';
 const agentName={anna:'Анна',mark:'Марк'}[requestAgent]||'Анна';
 wait.setAttribute('aria-label',agentName+' печатает');
 wait.innerHTML='<span class="typing-dots"><i></i><i></i><i></i></span>';
 waitWrap.append(wait);$('messages').append(waitWrap);$('messages').scrollTop=$('messages').scrollHeight;
 const stillShowingRequest=()=>chatOpenToken===requestOpenToken&&currentChat===requestChatId;
 try{
  const data=await api('/api/chat',{method:'POST',timeoutMs:100000,body:JSON.stringify({message:finalMessage,chat_id:requestChatId,agent:requestAgent,images:requestImages})});
  if(stillShowingRequest()){
   waitWrap.remove();currentChat=data.chat_id;
   if(!requestChatId)$('chatTitle').textContent=finalMessage.replace(/\\s+/g,' ').trim().slice(0,48)||'Новый чат';
   const assistantWrap=addMsg('assistant',data.answer,data.message_id,null,true,$('messages'),data.agent);await streamAssistantMessage(assistantWrap,data.answer);
   clearSelectedImages();
  }else waitWrap.remove();
  await loadAgentUsage();updateAgentDescription();
  const query=($('chatSearch').value||'').trim();
  if(query.length>=2)searchChats();else loadChats().catch(error=>console.warn('Chat list refresh failed',error));
 }catch(error){
  if(stillShowingRequest()){
   wait.className='msg system-error';
   wait.textContent=error.message;
   const label=document.createElement('div');label.className='system-error-label';label.textContent='СИСТЕМА moAI';waitWrap.insertBefore(label,wait);
   const retry=document.createElement('button');retry.type='button';retry.className='secondary system-retry';retry.textContent='Повторить отправку';
   retry.onclick=()=>{waitWrap.remove();if(userWrap)userWrap.remove();$('prompt').value=message;resizeComposer();$('chatForm').requestSubmit()};
   waitWrap.append(retry);
  }else waitWrap.remove();
  $('prompt').value=message;resizeComposer();
 }finally{busy=false;$('sendBtn').disabled=false}
}

let memoryItems=[],editingMemoryId=null;
const memoryLabels={preference:'Предпочтения',interest:'Интересы',goal:'Цели',project:'Проекты',context:'Контекст',other:'Другое'};
async function showMemory(){
  closeSettings();toggleHistory(false);
  try{
    const data=await api('/api/memory');
    memoryItems=data.items||[];
    $('memoryEnabled').checked=!!data.enabled;
    $('memorySearch').value='';
    $('memoryCategoryFilter').value='all';
    renderMemory();
    $('memoryOverlay').classList.remove('hidden');document.getElementById('liquidGlassDock')?.querySelectorAll('button[data-view]').forEach(button=>{if(button.dataset.view==='archive')button.setAttribute('aria-current','page');else button.removeAttribute('aria-current')});
  }catch(e){notify(e.message)}
}
function closeMemory(){$('memoryOverlay').classList.add('hidden');closeMemoryEdit()}
function renderMemory(){
  const q=($('memorySearch').value||'').trim().toLowerCase();
  const category=$('memoryCategoryFilter').value;
  const items=memoryItems.filter(x=>(category==='all'||x.category===category)&&(x.content+' '+(memoryLabels[x.category]||x.category)).toLowerCase().includes(q));
  $('memoryMeta').textContent=memoryItems.length+' '+(memoryItems.length===1?'запись':memoryItems.length<5?'записи':'записей')+' · '+($('memoryEnabled').checked?'память включена':'память выключена');
  $('memoryList').replaceChildren();
  if(!items.length){
    const empty=document.createElement('div');empty.className='memory-empty';
    empty.textContent=memoryItems.length?'По этому запросу ничего не найдено.':'Здесь пока пусто. moAI будет сохранять важные факты из разговоров, а ты можешь добавить запись вручную.';
    $('memoryList').append(empty);return;
  }
  for(const item of items){
    const card=document.createElement('article');card.className='memory-item';
    const top=document.createElement('div');top.className='memory-item-top';
    const categoryLabel=document.createElement('span');categoryLabel.className='memory-category';categoryLabel.textContent=memoryLabels[item.category]||'Другое';
    const importance=document.createElement('span');importance.className='small';importance.textContent='Важность '+item.importance+'/5';
    top.append(categoryLabel,importance);
    const content=document.createElement('p');content.className='memory-item-content';content.textContent=item.content;
    const actions=document.createElement('div');actions.className='memory-item-actions';
    const edit=document.createElement('button');edit.className='secondary';edit.type='button';edit.textContent='Изменить';edit.onclick=()=>openMemoryEdit(item);
    const del=document.createElement('button');del.className='secondary memory-danger';del.type='button';del.textContent='Удалить';del.onclick=()=>deleteMemory(item.id);
    actions.append(edit,del);card.append(top,content,actions);$('memoryList').append(card);
  }
}
async function toggleMemory(enabled){
  try{await api('/api/memory/settings',{method:'PATCH',body:JSON.stringify({enabled})});$('memoryMeta').textContent=enabled?'Память включена — moAI будет учитывать сохранённые факты.':'Память выключена — новые факты сохраняться не будут.';}
  catch(e){$('memoryEnabled').checked=!enabled;notify(e.message)}
}
function openMemoryCreate(){
  editingMemoryId=null;$('memoryEditTitle').textContent='Добавить воспоминание';$('memoryEditContent').value='';$('memoryEditCategory').value='other';$('memoryEditOverlay').classList.remove('hidden');$('memoryEditContent').focus();
}
function openMemoryEdit(item){
  editingMemoryId=item.id;$('memoryEditTitle').textContent='Изменить воспоминание';$('memoryEditContent').value=item.content;$('memoryEditCategory').value=item.category||'other';$('memoryEditOverlay').classList.remove('hidden');
}
function closeMemoryEdit(){editingMemoryId=null;$('memoryEditOverlay').classList.add('hidden')}
async function saveMemoryEdit(event){
  event.preventDefault();
  const content=$('memoryEditContent').value.trim(),category=$('memoryEditCategory').value;
  try{
    if(editingMemoryId){
      await api('/api/memory/'+editingMemoryId,{method:'PATCH',body:JSON.stringify({content,category})});
      memoryItems=memoryItems.map(x=>x.id===editingMemoryId?{...x,content,category}:x);
    }else{
      const result=await api('/api/memory',{method:'POST',body:JSON.stringify({content,category})});
      memoryItems.unshift({id:result.id,content,category,importance:3,created_at:Date.now()/1000,updated_at:Date.now()/1000});
    }
    closeMemoryEdit();renderMemory();
  }catch(e){notify(e.message)}
}
async function deleteMemory(id){
  if(!await uiConfirm('Удалить это воспоминание?'))return;
  try{await api('/api/memory/'+id,{method:'DELETE'});memoryItems=memoryItems.filter(x=>x.id!==id);renderMemory()}
  catch(e){notify(e.message)}
}
async function clearAllMemory(){
  if(!memoryItems.length)return;
  if(!await uiConfirm('Удалить все сохранённые воспоминания? Это действие нельзя отменить.'))return;
  try{await api('/api/memory',{method:'DELETE'});memoryItems=[];renderMemory()}
  catch(e){notify(e.message)}
}
// Track the iPhone visual viewport without reacting to tiny keyboard/scroll jitter.
(function syncVisibleViewport(){
  const vv=window.visualViewport;
  let frame=0,lastHeight=0,lastTop=0;
  const update=()=>{
    if(frame)return;
    frame=requestAnimationFrame(()=>{
      frame=0;
      const height=Math.max(280,Math.round(vv?vv.height:window.innerHeight));
      const top=Math.max(0,Math.round(vv?vv.offsetTop:0));
      // Ignore sub-pixel and toolbar animation noise; it causes needless layout work on iOS.
      if(Math.abs(height-lastHeight)>=24){
        lastHeight=height;
        document.documentElement.style.setProperty('--app-height',height+'px');
      }
      if(Math.abs(top-lastTop)>=4){
        lastTop=top;
        document.documentElement.style.setProperty('--viewport-top',top+'px');
      }
    });
  };
  update();
  if(vv){
    vv.addEventListener('resize',update,{passive:true});
    vv.addEventListener('scroll',update,{passive:true});
  }else{
    window.addEventListener('resize',update,{passive:true});
  }
})();
$('cameraInput').addEventListener('change',handleImageSelection);$('galleryInput').addEventListener('change',handleImageSelection);$('videoInput').addEventListener('change',handleVideoSelection);$('videoBtn').textContent='▣';$('photoAttachBtn').innerHTML=iconSvg('image');$('messages').addEventListener('scroll',()=>{if($('messages').scrollTop<120)loadOlderMessages()},{passive:true});
$('authForm').addEventListener('submit',authSubmit);$('chatForm').addEventListener('submit',send);$('prompt').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();$('chatForm').requestSubmit()}});$('chatSearch').addEventListener('input',searchChats);function resizeComposer(){const area=$('prompt');area.style.height='auto';area.style.height=Math.min(area.scrollHeight,180)+'px'}
$('prompt').addEventListener('input',resizeComposer);$('prompt').addEventListener('focus',()=>{if(window.matchMedia('(max-width:760px)').matches)$('app').classList.add('keyboard-open');document.body.classList.add('keyboard-open')});$('prompt').addEventListener('blur',()=>{$('app').classList.remove('keyboard-open');document.body.classList.remove('keyboard-open')});$('voiceBtn').innerHTML=iconSvg('mic');$('sendBtn').innerHTML=iconSvg('send');
document.addEventListener('keydown',e=>{if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();if(window.matchMedia('(max-width:760px)').matches)toggleHistory(true);else toggleSidebarCollapsed(false);$('chatSearch').focus();$('chatSearch').select()}});

// moAI AI chat engine.
window.moAIMessenger={
 async open(agent,chatId=null){
  if(!['anna','mark'].includes(agent))throw Error('Неизвестный собеседник.');
  if((userSettings.agent||'anna')!==agent){
   const result=await api('/api/settings',{method:'PATCH',body:JSON.stringify({agent})});
   userSettings={...userSettings,...(result.settings||{}),agent};
  }else userSettings.agent=agent;
  $('settingAgent').value=agent;applyAgentUI();
  if(chatId!==null&&chatId!==undefined)await openChat(chatId,{refreshList:false});
  else newChat(true);
  return true;
 },
 async refresh(){await loadChats();return baseChats}
};

tabs();
window.addEventListener('offline',()=>notify('Нет подключения к интернету. Черновик сообщения останется в поле ввода.'));
window.addEventListener('online',()=>notify('Соединение восстановлено. Можно продолжать работу.'));
if(!navigator.onLine)notify('Сейчас нет подключения к интернету.');
if('serviceWorker' in navigator&&location.protocol==='https:')window.addEventListener('load',()=>navigator.serviceWorker.register('/static/sw.js').catch(error=>console.warn('PWA worker unavailable',error)));
start();
