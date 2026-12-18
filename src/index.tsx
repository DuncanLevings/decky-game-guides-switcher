// Gaming Mode half of R4: find the running guide and ask the backend to show or hide its
// window. Desktop Mode is handled entirely in the backend through KWin. No save data.
import { useEffect, useState } from 'react';
import { addEventListener, callable, definePlugin, removeEventListener, toaster } from '@decky/api';
import { ButtonItem, PanelSection, PanelSectionRow, ToggleField } from '@decky/ui';

import { guideName, switchTargets, type RunningApp } from './windows';
const desktopUI = 7; // EUIMode.Desktop: Desktop Mode's client, where the backend uses KWin
const notifyEvery = 5000;
const toggleGuide = callable<[guideAppid: number], string>('toggle_guide');
const getPause = callable<[], boolean>('get_pause');
const setPause = callable<[enabled: boolean], boolean>('set_pause');

let busy = false;
let lastNotice = 0;
let lastR4 = ''; // shown in the panel: what the last press saw and did

const runningApps = (): RunningApp[] => window.SteamUIStore?.RunningApps ?? [];

function notify(body: string) {
  if (Date.now() - lastNotice < notifyEvery) return;
  lastNotice = Date.now();
  toaster.toast({ title: guideName, body });
}

function record(text: string) {
  lastR4 = new Date().toLocaleTimeString() + ' ' + text;
  console.log('[Game Guides Switcher]', lastR4);
}

async function toggle() {
  if (busy) return;
  busy = true;
  try {
    if (await window.SteamClient.UI.GetUIMode() === desktopUI) return;
    const apps = runningApps();
    const { guides } = switchTargets(apps);
    const seen = `running ${apps.map(app => `${app.display_name} ${app.appid}`).join(', ') || 'none'}`;
    if (guides.length !== 1) {
      const message = guides.length ? 'Multiple guides are running. Keep one Game Guides shortcut open.' : 'Game Guides is not running. Start its shortcut first.';
      record(`${seen}: ${message}`);
      return notify(message);
    }
    const result = await toggleGuide(guides[0].appid);
    record(`${seen}: ${result}`);
    if (!/^(showed|returned)/.test(result)) notify('Could not switch. See Quick Access → Game Guides Switcher.');
  } catch (error) {
    record('failed: ' + String(error));
  } finally {
    busy = false;
  }
}

function Switcher() {
  const [apps, setApps] = useState(runningApps);
  const [last, setLast] = useState(lastR4);
  const [pause, setPauseState] = useState(true);
  useEffect(() => { void getPause().then(setPauseState); }, []);
  useEffect(() => {
    const timer = setInterval(() => { setApps(runningApps()); setLast(lastR4); }, 1000);
    return () => clearInterval(timer);
  }, []);
  const { guides } = switchTargets(apps);

  return (
    <PanelSection title="Game Guides">
      <PanelSectionRow>Press R4 to show or hide the guide.</PanelSectionRow>
      {guides.length === 1 && (
        <PanelSectionRow>
          <ButtonItem layout="below" onClick={() => void toggle()}>Show or hide guide</ButtonItem>
        </PanelSectionRow>
      )}
      <PanelSectionRow>
        <ToggleField
          label="Pause the game while the guide is up"
          description="Stops the game reacting to buttons. It resumes on the next R4 press or any other switch."
          checked={pause}
          onChange={enabled => void setPause(enabled).then(setPauseState)}
        />
      </PanelSectionRow>
      <PanelSectionRow>
        {apps.length ? 'Steam reports: ' + apps.map(app => `${app.display_name} (${app.appid})`).join(', ') + '.' : 'Steam reports no running apps.'}
        {guides.length === 0 && ' No guide found: name the shortcut "Game Guides".'}
      </PanelSectionRow>
      <PanelSectionRow>{last ? 'Last R4: ' + last : 'No R4 press seen since Steam started.'}</PanelSectionRow>
    </PanelSection>
  );
}

export default definePlugin(() => {
  const onR4 = addEventListener('r4', () => void toggle());
  return {
    name: 'Game Guides Switcher',
    titleView: <>Game Guides</>,
    icon: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
      <path d="M12 6Q7 3 2 5V19Q7 17 12 20Q17 17 22 19V5Q17 3 12 6V20" />
    </svg>,
    content: <Switcher />,
    onDismount() {
      removeEventListener('r4', onR4);
    },
  };
});
