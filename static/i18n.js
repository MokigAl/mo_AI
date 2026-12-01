(function(){
 const languages=[
  ['auto','🌐 Automatic','Автоматически'],['ru','Русский','Русский'],['en','English','English'],['zh-CN','简体中文','简体中文'],['be','Беларуская','Беларуская'],
  ['es','Español','Español'],['fr','Français','Français'],['de','Deutsch','Deutsch'],['pt','Português','Português'],['ja','日本語','日本語'],['ko','한국어','한국어'],['ar','العربية','العربية'],['hi','हिन्दी','हिन्दी'],['tr','Türkçe','Türkçe'],['it','Italiano','Italiano'],['pl','Polski','Polski'],['uk','Українська','Українська'],['kk','Қазақша','Қазақша'],['uz','Oʻzbekcha','Oʻzbekcha'],['az','Azərbaycanca','Azərbaycanca'],['nl','Nederlands','Nederlands'],['sv','Svenska','Svenska'],['da','Dansk','Dansk'],['fi','Suomi','Suomi'],['no','Norsk','Norsk'],['cs','Čeština','Čeština'],['ro','Română','Română'],['el','Ελληνικά','Ελληνικά'],['he','עברית','עברית'],['id','Bahasa Indonesia','Bahasa Indonesia'],['th','ไทย','ไทย'],['vi','Tiếng Việt','Tiếng Việt']
 ];
 const dictionaries={
  ru:{login:'Войти',register:'Создать аккаунт',username:'Логин',password:'Пароль',authDescription:'Твоя AI-платформа с Анной и Марком',usernamePlaceholder:'Твой логин',passwordPlaceholder:'Твой пароль',newPasswordPlaceholder:'Не менее 12 символов',language:'Язык приложения',automatic:'Автоматически',newChat:'Новый чат',documents:'Библиотека документов',emergency:'Оповещения и ЧС',settings:'Настройки',send:'Отправить сообщение',messagePlaceholder:'Напиши сообщение...',languageSettings:'Язык интерфейса',responseLanguage:'Язык ответов ИИ',save:'Сохранить',cancel:'Отмена',refresh:'Обновить',subscribe:'Включить push-уведомления',officialSources:'Официальные источники',map:'Карта угроз',events:'Сообщения и предупреждения',region:'Регион',noEvents:'Нет подтверждённых публикаций за последние 48 часов.',mapDisclaimer:'На карте показываются только координаты, опубликованные официальным источником. Зоны без подтверждённой геометрии не рисуются.'},
  en:{login:'Sign in',register:'Create account',username:'Username',password:'Password',authDescription:'Your AI platform with Anna and Mark',usernamePlaceholder:'Your username',passwordPlaceholder:'Your password',newPasswordPlaceholder:'At least 12 characters',language:'App language',automatic:'Automatic',newChat:'New chat',documents:'Document library',emergency:'Alerts & emergencies',settings:'Settings',send:'Send message',messagePlaceholder:'Write a message...',languageSettings:'Interface language',responseLanguage:'AI response language',save:'Save',cancel:'Cancel',refresh:'Refresh',subscribe:'Enable push notifications',officialSources:'Official sources',map:'Threat map',events:'Bulletins and warnings',region:'Region',noEvents:'No verified publications in the last 48 hours.',mapDisclaimer:'The map shows only coordinates published by official sources. Zones without verified geometry are not drawn.'},
  'zh-CN':{login:'登录',register:'创建账户',username:'用户名',password:'密码',authDescription:'你的 AI 平台，拥有 Anna 和 Mark',usernamePlaceholder:'用户名',passwordPlaceholder:'密码',newPasswordPlaceholder:'至少 12 个字符',language:'应用语言',automatic:'自动',newChat:'新建聊天',documents:'文档库',emergency:'预警与突发事件',settings:'设置',send:'发送消息',messagePlaceholder:'输入消息…',languageSettings:'界面语言',responseLanguage:'AI 回复语言',save:'保存',cancel:'取消',refresh:'刷新',subscribe:'启用推送通知',officialSources:'官方来源',map:'风险地图',events:'公告与预警',region:'地区',noEvents:'过去 48 小时内没有已核实的官方公告。',mapDisclaimer:'地图仅显示官方来源明确发布的坐标；没有经过核实的区域边界不会绘制。'},
  be:{login:'Увайсці',register:'Стварыць акаўнт',username:'Лагін',password:'Пароль',authDescription:'Твая AI-платформа з Ганнай і Маркам',usernamePlaceholder:'Твой лагін',passwordPlaceholder:'Твой пароль',newPasswordPlaceholder:'Не менш за 12 сімвалаў',language:'Мова праграмы',automatic:'Аўтаматычна',newChat:'Новы чат',documents:'Бібліятэка дакументаў',emergency:'Абвесткі і надзвычайныя сітуацыі',settings:'Налады',send:'Адправіць паведамленне',messagePlaceholder:'Напішы паведамленне…',languageSettings:'Мова інтэрфейсу',responseLanguage:'Мова адказаў ІІ',save:'Захаваць',cancel:'Скасаваць',refresh:'Абнавіць',subscribe:'Уключыць push-апавяшчэнні',officialSources:'Афіцыйныя крыніцы',map:'Карта пагроз',events:'Паведамленні і папярэджанні',region:'Рэгіён',noEvents:'Няма пацверджаных публікацый за апошнія 48 гадзін.',mapDisclaimer:'На карце паказваюцца толькі каардынаты, апублікаваныя афіцыйнай крыніцай. Зоны без пацверджанай геаметрыі не малююцца.'}
 };
 let current='ru';
 function detect(){
  const raw=(navigator.language||'ru').toLowerCase();
  if(raw.startsWith('zh'))return 'zh-CN';
  const base=raw.split('-')[0];
  return languages.some(x=>x[0]===base)?base:'en';
 }
 function resolve(value){return !value||value==='auto'?detect():value}
 function translate(key,fallback){return (dictionaries[current]&&dictionaries[current][key])||(dictionaries.en[key])||fallback||key}
 function apply(value){
  current=resolve(value);
  document.documentElement.lang=current==='zh-CN'?'zh-CN':current;
  document.querySelectorAll('[data-i18n]').forEach(node=>{node.textContent=translate(node.dataset.i18n,node.textContent)});
  document.querySelectorAll('[data-i18n-placeholder]').forEach(node=>{node.placeholder=translate(node.dataset.i18nPlaceholder,node.placeholder)});
  document.dispatchEvent(new CustomEvent('moai:locale-changed',{detail:{locale:current}}));
  return current;
 }
 function fill(select,includeAuto=true){
  if(!select)return;
  select.replaceChildren();
  languages.filter(item=>includeAuto||item[0]!=='auto').forEach(([code,label])=>select.add(new Option(code==='auto'?(dictionaries[current]?.automatic||'Automatic'):label,code)));
 }

 const errorCatalog={
  'Сервер слишком долго не отвечает. Попробуй ещё раз.':{en:'The server is taking too long to respond. Please try again.', 'zh-CN':'服务器响应超时，请重试。',be:'Сервер занадта доўга не адказвае. Паспрабуй яшчэ раз.'},
  'Не удалось связаться с сервером. Проверь интернет и доступность moAI.':{en:'Could not reach the server. Check your internet connection and moAI availability.', 'zh-CN':'无法连接服务器。请检查网络和 moAI 服务状态。',be:'Не ўдалося звязацца з серверам. Правер інтэрнэт і даступнасць moAI.'},
  'Сервис moAI временно недоступен (503). Попробуй ещё раз чуть позже.':{en:'moAI is temporarily unavailable (503). Please try again later.', 'zh-CN':'moAI 服务暂时不可用（503），请稍后重试。',be:'Сэрвіс moAI часова недаступны (503). Паспрабуй пазней.'},
  'Сервер moAI временно недоступен (502). Подожди немного и попробуй снова.':{en:'moAI server is temporarily unavailable (502). Please wait and try again.', 'zh-CN':'moAI 服务器暂时不可用（502），请稍后重试。',be:'Сервер moAI часова недаступны (502). Пачакай і паспрабуй зноў.'},
  'Сообщение не может быть пустым.':{en:'Message cannot be empty.', 'zh-CN':'消息不能为空。',be:'Паведамленне не можа быць пустым.'},
  'Добавь текст, изображение, аудио или документ.':{en:'Add text, an image, audio, or a document.', 'zh-CN':'请添加文本、图片、音频或文档。',be:'Дадай тэкст, выяву, аўдыя або дакумент.'},
  'Распознавание аудио пока не настроено. Администратору нужно подключить TRANSCRIPTION_BASE_URL и TRANSCRIPTION_MODEL.':{en:'Audio transcription is not configured yet. The administrator must set TRANSCRIPTION_BASE_URL and TRANSCRIPTION_MODEL.', 'zh-CN':'尚未配置音频转写。管理员需要设置 TRANSCRIPTION_BASE_URL 和 TRANSCRIPTION_MODEL。',be:'Распазнаванне аўдыя яшчэ не наладжана. Адміністратар павінен задаць TRANSCRIPTION_BASE_URL і TRANSCRIPTION_MODEL.'}
 };
 function translateError(message){const entry=errorCatalog[String(message||'')];if(!entry)return message;if(current==='ru')return message;return entry[current]||entry.en||message}
 function formatDate(value,options){
  const locale=current==='zh-CN'?'zh-CN':current;
  return new Intl.DateTimeFormat(locale,{dateStyle:'medium',timeStyle:'short',...options}).format(new Date(value));
 }
 window.moAIi18n={languages,apply,fill,translate,translateError,formatDate,get locale(){return current},detect,resolve};
})();