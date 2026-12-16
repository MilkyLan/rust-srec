import { readFileSync, writeFileSync } from 'node:fs';
import { formatter } from '@lingui/format-po';

// Use Lingui IDs so identical English messages in different contexts stay distinct.
const po = formatter();
const file = 'src/locales/zh-CN/messages.po';
const existing = readFileSync(file, 'utf8');
const catalog = po.parse(existing);
const overrides = po.parse(readFileSync(new URL('zh-CN.po', import.meta.url), 'utf8'));
for (const [id, entry] of Object.entries(overrides)) {
  const target = catalog[id];
  if (!target || target.message !== entry.message || !entry.translation) {
    throw new Error(`Check maintained translation for ${id} (${entry.message})`);
  }
  target.translation = entry.translation;
}
writeFileSync(file, po.serialize(catalog, { existing, locale: 'zh-CN', sourceLocale: 'en' }));
console.log(`Merged ${Object.keys(overrides).length} Chinese translations`);
