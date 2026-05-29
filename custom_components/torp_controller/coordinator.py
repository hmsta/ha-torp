"""Data update coordinator for Torp Controller."""

from __future__ import annotations

from datetime import timedelta
from dataclasses import replace
import logging
from time import monotonic

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_ADDRESS,
    CONF_PIN,
    DEFAULT_NAME,
    DOMAIN,
    ENABLE_FALLBACK_POLLING,
    FALLBACK_POLL_INTERVAL,
    MIN_REFRESH_INTERVAL,
)
from .torp_ble import (
    TorpBleClient,
    TorpBmsValues,
    TorpProtocolError,
    is_bms_values_plausible,
)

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
        self._last_successful_read = 0.0
        self._read_in_progress = False
        self._force_next_refresh = False
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=(
                timedelta(seconds=FALLBACK_POLL_INTERVAL)
                if ENABLE_FALLBACK_POLLING
                else None
            ),
        )

    async def async_request_guarded_refresh(self) -> None:
        """Request a refresh unless one was recently started."""
        await self.async_request_refresh()

    async def async_force_refresh(self) -> None:
        """Request a refresh regardless of the minimum interval."""
        self._force_next_refresh = True
        await self.async_request_refresh()

    async def _async_update_data(self) -> TorpBmsValues:
        """Fetch Torp data."""
        force = self._force_next_refresh
        self._force_next_refresh = False

        if self._read_in_progress:
            if self.data is not None:
                return self.data
            raise UpdateFailed("Torp refresh already in progress")

        if not self._can_start_read(force=force):
            if self.data is not None:
                return self.data
            raise UpdateFailed("Waiting for Torp refresh cooldown")

        self._read_in_progress = True
        try:
            values = await self.client.read_bms_values()
            if is_bms_values_plausible(values):
                self._last_successful_read = monotonic()
                return values
            if self.data is not None:
                return replace(
                    self.data,
                    controller=values.controller or self.data.controller,
                    last_sync=values.last_sync or self.data.last_sync,
                    rssi=values.rssi,
                )
            raise UpdateFailed("Ignoring implausible Torp BMS response")
        except TorpProtocolError as err:
            raise UpdateFailed(str(err)) from err
        except Exception as err:
            raise UpdateFailed(f"Unexpected Torp BLE error: {err}") from err
        finally:
            self._read_in_progress = False

    def _can_start_read(self, *, force: bool = False) -> bool:
        """Return whether a BLE read can be started now."""
        now = monotonic()
        if not force and now - self._last_successful_read < MIN_REFRESH_INTERVAL:
            return False
        return True
