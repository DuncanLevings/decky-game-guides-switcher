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


class FakeSession:
    def __init__(self, kwin=False, focusable="GAMESCOPE_FOCUSABLE_WINDOWS(CARDINAL) = 41943047, 803600, 900, 50331651, 3681352990, 901"):
        self.kwin, self.focusable, self.calls = kwin, focusable, []

    async def __call__(self, *command):
        self.calls.append(command)
        if command[0] == "dbus-send":
            return (0, "") if self.kwin else (1, "no kglobalaccel")
        if command[:3] == ("xprop", "-root", main.FOCUSABLE_WINDOWS):
            return 0, self.focusable
        return 0, ""


def plugin():
    p = main.Plugin()
    p.pinned, p.pressed, p.steam_choice, p.choice_at_pin = 0, False, "803600, 769", ""
    return p


class ToggleTests(unittest.TestCase):
    def setUp(self):
        events.clear()

    def test_shows_then_releases_the_guide_window(self):
        fake = main.run = FakeSession()
        p = plugin()
        result = asyncio.run(p.toggle_guide(3681352990))
        self.assertIn("showed the guide", result)
        self.assertEqual(p.pinned, 50331651)
        self.assertEqual(fake.calls[-1][-1], "50331651")
        result = asyncio.run(p.toggle_guide(3681352990))
        self.assertEqual(result, "returned to the game")
        self.assertEqual(fake.calls[-1][-1], "0")
        self.assertEqual(p.pinned, 0)

    def test_reports_a_missing_guide_window(self):
        main.run = FakeSession(focusable="GAMESCOPE_FOCUSABLE_WINDOWS(CARDINAL) = 41943047, 803600, 900")
        p = plugin()
        self.assertIn("no window for the guide", asyncio.run(p.toggle_guide(3681352990)))
        self.assertEqual(p.pinned, 0)

    def test_r4_uses_kwin_in_desktop_mode_and_the_frontend_otherwise(self):
        main.run = FakeSession(kwin=True)
        asyncio.run(plugin().on_r4())
        self.assertEqual(events, [])
        main.run = FakeSession(kwin=False)
        asyncio.run(plugin().on_r4())
        self.assertEqual(events, ["r4"])


class ReportTests(unittest.TestCase):
    def test_r4_fires_once_per_press(self):
        p = plugin()
        p.nodes = {7: '/dev/hidraw2'}
        p.on_r4 = lambda: asyncio.sleep(0)
        created = []
        p.loop = types.SimpleNamespace(create_task=lambda coro: created.append(coro) or coro.close())
        report = lambda r4: bytes([1, 0, 9] + [0] * 10 + [0x04 if r4 else 0] + [0] * 50)
        other = bytes([1, 0, 1] + [0] * 10 + [0x04] + [0] * 50)  # not a state report
        chunks = [report(True), report(True), report(False), other, report(True)]
        def fake_read(fd, n):
            if not chunks:
                raise BlockingIOError()
            return chunks.pop(0)
        main.os.read = fake_read
        p.read(7)
        self.assertEqual(len(created), 2)


if __name__ == "__main__":
    unittest.main()
