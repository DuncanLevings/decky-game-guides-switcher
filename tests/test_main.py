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


def plugin():
    p = main.Plugin()
    p.pressed, p.last_press = False, -10.0
    return p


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
