"""Home Assistant integration for Torp e-bike controllers."""

from __future__ import annotations

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback

from .const import CONF_ADDRESS, DOMAIN, ENABLE_FALLBACK_POLLING
from .coordinator import TorpDataUpdateCoordinator

PLATFORMS: list[Platform] = [Platform.BUTTON, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Torp Controller from a config entry."""
    coordinator = TorpDataUpdateCoordinator(hass, entry)

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _register_advertisement_refresh(hass, entry, coordinator)
    if ENABLE_FALLBACK_POLLING:
        await coordinator.async_refresh()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a Torp Controller config entry."""
    coordinator: TorpDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        if unregister := getattr(coordinator, "unregister_advertisement_refresh", None):
            unregister()
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok


def _register_advertisement_refresh(
    hass: HomeAssistant,
    entry: ConfigEntry,
    coordinator: TorpDataUpdateCoordinator,
) -> None:
    """Refresh shortly after the configured controller advertises."""
    @callback
    def _async_bluetooth_callback(
        service_info: bluetooth.BluetoothServiceInfoBleak,
        change: bluetooth.BluetoothChange,
    ) -> None:
        hass.async_create_task(coordinator.async_request_guarded_refresh())

    coordinator.unregister_advertisement_refresh = bluetooth.async_register_callback(
        hass,
        _async_bluetooth_callback,
        {"address": entry.data[CONF_ADDRESS]},
        bluetooth.BluetoothScanningMode.ACTIVE,
    )
