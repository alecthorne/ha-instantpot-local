"""Async wrapper around the bundled, blocking instantpot_local library."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant

from .vendor.instantpot_local.client import InstantPot
from .vendor.instantpot_local.protocol import PotStatus
from .vendor.instantpot_local.transport import (
    DiscoveredDevice,
    derive_wifi_key,
    discover,
)

BROADCAST = "255.255.255.255"
DISCOVERY_PORT = 6445
DISCOVERY_TIMEOUT = 3.0
APPLIANCE_TYPE = 0xEC


class PotError(Exception):
    """The pot could not be reached or gave an unusable answer."""


class PotAuthError(PotError):
    """The pot refused the local key."""


class PotBusyError(PotError):
    """The pot is not in standby, so a new cook was not started."""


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
    except OSError as err:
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
        self._hass = hass
        self._lock = asyncio.Lock()
        self._client = InstantPot(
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
            except PotError:
                raise
            except (OSError, ValueError, RuntimeError, IndexError) as err:
                # The library has no exception type of its own for a refused key.
                if "key agreement rejected" in str(err):
                    raise PotAuthError(str(err)) from err
                raise PotError(str(err) or type(err).__name__) from err

    async def async_status(self) -> PotStatus:
        """Read the current status."""
        return await self._run(self._client.status)

    async def async_cancel(self) -> PotStatus:
        """Stop cooking."""
        return await self._run(self._client.stop)

    async def async_set_sound(self, enabled: bool) -> None:
        """Turn the keypad sound on or off."""
        await self._run(lambda: self._client.set_sound(enabled))

    async def async_start(self, preset: str, **options: Any) -> PotStatus:
        """Start a preset, but only if the pot is idle right now."""

        def _start() -> PotStatus:
            status = self._client.status()
            if status.command_type != "standby":
                raise PotBusyError(status.command_type)
            if status.error_code != "no_error":
                raise PotError(status.error_code)
            return self._client.start_preset(preset, **options)

        return await self._run(_start)
