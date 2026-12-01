/* moAI Markdown renderer and formatted-response presentation. */
(()=>{
 'use strict';
 const $=id=>document.getElementById(id);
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
 window.moAIMarkdown={renderMarkdown,enhanceCodeBlocks,streamAssistantMessage};
})();
