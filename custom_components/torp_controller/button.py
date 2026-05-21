"""Buttons for Torp Controller."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_ADDRESS, DOMAIN
from .coordinator import TorpDataUpdateCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Torp buttons."""
    coordinator: TorpDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([TorpRefreshButton(coordinator, entry)])


class TorpRefreshButton(CoordinatorEntity[TorpDataUpdateCoordinator], ButtonEntity):
    """Button to manually refresh Torp data."""

    _attr_has_entity_name = True
    _attr_name = "Refresh battery data"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: TorpDataUpdateCoordinator, entry: ConfigEntry) -> None:
        """Initialize the button."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.data[CONF_ADDRESS]}_refresh"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.data[CONF_ADDRESS])},
            name=entry.title,
            manufacturer="Torp",
            model="TC500",
            connections={("bluetooth", entry.data[CONF_ADDRESS])},
        )

    async def async_press(self) -> None:
        """Handle button press."""
        await self.coordinator.async_request_refresh()

    @property
    def available(self) -> bool:
        """Keep the manual refresh button available after transient BLE failures."""
        return True
