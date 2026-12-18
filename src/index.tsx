// R4 shows the running guide or returns to the game it came from. The Quick Access panel
// offers the same switch by hand. No browser or save data of its own.
import { useState, useSyncExternalStore } from 'react';
import { addEventListener, definePlugin, removeEventListener, toaster } from '@decky/api';
import { ButtonItem, Navigation, PanelSection, PanelSectionRow } from '@decky/ui';

import { guideName, nextTarget, switchTargets } from './windows';
const raiseSuccess = 2; // @decky/ui ERaiseGameWindowResult.Success
const listeners = new Set<() => void>();
let focusable: number[] = [];
let focused = 0;
let returnTo = 0;
let busy = false;

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

const lookup = (id: number) => window.appStore?.GetAppOverviewByAppID?.(id);

function notify(body: string) {
  toaster.toast({ title: guideName, body });
}

/** Raises a running window. Returns an error message, or '' on success. */
async function raise(id: number) {
  if (busy) return '';
  busy = true;
  try {
    const result = await window.SteamClient.Apps.RaiseWindowForGame(id);
    return result === raiseSuccess ? '' : 'Steam could not raise the window. Switch through the Steam menu.';
  } catch {
    return 'Window switching is unavailable on this client. Use the Steam menu.';
  } finally {
    busy = false;
  }
}

async function toggle() {
  const step = nextTarget(switchTargets(focusable, lookup), focused, returnTo);
  if (typeof step === 'string') return notify(step);
  if (step.remember) returnTo = focused;
  const error = await raise(step.target);
  if (error) notify(error);
}

function Switcher() {
  const ids = useSyncExternalStore(subscribe, () => focusable);
  const [error, setError] = useState('');
  const { guides, games } = switchTargets(ids, lookup);

  async function choose(id: number) {
    if (id === guides[0]?.appid && focused !== id) returnTo = focused;
    const message = await raise(id);
    if (message) setError(message);
    else Navigation.CloseSideMenus();
  }

  return (
    <PanelSection title="Running windows">
      <PanelSectionRow>Press R4 to show or hide the guide.</PanelSectionRow>
      {guides.length === 1 ? [guides[0], ...games].map(app => app && (
        <PanelSectionRow key={app.appid}>
          <ButtonItem layout="below" onClick={() => void choose(app.appid)}>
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
    focused = event?.focusedApp?.appid ?? 0;
    if (!Array.isArray(event?.rgFocusable)) return;
    focusable = event.rgFocusable.map(w => w.appid);
    for (const listener of listeners) listener();
  });
  const onR4 = addEventListener('r4', () => void toggle());
  return {
    name: 'Game Guides Switcher',
    titleView: <>Game Guides</>,
    icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M12 6Q7 3 2 5V19Q7 17 12 20Q17 17 22 19V5Q17 3 12 6V20" />
    </svg>,
    content: <Switcher />,
    onDismount() {
      subscription?.unregister();
      removeEventListener('r4', onR4);
      listeners.clear();
      focusable = [];
    },
  };
});
