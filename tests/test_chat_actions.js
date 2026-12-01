const assert = require('node:assert/strict');
const fs = require('node:fs');
const app = fs.readFileSync('static/app.js', 'utf8');
const html = fs.readFileSync('static/index.html', 'utf8');
const css = fs.readFileSync('static/moai-premium.css', 'utf8');
for (const token of [
  'function setMessageEdit(id,content)','function cancelMessageEdit()','function sendChatSuggestion(text,answerContent)',
  'function syncResponseModeButtons()','async function saveMessageToMemory(content,button)',
  'async function copyMessage(content,button)',
  "['Подробнее','Раскрой предыдущий ответ подробнее, добавь важные нюансы.']",
  "['Пример','Приведи понятный пример к предыдущему ответу.']",
  "['По шагам','Разбей предыдущий ответ на последовательные шаги.']",
  "['Проще','Объясни предыдущий ответ проще, без сложных терминов.']",
  'rememberUser.onclick=()=>saveMessageToMemory(content,rememberUser)',
  'remember.onclick=()=>saveMessageToMemory(content,remember)'
]) assert.ok(app.includes(token), 'Missing chat action: ' + token);
assert.ok(app.includes('navigator.clipboard?.writeText'), 'Clipboard API path is missing');
assert.ok(app.includes("document.execCommand('copy')"), 'Clipboard fallback is missing');
assert.ok(html.includes('id="editNotice"'), 'Edit notice is missing');
assert.ok(html.includes('onclick="cancelMessageEdit()"'), 'Edit cancel action is not wired');
assert.ok(css.includes('.quick-suggestions'), 'Suggestion styling is missing');
assert.ok(css.includes('.edit-notice'), 'Edit notice styling is missing');
assert.ok(app.includes('modeButton.dataset.responseLength=value'), 'Response mode state is not bound');
console.log('Chat productivity actions regression tests passed');
