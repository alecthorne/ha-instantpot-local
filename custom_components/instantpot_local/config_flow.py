"""Setup screens."""

from collections.abc import Mapping
from typing import Any

import probatio

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_MAC, CONF_PASSWORD, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    BooleanSelector,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from .api import Pot, PotAuthError, PotError, async_find_pots, make_key
from .const import (
    CONF_ALLOW_START,
    CONF_BOOTSTRAP_KEY,
    CONF_DEVICE_ID,
    CONF_PROTOCOL,
    CONF_SSID,
    DOMAIN,
)
from .vendor.instantpot_local.transport import DiscoveredDevice

WIFI_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_SSID): TextSelector(),
        probatio.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
    }
)


def _unique_id(device: DiscoveredDevice) -> str:
    return format_mac(device.mac) if device.mac else device.serial


class InstantPotConfigFlow(ConfigFlow, domain=DOMAIN):
    """Find the pot, then check that the local key works."""

    VERSION = 1

    def __init__(self) -> None:
        """Start with no pot found."""
        self._device: DiscoveredDevice | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options screen."""
        return InstantPotOptionsFlow()

    async def _async_find(self, host: str | None) -> str | None:
        """Look for the pot. Returns an error key, or None when found."""
        try:
            pots = await async_find_pots(self.hass, host)
        except PotError:
            return "cannot_connect"
        if not pots:
            return "cannot_connect" if host else "not_found"
        if len(pots) > 1:
            return "multiple_found"
        if pots[0].protocol == 3 and not pots[0].mac:
            return "not_supported"
        self._device = pots[0]
        return None

    async def _async_check(self, key: str | None) -> str | None:
        """Read the status once. Returns an error key, or None when it works."""
        device = self._device
        assert device is not None
        pot = Pot(
            self.hass,
            host=device.host,
            port=device.port,
            device_id=device.device_id,
            protocol=device.protocol,
            mac=device.mac,
            key=key,
        )
        try:
            await pot.async_status()
        except PotAuthError:
            # Seen by the library's author: an unregistered pot reports ID 0,
            # and gets a real ID once it has been online.
            return "registered" if device.device_id else "invalid_auth"
        except PotError:
            return "cannot_connect"
        return None

    def _data(self, key: str | None) -> dict[str, Any]:
        device = self._device
        assert device is not None
        return {
            CONF_HOST: device.host,
            CONF_PORT: device.port,
            CONF_MAC: format_mac(device.mac) if device.mac else None,
            CONF_DEVICE_ID: device.device_id,
            CONF_PROTOCOL: device.protocol,
            CONF_BOOTSTRAP_KEY: key,
        }

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address, or search for the pot."""
        errors: dict[str, str] = {}
        if user_input is not None:
            error = await self._async_find(
                user_input.get(CONF_HOST, "").strip() or None
            )
            if error is None:
                assert self._device is not None
                await self.async_set_unique_id(_unique_id(self._device))
                self._abort_if_unique_id_configured()
                if self._device.protocol == 3:
                    return await self.async_step_wifi()
                error = await self._async_check(None)
                if error is None:
                    return self.async_create_entry(
                        title="Instant Pot", data=self._data(None)
                    )
            errors["base"] = error
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema({probatio.Optional(CONF_HOST): TextSelector()}),
                user_input,
            ),
            errors=errors,
        )

    async def async_step_dhcp(
        self, discovery_info: DhcpServiceInfo
    ) -> ConfigFlowResult:
        """Notice a new pot, or a known pot with a new address."""
        await self.async_set_unique_id(format_mac(discovery_info.macaddress))
        self._abort_if_unique_id_configured(updates={CONF_HOST: discovery_info.ip})
        # The address range is shared with other appliances, so ask the device.
        if error := await self._async_find(discovery_info.ip):
            return self.async_abort(reason=error)
        assert self._device is not None
        if self._device.protocol != 3 or _unique_id(self._device) != self.unique_id:
            return self.async_abort(reason="not_supported")
        return await self.async_step_wifi()

    async def async_step_wifi(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the Wi-Fi details that the local key is made from."""
        errors: dict[str, str] = {}
        if user_input is not None:
            key, error = await self._async_try_wifi(user_input)
            if error is None:
                return self.async_create_entry(
                    title="Instant Pot", data=self._data(key)
                )
            errors["base"] = error
        return self._wifi_form("wifi", user_input, errors)

    async def _async_try_wifi(
        self, user_input: dict[str, Any]
    ) -> tuple[str, str | None]:
        assert self._device is not None and self._device.mac is not None
        key = make_key(
            user_input[CONF_SSID], user_input[CONF_PASSWORD], self._device.mac
        )
        return key, await self._async_check(key)

    def _wifi_form(
        self, step_id: str, user_input: dict[str, Any] | None, errors: dict[str, str]
    ) -> ConfigFlowResult:
        shown = {CONF_SSID: user_input[CONF_SSID]} if user_input else None
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(WIFI_SCHEMA, shown),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start again with the key after the pot refused it."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Make a new key."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            error = await self._async_find(entry.data[CONF_HOST])
            if error is None:
                assert self._device is not None
                await self.async_set_unique_id(_unique_id(self._device))
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                key, error = await self._async_try_wifi(user_input)
                if error is None:
                    return self.async_update_reload_and_abort(
                        entry, data=self._data(key)
                    )
            errors["base"] = error
        return self._wifi_form("reauth_confirm", user_input, errors)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()
        if user_input is not None:
            error = await self._async_find(user_input[CONF_HOST].strip())
            if error is None:
                assert self._device is not None
                await self.async_set_unique_id(_unique_id(self._device))
                self._abort_if_unique_id_mismatch(reason="wrong_device")
                key = entry.data[CONF_BOOTSTRAP_KEY]
                error = await self._async_check(key)
                if error is None:
                    return self.async_update_reload_and_abort(
                        entry, data=self._data(key)
                    )
            errors["base"] = error
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                probatio.Schema({probatio.Required(CONF_HOST): TextSelector()}),
                user_input or {CONF_HOST: entry.data[CONF_HOST]},
            ),
            errors=errors,
        )


class InstantPotOptionsFlow(OptionsFlow):
    """Lets the user allow remote starts."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=probatio.Schema(
                {
                    probatio.Required(
                        CONF_ALLOW_START,
                        default=self.config_entry.options.get(CONF_ALLOW_START, False),
                    ): BooleanSelector()
                }
            ),
        )
