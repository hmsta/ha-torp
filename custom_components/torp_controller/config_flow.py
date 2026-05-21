"""Config flow for Torp Controller."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.components import bluetooth
from homeassistant.const import CONF_NAME
from homeassistant.data_entry_flow import FlowResult

from .const import CONF_ADDRESS, CONF_PIN, DEFAULT_NAME, DOMAIN, TORP_SERVICE

_LOGGER = logging.getLogger(__name__)


class TorpConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a Torp Controller config flow."""

    VERSION = 1

    def __init__(self) -> None:
        """Initialize the config flow."""
        self._discovery_info: bluetooth.BluetoothServiceInfoBleak | None = None
        self._suggested_address: str | None = None
        self._suggested_name: str | None = None

    async def async_step_bluetooth(
        self, discovery_info: bluetooth.BluetoothServiceInfoBleak
    ) -> FlowResult:
        """Handle Bluetooth discovery."""
        self._discovery_info = discovery_info
        address = discovery_info.address
        await self.async_set_unique_id(address)
        self._abort_if_unique_id_configured()
        self._suggested_address = address
        self._suggested_name = discovery_info.name or DEFAULT_NAME
        self.context["title_placeholders"] = {
            CONF_NAME: self._suggested_name,
            CONF_ADDRESS: address,
        }
        return await self.async_step_user()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle manual setup."""
        errors: dict[str, str] = {}

        if user_input is not None:
            address = user_input[CONF_ADDRESS].upper()
            await self.async_set_unique_id(address)
            self._abort_if_unique_id_configured()

            return self.async_create_entry(
                title=user_input.get(CONF_NAME) or DEFAULT_NAME,
                data={
                    CONF_ADDRESS: address,
                    CONF_PIN: user_input[CONF_PIN],
                },
            )

        discovered: dict[str, str] = {}
        for service_info in bluetooth.async_discovered_service_info(self.hass):
            if TORP_SERVICE in {uuid.lower() for uuid in service_info.service_uuids}:
                discovered[service_info.address] = (
                    service_info.name or service_info.address
                )

        address_default = self._suggested_address
        name_default = self._suggested_name or DEFAULT_NAME

        if address_default is not None:
            address_field = vol.Required(CONF_ADDRESS, default=address_default)
        else:
            address_field = vol.Required(CONF_ADDRESS)

        schema = vol.Schema(
            {
                address_field: vol.In(discovered) if discovered else str,
                vol.Optional(CONF_NAME, default=name_default): str,
                vol.Required(CONF_PIN): int,
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
            description_placeholders={"hint": "Select a discovered Torp controller or enter its Bluetooth address."},
        )
