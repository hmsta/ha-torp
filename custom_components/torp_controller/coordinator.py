"""Data update coordinator for Torp Controller."""

from __future__ import annotations

from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_ADDRESS, CONF_PIN, DEFAULT_NAME, DOMAIN
from .torp_ble import TorpBleClient, TorpBmsValues, TorpProtocolError

_LOGGER = logging.getLogger(__name__)


class TorpDataUpdateCoordinator(DataUpdateCoordinator[TorpBmsValues]):
    """Coordinate Torp polling."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        self.entry = entry
        self.client = TorpBleClient(
            hass,
            entry.data[CONF_ADDRESS],
            entry.data[CONF_PIN],
            entry.title or DEFAULT_NAME,
        )
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=20),
        )

    async def _async_update_data(self) -> TorpBmsValues:
        """Fetch Torp data."""
        try:
            return await self.client.read_bms_values()
        except TorpProtocolError as err:
            raise UpdateFailed(str(err)) from err
        except Exception as err:
            raise UpdateFailed(f"Unexpected Torp BLE error: {err}") from err
