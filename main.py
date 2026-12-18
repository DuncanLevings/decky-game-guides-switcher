# R4 shows or hides the Game Guides window, including while a game is in front.
# Steam no longer passes button presses to plugins outside its own menus, so this reads
# the built-in controller's HID reports directly: read-only, as the deck user, no root.
# Desktop Mode: R4 runs the KWin script's shortcut over D-Bus.
# Gaming Mode: the frontend names the guide; this asks gamescope to show its window.
import asyncio
import glob
import os
import re

import decky

DECK_CONTROLLER = re.compile(r"^HID_ID=0003:000028DE:00001205$", re.M | re.I)
STATE_REPORT = 0x09  # byte 2 of a controller state report
R4_BYTE, R4_MASK = 13, 0x04  # SDL STEAMDECK_HBUTTON_R4 (0x400 in the high button word)
RESCAN_SECONDS = 5
COMMAND_SECONDS = 2
SESSION_KEYS = ("DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
KWIN_TOGGLE = [
    "dbus-send", "--session", "--print-reply", "--dest=org.kde.kglobalaccel", "/component/kwin",
    "org.kde.kglobalaccel.Component.invokeShortcut", "string:GameGuidesToggle",
]
# Gamescope shows this window above its usual choice while it is non-zero (steamcompmgr.cpp).
BASELAYER_WINDOW = "GAMESCOPECTRL_BASELAYER_WINDOW"
FOCUSABLE_WINDOWS = "GAMESCOPE_FOCUSABLE_WINDOWS"  # triplets: window, appid, pid
STEAM_FOCUS = "GAMESCOPECTRL_BASELAYER_APPID"  # Steam's own choice, written when it switches


def session_env():
    """The graphical session's variables, copied from the running Steam client."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("LD_", "PYTHON", "_MEI"))}
    env.setdefault("DISPLAY", ":0")
    for comm in glob.glob("/proc/[0-9]*/comm"):
        try:
            with open(comm) as f:
                if f.read().strip() != "steam":
                    continue
            with open(comm[:-4] + "environ", "rb") as f:
                items = f.read().split(b"\0")
        except OSError:
            continue
        for item in items:
            key, _, value = item.decode(errors="ignore").partition("=")
            if key in SESSION_KEYS:
                env[key] = value
        break
    return env


async def run(*command):
    """Runs a command in the session. Returns (exit code, output); -1 if it fails to run."""
    try:
        process = await asyncio.create_subprocess_exec(
            *command, env=session_env(),
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(process.communicate(), COMMAND_SECONDS)
        return process.returncode, out.decode(errors="ignore").strip()
    except (OSError, asyncio.TimeoutError) as error:
        return -1, str(error)


def set_root(atom, value):
    return run("xprop", "-root", "-f", atom, "32c", "-set", atom, str(value))


class Plugin:
    async def _main(self):
        self.loop = asyncio.get_running_loop()
        self.nodes = {}
        self.pressed = False
        self.pinned = 0  # the guide window we asked gamescope to show
        self.steam_choice = ""  # Steam's latest app order, from follow_steam
        self.choice_at_pin = ""
        await set_root(BASELAYER_WINDOW, 0)  # clear a pin left by an earlier run
        self.tasks = [self.loop.create_task(self.watch()), self.loop.create_task(self.follow_steam())]

    async def _unload(self):
        for task in self.tasks:
            task.cancel()
        for fd in list(self.nodes):
            self.close(fd)
        if self.pinned:
            await set_root(BASELAYER_WINDOW, 0)

    async def toggle_guide(self, guide_appid):
        """Gaming Mode, called by the frontend. Returns what happened, for its panel."""
        if self.pinned:
            self.pinned = 0
            code, out = await set_root(BASELAYER_WINDOW, 0)
            return "returned to the game" if code == 0 else "could not release the guide: " + out
        code, out = await run("xprop", "-root", FOCUSABLE_WINDOWS)
        numbers = [int(n) for n in re.findall(r"\d+", out.partition("=")[2])]
        triplets = [numbers[i:i + 3] for i in range(0, len(numbers) - 2, 3)]
        windows = [window for window, appid, _ in triplets if appid == int(guide_appid)]
        if not windows:
            return f"no window for the guide ({guide_appid}); gamescope lists {triplets or out}"
        code, out = await set_root(BASELAYER_WINDOW, windows[0])
        if code != 0:
            return "could not show the guide: " + out
        self.pinned = windows[0]
        self.choice_at_pin = self.steam_choice
        return f"showed the guide (window {windows[0]}; Steam order {self.steam_choice or 'unknown'})"

    async def follow_steam(self):
        # When Steam switches apps itself (Steam menu, a launch), stop holding the guide in front.
        while True:
            try:
                process = await asyncio.create_subprocess_exec(
                    "xprop", "-root", "-spy", STEAM_FOCUS, env=session_env(),
                    stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
                async for line in process.stdout:
                    self.steam_choice = line.decode(errors="ignore").partition("=")[2].strip()
                    if self.pinned and self.steam_choice != self.choice_at_pin:
                        decky.logger.info("Steam switched to %s; releasing the guide", self.steam_choice)
                        self.pinned = 0
                        await set_root(BASELAYER_WINDOW, 0)
                await process.wait()
            except OSError:
                pass
            await asyncio.sleep(RESCAN_SECONDS)

    async def on_r4(self):
        # Desktop Mode: KWin answers and shows or hides the guide. Gaming Mode has no KWin.
        code, _ = await run(*KWIN_TOGGLE)
        if code == 0:
            decky.logger.info("R4: ran the KWin toggle")
        else:
            await decky.emit("r4")

    async def watch(self):
        # The controller can drop off after sleep; reopen it when no node is left.
        while True:
            if not self.nodes:
                self.open_nodes()
            await asyncio.sleep(RESCAN_SECONDS)

    def open_nodes(self):
        for uevent in glob.glob("/sys/class/hidraw/hidraw*/device/uevent"):
            try:
                with open(uevent) as f:
                    if not DECK_CONTROLLER.search(f.read()):
                        continue
            except OSError:
                continue
            node = "/dev/" + uevent.split("/")[4]
            try:
                fd = os.open(node, os.O_RDONLY | os.O_NONBLOCK)
            except OSError as error:
                decky.logger.warning("Cannot read %s: %s", node, error)
                continue
            self.nodes[fd] = node
            decky.logger.info("Reading %s", node)
            self.loop.add_reader(fd, self.read, fd)

    def close(self, fd):
        self.loop.remove_reader(fd)
        os.close(fd)
        self.nodes.pop(fd, None)

    def read(self, fd):
        while True:
            try:
                data = os.read(fd, 64)
            except BlockingIOError:
                return
            except OSError:
                self.close(fd)
                return
            # Only the controller's state reports carry buttons; other nodes are ignored.
            if len(data) < 16 or data[2] != STATE_REPORT:
                continue
            down = bool(data[R4_BYTE] & R4_MASK)
            if down and not self.pressed:
                decky.logger.info("R4 pressed (%s)", self.nodes.get(fd))
                self.loop.create_task(self.on_r4())
            self.pressed = down
