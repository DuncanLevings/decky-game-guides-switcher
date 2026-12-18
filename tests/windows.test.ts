import { test } from 'node:test';
import assert from 'node:assert/strict';
import { nextTarget, switchTargets } from '../src/windows.ts';

const app = (appid: number, display_name: string) => ({ appid, display_name });

test('filters unknown IDs, deduplicates windows and detects duplicate guides', () => {
  const lookup = (id: number) => id === 3 ? null : app(id, id === 1 ? 'Game' : 'Game Guides');
  const targets = switchTargets([0, 1, 2, 2, 3], lookup);
  assert.deepEqual(targets.games.map(a => a.appid), [1]);
  assert.deepEqual(targets.guides.map(a => a.appid), [2]);
  assert.equal(switchTargets([2, 4], lookup).guides.length, 2);
  assert.equal(switchTargets([], lookup).guides.length, 0);
});

test('R4 shows the guide from a game and returns to that game', () => {
  const targets = { guides: [app(9, 'Game Guides')], games: [app(1, 'One'), app(2, 'Two')] };
  assert.deepEqual(nextTarget(targets, 2, 0), { target: 9, remember: true });
  assert.deepEqual(nextTarget(targets, 9, 2), { target: 2, remember: false });
  assert.equal(typeof nextTarget(targets, 9, 0), 'string');
  assert.deepEqual(nextTarget({ ...targets, games: [app(1, 'One')] }, 9, 0), { target: 1, remember: false });
  assert.equal(typeof nextTarget({ guides: [], games: targets.games }, 1, 0), 'string');
  assert.equal(typeof nextTarget({ guides: [app(9, 'Game Guides'), app(8, 'Game Guides')], games: [] }, 1, 0), 'string');
});
