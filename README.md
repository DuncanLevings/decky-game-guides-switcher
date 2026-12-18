# Game Guides Switcher

A [Decky Loader](https://decky.xyz) plugin for the Steam Deck. **R4** shows the [Game Guides](https://duncanlevings.github.io/steam-deck-game-guides/) app over the game you are playing, and pressing R4 again returns you to the game. It works in Gaming Mode and Desktop Mode.

## Install

1. Install Decky Loader. It needs a password for the `deck` user (set one with `passwd` in Konsole).
2. In Decky's settings, turn on **Developer mode**.
3. In the Developer section, choose **Install plugin from URL** and enter:

   ```
   https://github.com/DuncanLevings/decky-game-guides-switcher/releases/latest/download/game-guides-switcher.zip
   ```

   Or download that zip and use **Install plugin from ZIP file**.

To update, install from the same URL again.

## Use

1. Start the **Game Guides** shortcut (see the guide repo's `deck/README.md`) and keep it running. In Desktop Mode, also install its KWin script.
2. Start a game. In Gaming Mode, if Steam asks to quit the running app, cancel.
3. Press **R4** to show the guide. Press it again to return to the game.
4. Leave R4 unbound in every Steam Input layout, or each press acts twice.

Quick Access → Game Guides Switcher lists the apps Steam reports, has a **Show or hide guide** button, and shows what the last R4 press did. Notifications repeat at most every 5 seconds.

## How it works

- Steam no longer passes button presses to plugins while a game is in front. The Python backend (`main.py`) therefore reads the built-in controller's HID reports (vendor 28DE, product 1205) **read-only**, as the `deck` user, without root. R4 is byte 13, mask 0x04, of a state report (type 0x09), matching SDL's `STEAMDECK_HBUTTON_R4`.
- **Desktop Mode:** each press runs the KWin script's **Game Guides: Show or hide** action over D-Bus (`org.kde.kglobalaccel` → `invokeShortcut GameGuidesToggle`).
- **Gaming Mode:** the frontend finds the guide in `SteamUIStore.RunningApps` by its name and calls the backend. The backend looks up the guide's window in gamescope's `GAMESCOPE_FOCUSABLE_WINDOWS` and sets `GAMESCOPECTRL_BASELAYER_WINDOW` on the root window, so gamescope shows it above the game. The next press sets it back to 0. If Steam switches apps itself (its menu, a launch), the plugin lets go. Steam's `RaiseWindowForGame` never answered for the shortcut on a Deck, so it is not used. The approach follows [DiscordDeck](https://github.com/Lexodeus/DiscordDeck).
- These are undocumented Steam and gamescope interfaces. An update can break the plugin.
- The plugin stores nothing. Guide progress stays in the guide app.

## Build

```bash
npm install
npm test
npm run test:backend   # Python; on Windows: py -3 -m unittest discover -s tests -p "test_*.py"
npm run release   # writes out/game-guides-switcher.zip
```

Release: `gh release create vX.Y.Z out/game-guides-switcher.zip` after bumping `version` in `package.json`.
