const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('static/core/markdown.js', 'utf8');
const sandbox = { window: {}, document: { getElementById: () => ({}) }, URL, console };
vm.runInNewContext(source, sandbox);
const render = sandbox.window.moAIMarkdown.renderMarkdown;

const result = render('# Заголовок\n\nТекст **важно** и `inline`.\n\n## Список\n1. Первый\n2. Второй\n\n- пункт A\n- пункт B\n\n| Имя | Значение |\n|:---|---:|\n| Анна | 10 |\n| Марк | 5 |\n\n```python\nprint("<script>")\n```\n\n<script>alert(1)</script>\n\n[опасная](javascript:alert(1))');
assert.match(result, /<h1>Заголовок<\/h1>/);
assert.match(result, /<h2>Список<\/h2>/);
assert.match(result, /<ol><li>Первый<\/li><li>Второй<\/li><\/ol>/);
assert.match(result, /<ul><li>пункт A<\/li><li>пункт B<\/li><\/ul>/);
assert.match(result, /class="md-table-wrap"/);
assert.match(result, /<th style="text-align:left">Имя<\/th>/);
assert.match(result, /language-python/);
assert.match(result, /&lt;script&gt;/);
assert.doesNotMatch(result, /<script>/);
assert.doesNotMatch(result, /href="javascript:/);
assert.match(render('![фото](https://example.com/a.jpg)'), /<img src="https:\/\/example.com\/a.jpg"/);
assert.doesNotMatch(render('[видео](javascript:alert(1))'), /<video/);
console.log('Markdown renderer regression tests passed');
