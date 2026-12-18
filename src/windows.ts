// The client can list several focusable windows per app. Only offer a unique guide.
export interface RunningApp { appid: number; display_name: string }
export const guideName = 'Game Guides';

export function switchTargets(ids: number[], lookup: (id: number) => RunningApp | null | undefined) {
  const windows: RunningApp[] = [];
  for (const id of new Set(ids)) {
    if (id <= 0) continue;
    const app = lookup(id);
    if (app?.display_name) windows.push(app);
  }
  const guides = windows.filter(app => app.display_name === guideName);
  const games = windows.filter(app => app.display_name !== guideName);
  return { guides, games };
}

/**
 * What R4 does: from a game show the guide (remembering the game), from the guide return
 * to the remembered game, or the only other running one. A string explains why it can't.
 */
export function nextTarget(
  { guides, games }: ReturnType<typeof switchTargets>, focused: number, returnTo: number,
): { target: number; remember: boolean } | string {
  if (guides.length > 1) return 'Multiple guides found. Keep one shortcut running.';
  if (!guides.length) return 'Start the Game Guides shortcut first.';
  const guide = guides[0].appid;
  if (focused !== guide) return { target: guide, remember: true };
  const back = games.find(app => app.appid === returnTo) ?? (games.length === 1 ? games[0] : undefined);
  return back ? { target: back.appid, remember: false } : 'No game to return to. Use the Steam menu.';
}
