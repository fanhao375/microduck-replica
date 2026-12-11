// Development only. The board/browser has no npm or build dependency.
import { parse } from 'acorn';
import { fullAncestor } from 'acorn-walk';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import ru from '../web/i18n/ru.js';
const root = fileURLToPath(new URL('../web/', import.meta.url));
const missing = [], keys = new Set();
function check(source, file) {
  source = source.trim();
  if (!/[\u3400-\u9fff]/u.test(source)) return;
  keys.add(source);
  if (!Object.hasOwn(ru, source)) missing.push({ file, source });
}
let files = 0;
for (const file of fs.readdirSync(root, {recursive:true}).filter(file => file.endsWith('.js') && !file.startsWith('vendor/') && !file.startsWith('i18n/') && file !== 'tts-voices.js')) {
  const tree = parse(fs.readFileSync(path.join(root, file), 'utf8'), {ecmaVersion:'latest', sourceType:'module'});
  files++;
  fullAncestor(tree, node => {
    if (node.type === 'CallExpression' && node.callee.name === 'tr' && typeof node.arguments[0]?.value === 'string') check(node.arguments[0].value, file);
    if (node.type !== 'TaggedTemplateExpression') return;
    if (node.tag.name === 'tr') check(node.quasi.quasis.map((q, i) => q.value.cooked + (i < node.quasi.expressions.length ? `{${i}}` : '')).join(''), file);
    if (node.tag.name === 'html') for (const q of node.quasi.quasis) {
      for (const match of q.value.cooked.matchAll(/[^<>"'=]*[\u3400-\u9fff][^<>"'=]*/gu)) check(match[0], file);
    }
  });
}
const catalogTree = parse(fs.readFileSync(path.join(root, 'i18n/ru.js'), 'utf8'), {ecmaVersion:'latest', sourceType:'module'});
const properties = catalogTree.body[0].declaration.properties;
if (new Set(properties.map(p => p.key.value)).size !== properties.length) throw Error('Duplicate catalog keys');
if (missing.length) { console.error(JSON.stringify(missing, null, 2)); process.exitCode = 1; }
else console.log(`${files} modules parsed; ${keys.size} UI messages covered; ${Object.keys(ru).length} Russian entries.`);
