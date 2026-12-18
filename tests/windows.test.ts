import { test } from 'node:test';
import assert from 'node:assert/strict';
import { isGuide, nextTarget, switchTargets } from '../src/windows.ts';

const app = (appid: number, display_name: string) => ({ appid, display_name });

test('finds the guide by name and keeps one entry per app', () => {
  for (const name of ['Game Guides', 'game guides', ' Game-Guides ', 'game-guides.sh']) assert.ok(isGuide(name), name);
  for (const name of ['Game Guides 2', 'Guides', 'Disgaea 5 Complete']) assert.ok(!isGuide(name), name);
  const targets = switchTargets([app(0, 'Steam'), app(1, 'Game'), app(2, 'Game Guides'), app(2, 'Game Guides'), app(3, '')]);
  assert.deepEqual(targets.games.map(a => a.appid), [1]);
  assert.deepEqual(targets.guides.map(a => a.appid), [2]);
  assert.equal(switchTargets([app(2, 'Game Guides'), app(4, 'game-guides.sh')]).guides.length, 2);
});

test('R4 shows the guide from a game and returns to that game', () => {
  const targets = { guides: [app(9, 'Game Guides')], games: [app(1, 'One'), app(2, 'Two')] };
  assert.deepEqual(nextTarget(targets, 2, 0), { target: 9, remember: true });
  assert.deepEqual(nextTarget(targets, 0, 0), { target: 9, remember: true });
  assert.deepEqual(nextTarget(targets, 9, 2), { target: 2, remember: false });
  assert.equal(typeof nextTarget(targets, 9, 0), 'string');
  assert.deepEqual(nextTarget({ ...targets, games: [app(1, 'One')] }, 9, 0), { target: 1, remember: false });
  assert.equal(typeof nextTarget({ guides: [], games: targets.games }, 1, 0), 'string');
  assert.equal(typeof nextTarget({ guides: [app(9, 'Game Guides'), app(8, 'Game Guides')], games: [] }, 1, 0), 'string');
});
