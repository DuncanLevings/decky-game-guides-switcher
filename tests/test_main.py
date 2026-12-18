# Backend logic without a Deck: a stub decky module and fake session commands.
import asyncio
import os
import sys
import types
import unittest

events = []
decky = types.ModuleType("decky")
decky.logger = types.SimpleNamespace(info=lambda *a: None, warning=lambda *a: None)


async def emit(event, *args):
    events.append(event)


decky.emit = emit
sys.modules["decky"] = decky
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import main  # noqa: E402

# Windows has no SIGSTOP or SIGCONT; the values only need to differ.
main.signal = types.SimpleNamespace(SIGSTOP=19, SIGCONT=18)

GUIDE, GAME, STEAM = 3681352990, 803600, 769


class FakeSession:
    """Answers xprop like gamescope's root window, and dbus-send like KWin (or its absence)."""

    def __init__(self, focused, order, kwin=False):
        self.props = {main.FOCUSED_APP: [focused], main.STEAM_ORDER: order}
        self.kwin, self.calls = kwin, []

    async def __call__(self, *command):
        self.calls.append(command)
        if command[0] == "dbus-send":
            return (0, "") if self.kwin else (1, "no kglobalaccel")
        if command[:2] == ("xprop", "-root") and len(command) == 3:
            values = self.props.get(command[2], [])
            return 0, f"{command[2]}(CARDINAL) = " + ", ".join(map(str, values))
        if "-set" in command:
            self.props[command[-2]] = [int(n) for n in command[-1].split(", ")]
        return 0, ""


def plugin(pause=False):
    p = main.Plugin()
    p.pressed, p.last_press = False, -10.0
    p.settings, p.paused, p.focus_task = {"pause": pause}, [], None
    return p


# A Deck-like process tree: Steam starts a reaper per app.
TABLE = {
    1: (0, "systemd"), 100: (1, "steam"),
    200: (100, "reaper"), 201: (200, "pressure-vessel"), 202: (201, "Disgaea5.exe"), 203: (200, "wineserver"),
    300: (100, "reaper"), 301: (300, "chrome"),
}
ARGS = {200: ["reaper", "SteamLaunch", f"AppId={GAME}", "--"], 300: ["reaper", "SteamLaunch", f"AppId={GUIDE}", "--"]}


class ToggleTests(unittest.TestCase):
    def setUp(self):
        events.clear()

    def test_puts_the_guide_first_then_back_behind_the_game(self):
        fake = main.run = FakeSession(focused=GAME, order=[GAME, STEAM])
        self.assertIn("showed the guide", asyncio.run(plugin().toggle_guide(GUIDE)))
        self.assertEqual(fake.props[main.STEAM_ORDER], [GUIDE, GAME, STEAM])
        fake.props[main.FOCUSED_APP] = [GUIDE]  # gamescope follows the order
        self.assertIn("returned to the game", asyncio.run(plugin().toggle_guide(GUIDE)))
        self.assertEqual(fake.props[main.STEAM_ORDER], [GAME, STEAM, GUIDE])

    def test_hides_a_guide_shown_through_the_steam_menu(self):
        fake = main.run = FakeSession(focused=GUIDE, order=[GUIDE, GAME, STEAM])
        asyncio.run(plugin().toggle_guide(GUIDE))
        self.assertEqual(fake.props[main.STEAM_ORDER], [GAME, STEAM, GUIDE])

    def test_r4_uses_kwin_in_desktop_mode_and_the_frontend_otherwise(self):
        main.run = FakeSession(GAME, [], kwin=True)
        asyncio.run(plugin().on_r4())
        self.assertEqual(events, [])
        main.run = FakeSession(GAME, [], kwin=False)
        asyncio.run(plugin().on_r4())
        self.assertEqual(events, ["r4"])


class PauseTests(unittest.TestCase):
    def test_finds_the_game_tree_by_reaper_or_window(self):
        args = lambda pid: ARGS.get(pid, [])
        self.assertEqual(main.game_root(GAME, [], TABLE, args), 200)
        self.assertEqual(sorted(main.subtree(200, TABLE)), [200, 201, 202, 203])
        self.assertEqual(main.game_root(GAME, [202], TABLE, lambda pid: []), 200)
        self.assertIsNone(main.game_root(GAME, [], TABLE, lambda pid: []))
        self.assertIsNone(main.game_root(GAME, [999], TABLE, lambda pid: []))

    def run_pause(self, table, focused=GAME):
        signals = []
        main.os.kill = lambda pid, sig: signals.append((pid, sig))
        main.save_json = lambda path, value: None
        main.process_table = lambda: table
        main.cmdline = lambda pid: ARGS.get(pid, [])
        main.game_root.__defaults__ = (main.cmdline,)
        fake = main.run = FakeSession(focused=focused, order=[focused, STEAM])
        p = plugin(pause=True)
        p.loop = types.SimpleNamespace(create_task=lambda coro: coro.close())
        result = asyncio.run(p.toggle_guide(GUIDE))
        return p, fake, signals, result

    def test_pauses_the_game_and_resumes_it_on_return(self):
        p, fake, signals, result = self.run_pause(TABLE)
        self.assertIn("paused 4 processes", result)
        self.assertEqual(sorted(pid for pid, sig in signals if sig == main.signal.SIGSTOP), [200, 201, 202, 203])
        fake.props[main.FOCUSED_APP] = [GUIDE]
        result = asyncio.run(p.toggle_guide(GUIDE))
        self.assertIn("resumed 4 processes", result)
        self.assertEqual(p.paused, [])

    def test_never_pauses_steam_or_the_guide(self):
        shared = dict(TABLE)
        shared[204] = (200, "steamwebhelper")
        _, _, signals, result = self.run_pause(shared)
        self.assertIn("game not paused", result)
        self.assertEqual(signals, [])

    def test_leaves_steam_itself_alone(self):
        _, _, signals, result = self.run_pause(TABLE, focused=STEAM)
        self.assertNotIn("paused", result)
        self.assertEqual(signals, [])

    def test_resumes_when_focus_moves_elsewhere(self):
        p, fake, signals, _ = self.run_pause(TABLE)
        main.FOCUS_POLL_SECONDS = 0
        fake.props[main.FOCUSED_APP] = [GUIDE]
        steps = iter([GUIDE, STEAM, 12345])

        async def follow():
            async def moving(*command):
                if command[-1] == main.FOCUSED_APP:
                    fake.props[main.FOCUSED_APP] = [next(steps)]
                return await fake(*command)
            main.run = moving
            await p.resume_when_guide_leaves(GUIDE)
        asyncio.run(follow())
        self.assertEqual(p.paused, [])
        self.assertEqual(sorted(pid for pid, sig in signals if sig == main.signal.SIGCONT), [200, 201, 202, 203])


class ReportTests(unittest.TestCase):
    def read(self, chunks, times):
        p = plugin()
        p.nodes = {7: "/dev/hidraw2"}
        p.on_r4 = lambda: asyncio.sleep(0)
        created = []
        clock = iter(times)
        p.loop = types.SimpleNamespace(create_task=lambda coro: created.append(coro) or coro.close(),
                                       time=lambda: next(clock))

        def fake_read(fd, n):
            if not chunks:
                raise BlockingIOError()
            return chunks.pop(0)
        main.os.read = fake_read
        p.read(7)
        return len(created)

    @staticmethod
    def report(r4, kind=9):
        return bytes([1, 0, kind] + [0] * 10 + [0x04 if r4 else 0] + [0] * 50)

    def test_one_toggle_per_press_and_only_from_state_reports(self):
        r = self.report
        chunks = [r(True), r(True), r(False), r(True, kind=1), r(True)]
        self.assertEqual(self.read(chunks, [1.0, 1.0, 2.0, 2.0]), 2)

    def test_a_press_right_after_another_is_ignored(self):
        r = self.report
        chunks = [r(True), r(False), r(True)]
        self.assertEqual(self.read(chunks, [1.0, 1.0, 1.1]), 1)


if __name__ == "__main__":
    unittest.main()
