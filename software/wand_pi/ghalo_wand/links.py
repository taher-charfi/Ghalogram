"""How the wand talks to the phone.

- BleLink: the real link, Bluetooth Low Energy (contract §1.1). The Pi is the GATT server (peripheral) and
  advertises the Ghalogram service under the name GH-W-<serial>; the phone app scans for that service.
  Uses the `bless` library, which drives BlueZ (the Pi's Bluetooth stack) through D-Bus.
- ConsoleLink: the same messages on the terminal (one JSON per line in, one per line out), to try the
  program on a PC or on the Pi without a phone. The lines come from button.StdinReader, which shares stdin
  with the keyboard button commands.
"""
import asyncio
import json
import sys
from typing import Callable

from .protocol import INFO_UUID, RX_UUID, SERVICE_UUID, TX_UUID, NdjsonDecoder, encode, packets


class BleLink:
    """Bluetooth peripheral exposing RX (write), TX (notify) and INFO (read)."""

    def __init__(self, name: str, info, on_message: Callable[[dict], None],
                 packet_size: int = 180, on_event: Callable[[str], None] = print):
        # 180 bytes per notification: under the MTU the phone negotiates (Android asks 247 -> 244 usable,
        # iOS gets 185 -> 182). A packet larger than the MTU would be cut by BlueZ and break the line.
        # info: the INFO dict, or a function giving it (read again at each phone read: the live-view address
        # can change when the Pi joins another Wi-Fi)
        self.name, self.info, self.on_message = name, info, on_message
        self.packet_size = packet_size
        self._event = on_event
        self._decoder = NdjsonDecoder()
        self._queue: asyncio.Queue[dict] = asyncio.Queue()
        self._server = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self.sent = self.received = 0

    async def start(self):
        from bless import (BlessServer, GATTAttributePermissions,  # imported here: not needed in console mode
                           GATTCharacteristicProperties)
        self._loop = asyncio.get_running_loop()
        server = BlessServer(name=self.name, loop=self._loop)
        server.read_request_func = self._read
        server.write_request_func = self._write
        P, A = GATTCharacteristicProperties, GATTAttributePermissions
        await server.add_new_service(SERVICE_UUID)
        await server.add_new_characteristic(SERVICE_UUID, RX_UUID, P.write, None, A.writeable)
        await server.add_new_characteristic(SERVICE_UUID, TX_UUID, P.notify | P.read, bytearray(b""), A.readable)
        info = self._info_bytes()
        await server.add_new_characteristic(SERVICE_UUID, INFO_UUID, P.read, info, A.readable)
        await server.start()
        self._server = server
        asyncio.create_task(self._sender())
        self._event(f"Bluetooth prêt : la canne s'annonce sous le nom {self.name}")

    async def stop(self):
        if self._server:
            await self._server.stop()

    # BlueZ calls these when the phone reads or writes a characteristic
    def _info_bytes(self) -> bytearray:
        info = self.info() if callable(self.info) else self.info
        return bytearray(json.dumps(info, separators=(",", ":")).encode("utf-8"))

    def _read(self, characteristic, **kwargs):
        if callable(self.info) and str(characteristic.uuid).lower() == INFO_UUID:
            characteristic.value = self._info_bytes()
        return characteristic.value

    def _write(self, characteristic, value, **kwargs):
        if str(characteristic.uuid).lower() != RX_UUID:
            return
        n_errors = len(self._decoder.errors)
        for m in self._decoder.feed(bytes(value)):
            self.received += 1
            # hand over to the asyncio loop: BlueZ may call us from another thread
            self._loop.call_soon_threadsafe(self.on_message, m)
        for bad in self._decoder.errors[n_errors:]:
            self._loop.call_soon_threadsafe(self._event, f"ligne reçue abîmée (ignorée) : {bad[:80]}…")

    def send(self, message: dict):
        """Queues one message for the phone (never blocks)."""
        self._queue.put_nowait(message)

    async def _sender(self):
        tx = self._server.get_characteristic(TX_UUID)
        while True:
            m = await self._queue.get()
            for p in packets(m, self.packet_size):
                tx.value = bytearray(p)
                self._server.update_value(SERVICE_UUID, TX_UUID)   # one notification per packet
                await asyncio.sleep(0.008)                         # let BlueZ send it before the next one
            self.sent += 1


class ConsoleLink:
    """Phone messages typed (or piped) on stdin, wand messages printed on stdout, one JSON per line.

    stdin itself is read by button.StdinReader (it also carries the keyboard button commands); the JSON lines
    it finds come here through `feed_line`, from the reader's thread.
    """

    def __init__(self, on_message: Callable[[dict], None], on_event: Callable[[str], None] = print):
        self.on_message = on_message
        self._event = on_event
        self._decoder = NdjsonDecoder()
        self._loop: asyncio.AbstractEventLoop | None = None
        self.sent = self.received = 0

    async def start(self):
        self._loop = asyncio.get_running_loop()
        self._event("mode console : un message JSON par ligne ; Entrée = appui court, l + Entrée = appui long "
                    "(Ctrl+C pour quitter)")

    def feed_line(self, line: str):
        """One line of stdin starting with '{' (called from the stdin thread)."""
        n_errors = len(self._decoder.errors)
        for m in self._decoder.feed((line.rstrip("\r\n") + "\n").encode("utf-8")):
            self.received += 1
            self._loop.call_soon_threadsafe(self.on_message, m)
        for bad in self._decoder.errors[n_errors:]:
            self._loop.call_soon_threadsafe(self._event, f"ligne JSON illisible (ignorée) : {bad[:80]}")

    async def stop(self):
        pass

    def send(self, message: dict):
        sys.stdout.write(encode(message).decode("utf-8"))
        sys.stdout.flush()
        self.sent += 1
