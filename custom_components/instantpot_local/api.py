"""Async wrapper around the bundled, blocking instantpot_local library."""

import asyncio
from collections.abc import Callable
import contextlib
import socket
import threading

from homeassistant.core import HomeAssistant

from .vendor.instantpot_local.protocol import (
    PotStatus,
    build_preset,
    build_set_sound,
    build_status_query,
    build_stop,
    parse_status,
)
from .vendor.instantpot_local.transport import (
    DiscoveredDevice,
    LocalTransport,
    derive_wifi_key,
    discover,
)

BROADCAST = "255.255.255.255"
DISCOVERY_PORT = 6445
DISCOVERY_TIMEOUT = 3.0
APPLIANCE_TYPE = 0xEC
SESSION_TIMEOUT = 15.0

# OverflowError covers a reply that advertises an impossible port number.
LIBRARY_ERRORS = (OSError, ValueError, RuntimeError, IndexError, OverflowError)


class PotError(Exception):
    """The pot could not be reached or gave an unusable answer."""


class PotAuthError(PotError):
    """The pot refused the local key."""


class PotBusyError(PotError):
    """The pot is not in standby, so a new cook was not started."""


class _BoundedTransport(LocalTransport):
    """Limits the length of a whole protocol 3 session.

    The library limits each read, but not their number, so a device that keeps
    sending would otherwise hold a worker thread and block Cancel for good.
    """

    _watchdog: threading.Timer | None = None

    def _authenticate_v3(self, sock: socket.socket) -> bytes:
        def _expire() -> None:
            with contextlib.suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)

        self._watchdog = threading.Timer(SESSION_TIMEOUT, _expire)
        self._watchdog.daemon = True
        self._watchdog.start()
        return super()._authenticate_v3(sock)

    def send(self, appliance_payload: bytes) -> bytes:
        """Send one command and return the reply."""
        try:
            return super().send(appliance_payload)
        finally:
            if self._watchdog is not None:
                self._watchdog.cancel()
                self._watchdog = None


async def async_find_pots(
    hass: HomeAssistant, host: str | None = None
) -> list[DiscoveredDevice]:
    """Find pots on the local network, or check a single address."""

    def _find() -> list[DiscoveredDevice]:
        return discover(
            host=host or BROADCAST, port=DISCOVERY_PORT, timeout=DISCOVERY_TIMEOUT
        )

    try:
        found = await hass.async_add_executor_job(_find)
    except LIBRARY_ERRORS as err:
        raise PotError(str(err)) from err
    return [device for device in found if device.appliance_type == APPLIANCE_TYPE]


def make_key(ssid: str, password: str, mac: str) -> str:
    """Derive the local key. The password itself is never stored."""
    return derive_wifi_key(ssid, password, bytes.fromhex(mac.replace(":", ""))).hex()


class Pot:
    """One pot. Requests run one at a time, off the event loop."""

    def __init__(
        self,
        hass: HomeAssistant,
        *,
        host: str,
        port: int,
        device_id: int,
        protocol: int,
        mac: str | None,
        key: str | None,
    ) -> None:
        """Prepare the connection. Nothing is sent yet."""
        self._hass = hass
        self._lock = asyncio.Lock()
        self.transport = _BoundedTransport(
            host,
            device_id,
            port=port,
            protocol=protocol,
            mac=mac,
            bootstrap_key=bytes.fromhex(key) if key else None,
        )

    async def _run[T](self, func: Callable[[], T]) -> T:
        async with self._lock:
            try:
                return await self._hass.async_add_executor_job(func)
            except LIBRARY_ERRORS as err:
                # The library has no exception type of its own for a refused key.
                if "key agreement rejected" in str(err):
                    raise PotAuthError(str(err)) from err
                raise PotError(str(err) or type(err).__name__) from err

    def _status(self) -> PotStatus:
        return parse_status(self.transport.send(build_status_query()))

    async def async_status(self) -> PotStatus:
        """Read the current status."""
        return await self._run(self._status)

    async def async_cancel(self) -> PotStatus:
        """Stop cooking."""
        return await self._run(lambda: parse_status(self.transport.send(build_stop())))

    async def async_set_sound(self, enabled: bool) -> None:
        """Turn the keypad sound on or off."""
        await self._run(lambda: self.transport.send(build_set_sound(enabled)))

    async def async_start(
        self,
        preset: str,
        *,
        cook_time: int,
        pressure: str,
        adjust: str,
        keep_warm: bool,
        delay_time: int | None,
    ) -> PotStatus:
        """Start a preset, but only if the pot is idle right now."""
        command = build_preset(
            preset,
            cook_time=cook_time,
            pressure=pressure,
            adjust=adjust,
            keep_warm=keep_warm,
            delay_time=delay_time,
        )

        def _start() -> PotStatus:
            status = self._status()
            if status.command_type != "standby":
                raise PotBusyError(status.command_type)
            if status.error_code != "no_error":
                raise PotError(status.error_code)
            return parse_status(self.transport.send(command))

        return await self._run(_start)
