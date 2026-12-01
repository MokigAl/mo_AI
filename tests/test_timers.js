const assert = require('node:assert/strict');
const fs = require('node:fs');

const source = fs.readFileSync('static/app.js', 'utf8');
const start = source.indexOf('function parseTimerCommand(text){');
const end = source.indexOf('\nasync function handleTimerCommand(text){', start);
assert(start >= 0 && end > start, 'timer parser must exist');
const parseTimerCommand = new Function(source.slice(start, end) + '\nreturn parseTimerCommand;')();

assert.deepEqual(parseTimerCommand('Поставь таймер на 10 минут'), {
  duration: 10 * 60 * 1000, label: 'Таймер'
});
assert.deepEqual(parseTimerCommand('Напомни через 2 часа проверить духовку'), {
  duration: 2 * 60 * 60 * 1000, label: 'проверить духовку'
});
assert.deepEqual(parseTimerCommand('Таймер 25 минут — помодоро'), {
  duration: 25 * 60 * 1000, label: 'помодоро'
});
assert.deepEqual(parseTimerCommand('Покажи список активных таймеров'), { list: true });
assert.deepEqual(parseTimerCommand('Отмени все таймеры'), { cancelAll: true });
assert.deepEqual(parseTimerCommand('Отмени таймер духовка'), { cancelLabel: 'духовка' });
assert.equal(parseTimerCommand('Таймер 9000 часов').duration, 7 * 24 * 60 * 60 * 1000);
assert.equal(parseTimerCommand('привет'), null);
console.log('Timer command regression tests passed');
