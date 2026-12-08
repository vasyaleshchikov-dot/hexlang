/* Проверка синтаксиса вебвью: вытаскиваем <script> из собранного
 * hexViewer.js и прогоняем через new Function, чтобы поймать опечатки
 * без запуска VS Code. */
const fs = require('fs');
const path = require('path');

const compiled = fs.readFileSync('out/hexViewer.js', 'utf8');

// В собранном файле HTML лежит в обратных кавычках шаблона. Достаём
// содержимое <script nonce=...> ... </script>.
const start = compiled.indexOf('<script nonce=');
const end = compiled.indexOf('</script>', start);
if (start < 0 || end < 0) {
  console.error('не найден тег script');
  process.exit(1);
}
let js = compiled.slice(start, end);
js = js.slice(js.indexOf('>') + 1);

// Раскрываем шаблонные подстановки, которые TS вставил бы в рантайме.
js = js.replace(/\$\{patternsJson\}/g, '[]');
js = js.replace(/\$\{nonce\}/g, 'nonce');

// В собранном виде обратные кавычки и ${} экранированы для внешнего
// шаблона — снимаем экранирование.
js = js.split('\\`').join('`');
js = js.split('\\${').join('${');

fs.mkdirSync('tmp', { recursive: true });
fs.writeFileSync(path.join('tmp', 'webview.js'), js, 'utf8');

try {
  // Проверяем только синтаксис, без выполнения.
  new Function(js);
  console.log('OK: синтаксис вебвью корректен,', js.length, 'символов');
} catch (error) {
  console.error('СИНТАКСИЧЕСКАЯ ОШИБКА:', error.message);
  process.exit(1);
}
