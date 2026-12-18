import { test } from 'node:test';
import assert from 'node:assert/strict';
import { isGuide, switchTargets } from '../src/windows.ts';

const app = (appid: number, display_name: string) => ({ appid, display_name });

test('finds the guide by name and keeps one entry per app', () => {
  for (const name of ['Game Guides', 'game guides', ' Game-Guides ', 'game-guides.sh']) assert.ok(isGuide(name), name);
  for (const name of ['Game Guides 2', 'Guides', 'Disgaea 5 Complete']) assert.ok(!isGuide(name), name);
  const targets = switchTargets([app(0, 'Steam'), app(1, 'Game'), app(2, 'Game Guides'), app(2, 'Game Guides'), app(3, '')]);
  assert.deepEqual(targets.games.map(a => a.appid), [1]);
  assert.deepEqual(targets.guides.map(a => a.appid), [2]);
  assert.equal(switchTargets([app(2, 'Game Guides'), app(4, 'game-guides.sh')]).guides.length, 2);
});

