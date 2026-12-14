// Experimental Quick Access switcher. Focus running apps only, with no browser or save data of its own.
import { useState, useSyncExternalStore } from 'react';
import { definePlugin } from '@decky/api';
import { ButtonItem, Navigation, PanelSection, PanelSectionRow } from '@decky/ui';

import { guideName, switchTargets } from './windows';
const raiseSuccess = 2; // @decky/ui ERaiseGameWindowResult.Success
const listeners = new Set<() => void>();
let focusable: number[] = [];

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

function Switcher() {
  const ids = useSyncExternalStore(subscribe, () => focusable);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const { guides, games } = switchTargets(ids, id => window.appStore?.GetAppOverviewByAppID?.(id));

  async function raise(id: number) {
    if (busy) return;
    setBusy(true);
    try {
      const result = await window.SteamClient.Apps.RaiseWindowForGame(id);
      if (result === raiseSuccess) Navigation.CloseSideMenus();
      else setError('Steam could not raise the window. Switch through the Steam menu.');
    } catch {
      setError('Window switching is unavailable on this client. Use the Steam menu.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <PanelSection title="Running windows">
      {guides.length === 1 ? [guides[0], ...games].map(app => app && (
        <PanelSectionRow key={app.appid}>
          <ButtonItem layout="below" disabled={busy} onClick={() => void raise(app.appid)}>
            {app.display_name === guideName ? 'Show guide' : 'Return to ' + app.display_name}
          </ButtonItem>
        </PanelSectionRow>
      )) : (
        <PanelSectionRow>
          {guides.length > 1 ? 'Multiple guides found. Keep one shortcut running.' :
            'Start the Game Guides shortcut and a game, then switch once through Steam. If no windows appear, use the Steam menu.'}
        </PanelSectionRow>
      )}
      {error && <PanelSectionRow>{error}</PanelSectionRow>}
    </PanelSection>
  );
}

export default definePlugin(() => {
  const subscription = window.SteamClient?.System?.UI?.RegisterForFocusChangeEvents?.(event => {
    if (!Array.isArray(event?.rgFocusable)) return;
    focusable = event.rgFocusable.map(w => w.appid);
    for (const listener of listeners) listener();
  });
  return {
    name: 'Game Guides Switcher',
    titleView: <>Game Guides</>,
    icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M12 6Q7 3 2 5V19Q7 17 12 20Q17 17 22 19V5Q17 3 12 6V20" />
    </svg>,
    content: <Switcher />,
    onDismount() {
      subscription?.unregister();
      listeners.clear();
      focusable = [];
    },
  };
});
