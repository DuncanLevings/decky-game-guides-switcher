// Which running apps are the guide and which are games.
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

