// R4 shows the running guide or returns to the game it came from, in Gaming Mode only
// (Desktop Mode has its own KWin toggle). No browser or save data of its own.
import { useEffect, useState } from 'react';
import { addEventListener, definePlugin, removeEventListener, toaster } from '@decky/api';
import { ButtonItem, Navigation, PanelSection, PanelSectionRow } from '@decky/ui';

import { guideName, nextTarget, switchTargets, type RunningApp } from './windows';
const raiseSuccess = 2; // ERaiseGameWindowResult.Success
const gamepadUI = 4; // EUIMode.GamePad; Desktop Mode's client reports 7
const notifyEvery = 5000;

let focused = 0; // from Steam's focus events, when they arrive
let lastRaised = 0; // our own record, in case they don't
let returnTo = 0;
let busy = false;
let lastNotice = 0;

const runningApps = (): RunningApp[] => window.SteamUIStore?.RunningApps ?? [];
const currentApp = () => focused || lastRaised;

function notify(body: string) {
  if (Date.now() - lastNotice < notifyEvery) return;
  lastNotice = Date.now();
  toaster.toast({ title: guideName, body });
}

/** Raises a running window. Returns an error message, or '' on success. */
async function raise(id: number) {
  try {
    const result = await window.SteamClient.Apps.RaiseWindowForGame(id);
    if (result !== raiseSuccess) return `Steam could not raise the window (result ${result}). Use the Steam menu.`;
    lastRaised = id;
    return '';
  } catch {
    return 'Window switching is unavailable on this client. Use the Steam menu.';
  }
}

async function toggle() {
  if (busy) return;
  busy = true;
  try {
    if (await window.SteamClient.UI.GetUIMode() !== gamepadUI) return;
    const step = nextTarget(switchTargets(runningApps()), currentApp(), returnTo);
    if (typeof step === 'string') return notify(step);
    if (step.remember) returnTo = currentApp();
    const error = await raise(step.target);
    if (error) notify(error);
  } finally {
    busy = false;
  }
}

function Switcher() {
  const [apps, setApps] = useState(runningApps);
  const [error, setError] = useState('');
  useEffect(() => {
    const timer = setInterval(() => setApps(runningApps()), 1000);
    return () => clearInterval(timer);
  }, []);
  const { guides, games } = switchTargets(apps);

  async function choose(id: number) {
    if (id === guides[0]?.appid && currentApp() !== id) returnTo = currentApp();
    const message = await raise(id);
    if (message) setError(message);
    else Navigation.CloseSideMenus();
  }

  return (
    <PanelSection title="Running apps">
      <PanelSectionRow>Press R4 to show or hide the guide.</PanelSectionRow>
      {guides.length === 1 && [guides[0], ...games].map(app => (
        <PanelSectionRow key={app.appid}>
          <ButtonItem layout="below" onClick={() => void choose(app.appid)}>
            {app === guides[0] ? 'Show guide' : 'Return to ' + app.display_name}
          </ButtonItem>
        </PanelSectionRow>
      ))}
      <PanelSectionRow>
        {apps.length ? 'Steam reports: ' + apps.map(app => `${app.display_name} (${app.appid})`).join(', ') + '.' : 'Steam reports no running apps.'}
        {guides.length === 0 && ' No guide found: name the shortcut "Game Guides".'}
        {` Focused: ${currentApp() || 'unknown'}.`}
      </PanelSectionRow>
      {error && <PanelSectionRow>{error}</PanelSectionRow>}
    </PanelSection>
  );
}

export default definePlugin(() => {
  const subscription = window.SteamClient?.System?.UI?.RegisterForFocusChangeEvents?.(event => {
    focused = event?.focusedApp?.appid ?? 0;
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
    },
  };
});
