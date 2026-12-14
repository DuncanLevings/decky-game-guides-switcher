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
