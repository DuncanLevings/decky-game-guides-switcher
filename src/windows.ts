// Which running apps are the guide and which are games, and what R4 should do next.
export interface RunningApp { appid: number; display_name: string }
export const guideName = 'Game Guides';

/** The shortcut should be named "Game Guides"; tolerate case, spacing and the script's file name. */
export function isGuide(name: string) {
  return /^game[\s_-]*guides(\.sh)?$/i.test(name.trim());
}

export function switchTargets(apps: RunningApp[]) {
  const seen = new Set<number>();
  const unique = apps.filter(app => app.appid > 0 && app.display_name && !seen.has(app.appid) && seen.add(app.appid));
  const guides = unique.filter(app => isGuide(app.display_name));
  const games = unique.filter(app => !isGuide(app.display_name));
  return { guides, games };
}

/**
 * What R4 does: from anywhere but the guide show the guide (remembering the game), from the
 * guide return to the remembered game, or the only other running one. A string explains why not.
 */
export function nextTarget(
  { guides, games }: ReturnType<typeof switchTargets>, focused: number, returnTo: number,
): { target: number; remember: boolean } | string {
  if (guides.length > 1) return 'Multiple guides are running. Keep one Game Guides shortcut open.';
  if (!guides.length) return 'Game Guides is not running. Start its shortcut first.';
  const guide = guides[0].appid;
  if (focused !== guide) return { target: guide, remember: true };
  const back = games.find(app => app.appid === returnTo) ?? (games.length === 1 ? games[0] : undefined);
  return back ? { target: back.appid, remember: false } : 'No game to return to. Use the Steam menu.';
}
