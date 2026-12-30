"""A simulated pot on the loopback interface, speaking protocol 3.

It is written from the same protocol notes as the library. It shows that the
integration and library work together, not that a real pot behaves this way.
"""

import contextlib
import hashlib
import os
import socket
import threading
import time
from unittest.mock import patch

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.instantpot_local import api
from custom_components.instantpot_local.const import DOMAIN
from custom_components.instantpot_local.vendor.instantpot_local.protocol import finalize
from custom_components.instantpot_local.vendor.instantpot_local.sst import (
    DISCOVERY_KEY,
    build_frame,
    parse_frame,
)

SSID, PASSWORD = "Test Network", "test-password"
MAC = bytes.fromhex("020000000001")
MAC_TEXT = "02:00:00:00:00:01"
KEY = hashlib.sha256(SSID.encode() + PASSWORD.encode() + MAC).digest()


def cbc(data, key, encrypt):
    cipher = Cipher(algorithms.AES(key), modes.CBC(bytes(16)))
    worker = cipher.encryptor() if encrypt else cipher.decryptor()
    return worker.update(data) + worker.finalize()


def read_exact(sock, size):
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise ConnectionError
        data += chunk
    return data


def read_packet(sock):
    head = read_exact(sock, 6)
    return head + read_exact(sock, int.from_bytes(head[2:4], "big") + 2)


class FakePot:
    """Keeps a status, applies commands to it and records them."""

    def __init__(self):
        self.key = KEY
        self.device_id = 0
        self.serial = b"0000EC11100020010000000000000000"
        self.mac = MAC
        self.commands = []
        self.command_type = 0
        self.preset = 0
        self.cook = 0
        self.flags = 0b100010  # lid open, sound on
        self.error = 0
        self.port = None
        self.stall = False
        self.tcp = socket.create_server(("127.0.0.1", 0))
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.bind(("127.0.0.1", 0))
        self.udp_port = self.udp.getsockname()[1]
        self.threads = [
            threading.Thread(target=self._serve_tcp, daemon=True),
            threading.Thread(target=self._serve_udp, daemon=True),
        ]
        for thread in self.threads:
            thread.start()

    def close(self):
        # shutdown wakes a thread blocked in accept or recv; close alone may not.
        for sock in (self.tcp, self.udp):
            with contextlib.suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)
            sock.close()
        for thread in self.threads:
            thread.join(2)

    def status(self):
        out = bytearray(62)
        out[0], out[2], out[9], out[13] = 0xAA, 0xEC, 3, 3
        out[14], out[18], out[19] = self.preset, self.command_type, self.error
        out[22:24] = bytes(divmod(self.cook, 60))
        out[33] = self.flags
        return finalize(out)

    def _apply(self, msg):
        if msg[13] == 3:
            return
        self.commands.append(msg)
        if msg[18] == 7:
            self.flags = self.flags | 32 if msg[35] else self.flags & ~32
        elif msg[18] in (0, 2, 3):
            self.command_type, self.preset = msg[18], msg[14]
            self.cook = msg[25] * 60 + msg[26]

    def _serve_udp(self):
        while True:
            try:
                _, peer = self.udp.recvfrom(2048)
            except OSError:
                return
            if not peer:
                return
            ssid = b"Instant_Pot_Test"
            plain = bytearray(41 + len(ssid) + 80)
            plain[4:8] = (self.port or self.tcp.getsockname()[1]).to_bytes(4, "little")
            plain[8:40] = self.serial
            plain[40] = len(ssid)
            plain[41 : 41 + len(ssid)] = ssid
            plain[63 + len(ssid) : 69 + len(ssid)] = self.mac
            pad = padding.PKCS7(128).padder()
            padded = pad.update(bytes(plain)) + pad.finalize()
            enc = Cipher(algorithms.AES(DISCOVERY_KEY), modes.ECB()).encryptor()
            head = bytearray(40)
            head[:2] = b"\x5a\x5a"
            head[20:26] = self.device_id.to_bytes(6, "little")
            inner = bytes(head) + enc.update(padded) + enc.finalize() + bytes(16)
            size = (len(inner) + 16).to_bytes(2, "big")
            self.udp.sendto(b"\x83\x70" + size + bytes(4) + inner + bytes(16), peer)

    def _serve_tcp(self):
        while True:
            try:
                sock, _ = self.tcp.accept()
            except OSError:
                return
            with sock, contextlib.suppress(OSError, ValueError):
                self._session(sock)

    def _session(self, sock):
        hello = read_packet(sock)
        client = cbc(hello[8:40], self.key, False)
        if hashlib.sha256(client).digest() != hello[40:72]:
            sock.sendall(b"\x83\x70\x00\x05\x20\x0f\x00\x00ERROR")
            return
        mine = os.urandom(32)
        sock.sendall(
            b"\x83\x70\x00\x40\x20\x01\x00\x00"
            + cbc(mine, client, True)
            + hashlib.sha256(mine).digest()
        )
        session = bytes(a ^ b for a, b in zip(client, mine, strict=True))
        packet = read_packet(sock)
        plain = cbc(packet[6:-32], session, False)
        assert hashlib.sha256(packet[:6] + plain).digest() == packet[-32:]
        request = parse_frame(plain[2 : len(plain) - (packet[5] >> 4)])
        self._apply(request.payload)
        while self.stall:
            self._reply(sock, session, 9999)
            time.sleep(0.02)
        self._reply(sock, session, request.message_id)

    def _reply(self, sock, session, message_id):
        plain = b"\x00\x01" + build_frame(self.status(), 0x8020, message_id)
        pad = -len(plain) % 16
        plain += bytes(pad)
        head = b"\x83\x70" + (len(plain) + 30).to_bytes(2, "big")
        head += b"\x20" + bytes([pad << 4 | 3])
        sock.sendall(
            head + cbc(plain, session, True) + hashlib.sha256(head + plain).digest()
        )


@pytest.fixture(autouse=True)
def _custom_integrations(enable_custom_integrations):
    return


@pytest.fixture
def pot(socket_enabled):
    fake = FakePot()
    with (
        patch.object(api, "DISCOVERY_PORT", fake.udp_port),
        patch.object(api, "DISCOVERY_TIMEOUT", 0.3),
        patch.object(api, "BROADCAST", "127.0.0.1"),
    ):
        yield fake
    fake.close()


@pytest.fixture
def entry(hass, pot):
    item = MockConfigEntry(
        domain=DOMAIN,
        title="Instant Pot",
        unique_id=MAC_TEXT,
        data={
            "host": "127.0.0.1",
            "port": pot.tcp.getsockname()[1],
            "mac": MAC_TEXT,
            "pot_device_id": 0,
            "protocol": 3,
            "bootstrap_key": KEY.hex(),
        },
    )
    item.add_to_hass(hass)
    return item
