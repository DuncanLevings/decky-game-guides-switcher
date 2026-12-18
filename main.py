# Tells the frontend when R4 is pressed, including while a game is in front.
# Steam no longer passes button presses to plugins outside its own menus, so this reads
# the built-in controller's HID reports directly: read-only, as the deck user, no root.
import asyncio
import glob
import os
import re

import decky

DECK_CONTROLLER = re.compile(r"^HID_ID=0003:000028DE:00001205$", re.M | re.I)
STATE_REPORT = 0x09  # byte 2 of a controller state report
R4_BYTE, R4_MASK = 13, 0x04  # SDL STEAMDECK_HBUTTON_R4 (0x400 in the high button word)
RESCAN_SECONDS = 5


class Plugin:
    async def _main(self):
        self.loop = asyncio.get_running_loop()
        self.nodes = {}
        self.pressed = False
        self.task = self.loop.create_task(self.watch())

    async def _unload(self):
        self.task.cancel()
        for fd in list(self.nodes):
            self.close(fd)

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
                self.loop.create_task(decky.emit("r4"))
            self.pressed = down
