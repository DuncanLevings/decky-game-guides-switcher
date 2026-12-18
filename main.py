# R4 shows or hides the Game Guides window, including while a game is in front.
# Steam no longer passes button presses to plugins outside its own menus, so this reads
# the built-in controller's HID reports directly: read-only, as the deck user, no root.
# Desktop Mode: R4 runs the KWin script's shortcut over D-Bus.
# Gaming Mode: the frontend names the guide; this reorders Steam's app list for gamescope,
# the same list the Steam menu writes, so Steam also moves controller input to the guide.
# Games still read the controller in the background, so the game is frozen (SIGSTOP)
# while the guide is up and resumed (SIGCONT) on the next press or any other switch.
import asyncio
import glob
import json
import os
import re
import signal

import decky

DECK_CONTROLLER = re.compile(r"^HID_ID=0003:000028DE:00001205$", re.M | re.I)
STATE_REPORT = 0x09  # byte 2 of a controller state report
R4_BYTE, R4_MASK = 13, 0x04  # SDL STEAMDECK_HBUTTON_R4 (0x400 in the high button word)
RESCAN_SECONDS = 5
PRESS_GUARD_SECONDS = 0.3  # one toggle per press, even if a report repeats
COMMAND_SECONDS = 2
SESSION_KEYS = ("DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
KWIN_TOGGLE = [
    "dbus-send", "--session", "--print-reply", "--dest=org.kde.kglobalaccel", "/component/kwin",
    "org.kde.kglobalaccel.Component.invokeShortcut", "string:GameGuidesToggle",
]
# gamescope (steamcompmgr.cpp): Steam writes the app order, gamescope reports the focused app.
STEAM_ORDER = "GAMESCOPECTRL_BASELAYER_APPID"  # 32-bit list, first focusable app wins
FOCUSED_APP = "GAMESCOPE_FOCUSED_APP"
BASELAYER_WINDOW = "GAMESCOPECTRL_BASELAYER_WINDOW"  # set by v0.4.0; cleared at start
FOCUSABLE_WINDOWS = "GAMESCOPE_FOCUSABLE_WINDOWS"  # triplets: window, appid, pid
STEAM_UI = 769  # Steam's own interface in the app order
FOCUS_POLL_SECONDS = 0.5
GUIDE_WAIT_POLLS = 6  # resume if the guide has not taken focus within 3 s
# Never freeze these, whatever tree they turn up in.
NEVER_PAUSE = {"steam", "steamwebhelper", "gamescope", "gamescope-wl", "Xwayland", "systemd", "pipewire", "wireplumber"}
SETTINGS_DIR = getattr(decky, "DECKY_PLUGIN_SETTINGS_DIR", os.path.dirname(os.path.abspath(__file__)))
SETTINGS_FILE = os.path.join(SETTINGS_DIR, "settings.json")
PAUSED_FILE = os.path.join(SETTINGS_DIR, "paused.json")  # resumed on start, in case of a crash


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


async def read_root(atom):
    """A root window property as a list of numbers; empty if unset or unreadable."""
    _, out = await run("xprop", "-root", atom)
    return [int(n) for n in re.findall(r"\d+", out.partition("=")[2])]


def reorder(order, guide, focused):
    """Steam's app order with the guide first, or, while the guide has focus, last."""
    others = [appid for appid in order if appid != guide]
    return others + [guide] if focused == guide else [guide] + others


def process_table():
    """pid -> (parent pid, command name) for every process we can see."""
    table = {}
    for stat in glob.glob("/proc/[0-9]*/stat"):
        try:
            with open(stat) as f:
                data = f.read()
        except OSError:
            continue
        end = data.rindex(")")
        table[int(stat.split("/")[2])] = (int(data[end + 2:].split()[1]), data[data.index("(") + 1:end])
    return table


def cmdline(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().decode(errors="ignore").split("\0")
    except OSError:
        return []


def game_root(appid, window_pids, table, args=cmdline):
    """The top process Steam started for an app: its reaper, else the ancestor of its window
    whose parent is Steam. None when neither is found, so nothing outside the game is touched."""
    for pid, (_, comm) in table.items():
        if comm == "reaper" and f"AppId={appid}" in args(pid):
            return pid
    for pid in window_pids:
        while pid in table:
            parent = table[pid][0]
            if parent not in table or parent <= 1:
                break
            if table[parent][1] == "steam":
                return pid
            pid = parent
    return None


def subtree(root, table):
    children = {}
    for pid, (parent, _) in table.items():
        children.setdefault(parent, []).append(pid)
    found, stack = [], [root]
    while stack:
        pid = stack.pop()
        found.append(pid)
        stack.extend(children.get(pid, []))
    return found


def send(pids, sig):
    sent = []
    for pid in pids:
        try:
            os.kill(pid, sig)
            sent.append(pid)
        except OSError:
            pass
    return sent


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, value):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            json.dump(value, f)
    except OSError as error:
        decky.logger.warning("Cannot write %s: %s", path, error)


class Plugin:
    async def _main(self):
        self.loop = asyncio.get_running_loop()
        self.nodes = {}
        self.pressed = False
        self.last_press = 0.0
        self.settings = {"pause": True, **load_json(SETTINGS_FILE, {})}
        self.paused = []  # pids frozen while the guide is up
        send(load_json(PAUSED_FILE, []), signal.SIGCONT)  # left frozen by a crash
        save_json(PAUSED_FILE, [])
        self.focus_task = None
        await set_root(BASELAYER_WINDOW, 0)  # release a window pinned by v0.4.0
        self.task = self.loop.create_task(self.watch())

    async def _unload(self):
        self.task.cancel()
        self.resume()
        for fd in list(self.nodes):
            self.close(fd)

    async def get_pause(self):
        return bool(self.settings["pause"])

    async def set_pause(self, enabled):
        self.settings["pause"] = bool(enabled)
        save_json(SETTINGS_FILE, self.settings)
        if not enabled:
            self.resume()
        return self.settings["pause"]

    async def pause(self, appid, guide):
        """Freeze the game Steam had in front. Returns a note for the panel."""
        triplets = await read_root(FOCUSABLE_WINDOWS)
        windows = [triplets[i + 2] for i in range(0, len(triplets) - 2, 3) if triplets[i + 1] == appid]
        table = process_table()
        root = game_root(appid, windows, table)
        if root is None:
            return f"; no processes found for {appid}, game not paused"
        pids = subtree(root, table)
        names = {table[pid][1] for pid in pids if pid in table}
        guide_root = game_root(guide, [], table)
        if os.getpid() in pids or names & NEVER_PAUSE or (guide_root and guide_root in pids):
            return f"; {appid} shares processes with Steam or the guide, game not paused"
        self.paused = send(pids, signal.SIGSTOP)
        save_json(PAUSED_FILE, self.paused)
        if self.focus_task:
            self.focus_task.cancel()
        self.focus_task = self.loop.create_task(self.resume_when_guide_leaves(guide))
        return f"; paused {len(self.paused)} processes of {appid}"

    def resume(self):
        if not self.paused:
            return ""
        count = len(send(self.paused, signal.SIGCONT))
        self.paused = []
        save_json(PAUSED_FILE, [])
        return f"; resumed {count} processes"

    async def resume_when_guide_leaves(self, guide):
        # Any switch that is not ours (Steam menu, a launch, the guide closing) resumes the game.
        seen = False
        polls = 0
        while self.paused:
            await asyncio.sleep(FOCUS_POLL_SECONDS)
            polls += 1
            focused = (await read_root(FOCUSED_APP) or [0])[0]
            if focused == guide:
                seen = True
            elif (seen and focused not in (0, STEAM_UI)) or (not seen and polls >= GUIDE_WAIT_POLLS):
                decky.logger.info("Focus moved to %s; resuming the game", focused)
                self.resume()

    async def toggle_guide(self, guide_appid):
        """Gaming Mode, called by the frontend. Returns what happened, for its panel."""
        guide = int(guide_appid)
        focused = (await read_root(FOCUSED_APP) or [0])[0]
        order = await read_root(STEAM_ORDER)
        note = self.resume() if focused == guide else ""
        new = reorder(order, guide, focused)
        code, out = await set_root(STEAM_ORDER, ", ".join(map(str, new)))
        if code != 0:
            return "could not switch: " + out + note
        action = "returned to the game" if focused == guide else "showed the guide"
        if focused != guide and self.settings["pause"] and focused not in (0, STEAM_UI):
            note = await self.pause(focused, guide)
        return f"{action} (focused {focused}, order {order} -> {new}){note}"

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
            if down and not self.pressed and self.loop.time() - self.last_press >= PRESS_GUARD_SECONDS:
                self.last_press = self.loop.time()
                decky.logger.info("R4 pressed (%s)", self.nodes.get(fd))
                self.loop.create_task(self.on_r4())
            self.pressed = down
