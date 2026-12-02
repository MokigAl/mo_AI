/* moAI Markdown renderer: safe block parsing shared by Anna and Mark. */
(()=>{
 'use strict';
 const escapeHtml=value=>String(value??'').replace(/[&<>"']/g,char=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
 const safeUrl=value=>{try{const url=new URL(value);return /^https?:$/.test(url.protocol)?url.href:null}catch{return null}};
 function inlineMarkdown(value){
  const mathTokens=[];
  let protectedSource=String(value??'').replace(/\\\\\\(([\\s\\S]+?)\\\\\\)|\\$([^$\\n]+)\\$/g,(match,latexParen,latexDollar)=>{const latex=latexParen??latexDollar;const token='MOAIMATHINLINE'+mathTokens.length+'TOKEN';mathTokens.push('<span class="math-inline">\\\\('+escapeHtml(latex.trim())+'\\\\)</span>');return token});
  let text=escapeHtml(protectedSource);
  text=text.replace(/!\[([^\]]*)\]\((https?:\/\/[^)\s]+)\)/g,(match,alt,url)=>{const safe=safeUrl(url);return safe?'<img src="'+escapeHtml(safe)+'" alt="'+alt+'" loading="lazy">':alt});
  text=text.replace(/\[(?:video|видео)\]\((https?:\/\/[^)\s]+)\)/gi,(match,url)=>{const safe=safeUrl(url);if(!safe)return match;return /\.(mp4|webm|mov|m4v|ogv)(?:$|[?#])/i.test(safe)?'<video class="shared-video" controls playsinline preload="metadata"><source src="'+escapeHtml(safe)+'"></video>':'<a href="'+escapeHtml(safe)+'" target="_blank" rel="noopener noreferrer">Открыть видео</a>'});
  text=text.replace(/\[(?:audio|music|музыка|аудио)\]\((https?:\/\/[^)\s]+)\)/gi,(match,url)=>{const safe=safeUrl(url);if(!safe)return match;return /\.(mp3|m4a|aac|wav|ogg|flac)(?:$|[?#])/i.test(safe)?'<audio class="shared-audio" controls preload="metadata"><source src="'+escapeHtml(safe)+'"></audio>':'<a href="'+escapeHtml(safe)+'" target="_blank" rel="noopener noreferrer">Открыть аудио</a>'});
  text=text.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g,(match,label,url)=>{const safe=safeUrl(url);return safe?'<a href="'+escapeHtml(safe)+'" target="_blank" rel="noopener noreferrer">'+label+'</a>':label});
  text=text.replace(/`([^`\n]+)`/g,'<code>$1</code>');
  text=text.replace(/\*\*(.+?)\*\*/g,'<strong>$1</strong>').replace(/(^|[^*])\*([^*\n]+)\*/g,'$1<em>$2</em>').replace(/~~(.+?)~~/g,'<del>$1</del>');
  mathTokens.forEach((html,index)=>{text=text.replace('MOAIMATHINLINE'+index+'TOKEN',html)});
  return text;
 }
 function parseTable(lines,start){
  const rows=[];let index=start;
  while(index<lines.length&&/^\s*\|.*\|\s*$/.test(lines[index])){rows.push(lines[index].trim().replace(/^\||\|$/g,'').split('|').map(cell=>cell.trim()));index++}
  if(rows.length<2||!rows[1].every(cell=>/^:?-{3,}:?$/.test(cell)))return null;
  const align=rows[1].map(cell=>cell.startsWith(':')&&cell.endsWith(':')?'center':cell.endsWith(':')?'right':cell.startsWith(':')?'left':'');
  const head=rows[0].map((cell,i)=>'<th'+(align[i]?' style="text-align:'+align[i]+'"':'')+'>'+inlineMarkdown(cell)+'</th>').join('');
  const body=rows.slice(2).map(row=>'<tr>'+rows[0].map((_,i)=>'<td'+(align[i]?' style="text-align:'+align[i]+'"':'')+'>'+inlineMarkdown(row[i]||'')+'</td>').join('')+'</tr>').join('');
  return {html:'<div class="md-table-wrap"><table><thead><tr>'+head+'</tr></thead><tbody>'+body+'</tbody></table></div>',next:index};
 }
 function renderMarkdown(source){
  const lines=String(source??'').replace(/\r\n?/g,'\n').split('\n'),out=[];let i=0;
  while(i<lines.length){
   const line=lines[i];
   const displayStart=line.trim()==='\\\\['||line.trim()==='$';
   if(displayStart){const closing=line.trim()==='\\\\['?'\\\\]':'$',formula=[];i++;while(i<lines.length&&lines[i].trim()!==closing)formula.push(lines[i++]);if(i<lines.length)i++;out.push('<div class="math-display"><span>\\\\['+escapeHtml(formula.join('\\n'))+'\\\\]</span></div>');continue}
   if(!line.trim()){i++;continue}
   const fence=line.match(/^\s*```\s*([\w.+-]*)\s*$/);
   if(fence){const lang=fence[1],code=[];i++;while(i<lines.length&&!/^\s*```\s*$/.test(lines[i]))code.push(lines[i++]);if(i<lines.length)i++;out.push('<pre><code'+(lang?' class="language-'+escapeHtml(lang)+'"':'')+'>'+escapeHtml(code.join('\n'))+'</code></pre>');continue}
   const table=parseTable(lines,i);if(table){out.push(table.html);i=table.next;continue}
   const heading=line.match(/^\s*(#{1,4})\s+(.+?)\s*#*\s*$/);if(heading){const level=heading[1].length;out.push('<h'+level+'>'+inlineMarkdown(heading[2])+'</h'+level+'>');i++;continue}
   if(/^\s*(---+|___+|\*\*\*+)\s*$/.test(line)){out.push('<hr>');i++;continue}
   if(/^\s*>/.test(line)){const quote=[];while(i<lines.length&&/^\s*>/.test(lines[i]))quote.push(inlineMarkdown(lines[i++].replace(/^\s*>\s?/,'')));out.push('<blockquote>'+quote.join('<br>')+'</blockquote>');continue}
   const listMatch=line.match(/^\s{0,3}([-+*]|\d+[.)])\s+(.+)$/);
   if(listMatch){
    const ordered=/^\d/.test(listMatch[1]),tag=ordered?'ol':'ul',items=[];
    while(i<lines.length){const match=lines[i].match(/^\s{0,3}([-+*]|\d+[.)])\s+(.+)$/);if(!match||/^\d/.test(match[1])!==ordered)break;items.push('<li>'+inlineMarkdown(match[2])+'</li>');i++}
    out.push('<'+tag+'>'+items.join('')+'</'+tag+'>');continue
   }
   const paragraph=[];while(i<lines.length&&lines[i].trim()&&!/^\s*(#{1,4}\s|>|\`\`\`|---+$|___+$|\*\*\*+$)/.test(lines[i])&&!/^\s{0,3}([-+*]|\d+[.)])\s+/.test(lines[i])&&!/^\s*\|.*\|\s*$/.test(lines[i]))paragraph.push(lines[i++]);
   if(!paragraph.length){out.push('<p>'+inlineMarkdown(lines[i++])+'</p>');continue}
   out.push('<p>'+paragraph.map(inlineMarkdown).join('<br>')+'</p>');
  }
  return out.join('');
 }
 function escapeCodeHtml(value){return escapeHtml(value)}
 function highlightCode(source,language){
  const lang=(language||'').toLowerCase();
  const keywords=lang==='python'?'and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield True False None':'const let var function return if else for while do class extends new this async await try catch finally throw import from export default switch case break null undefined true false';
  const pattern=/(\/\/[^\n]*|#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`|<\/?[A-Za-z][^>]*>|\b\d+(?:\.\d+)?\b|\b[A-Za-z_$][\w$]*\b)/g;
  return String(source).split(pattern).map(part=>{if(!part)return '';let kind='';if(part.startsWith('//')||(lang==='python'&&part.startsWith('#')))kind='comment';else if(part[0]==='"'||part[0]==="'"||part[0]==='`')kind='string';else if(part.startsWith('<')&&part.endsWith('>'))kind='tag';else if(/^\d/.test(part))kind='number';else if((' '+keywords+' ').includes(' '+part+' '))kind='keyword';const safe=escapeCodeHtml(part);return kind?'<span class="code-token-'+kind+'">'+safe+'</span>':safe}).join('');
 }
 function enhanceCodeBlocks(root){
  if(!root?.querySelectorAll)return;
  if(window.MathJax?.typesetPromise){try{window.MathJax.typesetClear?.([root]);window.MathJax.typesetPromise([root]).catch(error=>console.warn('Math rendering unavailable',error))}catch(error){console.warn('Math rendering unavailable',error)}}
  root.querySelectorAll('pre').forEach(pre=>{if(pre.dataset.enhanced==='1')return;const code=pre.querySelector('code');if(!code)return;pre.dataset.enhanced='1';const match=(code.className||'').match(/language-([\w.+-]+)/),language=match?match[1]:'';const raw=code.textContent||'';if(language)code.innerHTML=highlightCode(raw,language);const copy=document.createElement('button');copy.type='button';copy.className='code-copy';copy.textContent='Копировать';copy.addEventListener('click',async()=>{try{await navigator.clipboard.writeText(raw);copy.textContent='Скопировано'}catch{copy.textContent='Не удалось скопировать'}setTimeout(()=>{copy.textContent='Копировать'},1500)});pre.append(copy)});
 }
 function streamAssistantMessage(wrap,content){
  const node=wrap&&wrap.querySelector('.msg.assistant');if(!node)return Promise.resolve();const full=String(content||'');
  if(window.matchMedia('(prefers-reduced-motion: reduce)').matches){node.innerHTML=renderMarkdown(full);enhanceCodeBlocks(node);return Promise.resolve()}
  node.textContent='';node.classList.add('stream-cursor');let index=0,last=performance.now();
  return new Promise(resolve=>{const tick=now=>{if(!node.isConnected){resolve();return}const elapsed=Math.max(0,now-last);last=now;index=Math.min(full.length,index+Math.max(1,Math.floor(elapsed*.075)));node.textContent=full.slice(0,index);if(index<full.length){requestAnimationFrame(tick);return}node.classList.remove('stream-cursor');node.innerHTML=renderMarkdown(full);enhanceCodeBlocks(node);const messages=$('messages');messages.scrollTop=messages.scrollHeight;resolve()};requestAnimationFrame(tick)});
 }
 window.moAIMarkdown={renderMarkdown,enhanceCodeBlocks,streamAssistantMessage};
})();
