/* Извлекаем скрипт из настоящего HTML правильно: берём последний
 * </script>, чтобы не обрезать строку внутри кода. */
const fs = require('fs');
const vm = require('vm');

const html = fs.readFileSync('tmp/real.html', 'utf8');
const start = html.indexOf('<script nonce=');
const end = html.lastIndexOf('</script>');
const body = html.slice(html.indexOf('>', start) + 1, end);
fs.writeFileSync('tmp/script-only.js', body, 'utf8');

try {
  new vm.Script(body, { filename: 'webview.js' });
  console.log('OK: скрипт компилируется');
} catch (error) {
  const m = /webview\.js:(\d+)/.exec(error.stack || '');
  const lineNo = m ? Number(m[1]) : 0;
  const lines = body.split('\n');
  console.log('ОШИБКА:', error.message, '| строка', lineNo);
  for (let i = Math.max(0, lineNo - 12); i < Math.min(lines.length, lineNo + 3); i++) {
    console.log((i + 1) + ': ' + lines[i]);
  }
}
