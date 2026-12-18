// Make portable, source-free Decky and KWin packages, independent of the Pages build.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { zipSync } from 'fflate';

const root = fileURLToPath(new URL('../', import.meta.url));
const read = name => readFileSync(root + name);
const kwin = zipSync({
  'metadata.json': read('kwin/metadata.json'),
  'contents/code/main.js': read('kwin/contents/code/main.js'),
});
const decky = zipSync({
  'Game Guides Switcher/plugin.json': read('decky/plugin.json'),
  'Game Guides Switcher/package.json': read('decky/package.json'),
  'Game Guides Switcher/main.py': read('decky/main.py'),
  'Game Guides Switcher/dist/index.js': read('decky/dist/index.js'),
});
const packages = { 'GameGuides.kwinscript': kwin, 'GameGuidesSwitcher.zip': decky };
mkdirSync(root + 'dist', { recursive: true });
for (const [name, bytes] of Object.entries(packages)) writeFileSync(root + 'dist/' + name, bytes);
writeFileSync(root + 'dist/GameGuides-Deck.zip', zipSync({
  ...packages,
  'game-guides.sh': [read('game-guides.sh'), { os: 3, attrs: 0o100755 << 16 }],
  'README.md': read('README.md'),
}));
