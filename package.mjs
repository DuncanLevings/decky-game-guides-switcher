// Packs the plugin as Decky expects: one folder holding plugin.json, package.json, main.py and dist/.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { zipSync } from 'fflate';

const folder = 'Game Guides Switcher/';
const files = ['plugin.json', 'package.json', 'main.py', 'dist/index.js', 'README.md', 'LICENSE'];
mkdirSync('out', { recursive: true });
writeFileSync('out/game-guides-switcher.zip', zipSync(Object.fromEntries(files.map(name => [folder + name, readFileSync(name)]))));
console.log('out/game-guides-switcher.zip');
