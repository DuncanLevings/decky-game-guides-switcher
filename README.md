# Game Guides Switcher

A [Decky Loader](https://decky.xyz) plugin for the Steam Deck. In Gaming Mode, **R4** shows the [Game Guides](https://duncanlevings.github.io/steam-deck-game-guides/) app over the game you are playing, and pressing R4 again returns you to that game.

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

1. In Gaming Mode, start the **Game Guides** non-Steam shortcut (see the guide repo's `deck/README.md`). Keep it running.
2. Start a game. If Steam asks to quit the running app, cancel.
3. Press **R4** to show the guide. Press it again to return to the game.

Quick Access → Game Guides Switcher offers the same switch by hand. If the guide isn't running, R4 shows a notification instead.

## How it works

- Steam no longer passes button presses to plugins while a game is in front. The Python backend (`main.py`) therefore reads the built-in controller's HID reports (vendor 28DE, product 1205) **read-only**, as the `deck` user, without root. R4 is byte 13, mask 0x04, of a state report (type 0x09), matching SDL's `STEAMDECK_HBUTTON_R4`.
- On an R4 press it sends an event to the frontend, which calls Steam's `RaiseWindowForGame` for the guide, or for the game it came from.
- These are undocumented Steam client functions. A Steam client update can break the plugin.
- The plugin stores nothing. Guide progress stays in the guide app.

## Build

```bash
npm install
npm test
npm run release   # writes out/game-guides-switcher.zip
```

Release: `gh release create vX.Y.Z out/game-guides-switcher.zip` after bumping `version` in `package.json`.
