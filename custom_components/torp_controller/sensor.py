"""Sensors for Torp Controller."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EntityCategory,
    PERCENTAGE,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_ADDRESS, DOMAIN
from .coordinator import TorpDataUpdateCoordinator
from .torp_ble import TorpBmsValues


@dataclass(frozen=True, kw_only=True)
class TorpSensorEntityDescription(SensorEntityDescription):
    """Description for Torp sensors."""

    value_fn: Callable[[TorpBmsValues], Any]


SENSORS: tuple[TorpSensorEntityDescription, ...] = (
    TorpSensorEntityDescription(
        key="battery_soc",
        name="Battery state of charge",
        translation_key="battery_soc",
        native_unit_of_measurement=PERCENTAGE,
        device_class=SensorDeviceClass.BATTERY,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.soc,
    ),
    TorpSensorEntityDescription(
        key="battery_soh",
        name="Battery state of health",
        translation_key="battery_soh",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.soh,
    ),
    TorpSensorEntityDescription(
        key="battery_voltage",
        name="Battery voltage",
        translation_key="battery_voltage",
        native_unit_of_measurement="V",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.cell_sum_voltage or data.voltage,
    ),
    TorpSensorEntityDescription(
        key="charge_voltage",
        name="Charge voltage",
        translation_key="charge_voltage",
        native_unit_of_measurement="V",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.charge_voltage,
    ),
    TorpSensorEntityDescription(
        key="battery_current",
        name="Battery current",
        translation_key="battery_current",
        native_unit_of_measurement="A",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.current,
    ),
    TorpSensorEntityDescription(
        key="watt_hours",
        name="Watt hours",
        translation_key="watt_hours",
        native_unit_of_measurement="Wh",
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: data.watt_hours,
    ),
    TorpSensorEntityDescription(
        key="cell_count",
        name="Cell count",
        translation_key="cell_count",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.cell_count,
    ),
    TorpSensorEntityDescription(
        key="min_cell_voltage",
        name="Minimum cell voltage",
        translation_key="min_cell_voltage",
        native_unit_of_measurement="V",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.min_cell_voltage,
    ),
    TorpSensorEntityDescription(
        key="max_cell_voltage",
        name="Maximum cell voltage",
        translation_key="max_cell_voltage",
        native_unit_of_measurement="V",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.max_cell_voltage,
    ),
    TorpSensorEntityDescription(
        key="bms_temperature",
        name="BMS temperature",
        translation_key="bms_temperature",
        native_unit_of_measurement="°C",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.temp_ic,
    ),
    TorpSensorEntityDescription(
        key="max_cell_temperature",
        name="Maximum cell temperature",
        translation_key="max_cell_temperature",
        native_unit_of_measurement="°C",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.max_temperature,
    ),
    TorpSensorEntityDescription(
        key="controller_temperature",
        name="Controller temperature",
        translation_key="controller_temperature",
        native_unit_of_measurement="°C",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.controller.temp_mosfet
        if data.controller is not None
        else None,
    ),
    TorpSensorEntityDescription(
        key="motor_temperature",
        name="Motor temperature",
        translation_key="motor_temperature",
        native_unit_of_measurement="°C",
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.controller.temp_motor
        if data.controller is not None
        else None,
    ),
    TorpSensorEntityDescription(
        key="input_voltage",
        name="Controller input voltage",
        translation_key="input_voltage",
        native_unit_of_measurement="V",
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.controller.input_voltage
        if data.controller is not None
        else None,
    ),
    TorpSensorEntityDescription(
        key="input_current",
        name="Controller input current",
        translation_key="input_current",
        native_unit_of_measurement="A",
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.controller.input_current
        if data.controller is not None
        else None,
    ),
    TorpSensorEntityDescription(
        key="rpm",
        name="Motor RPM",
        translation_key="rpm",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.controller.rpm if data.controller is not None else None,
    ),
    TorpSensorEntityDescription(
        key="fault_code",
        name="Controller fault code",
        translation_key="fault_code",
        value_fn=lambda data: data.controller.fault_code
        if data.controller is not None
        else None,
    ),
    TorpSensorEntityDescription(
        key="rssi",
        name="RSSI",
        translation_key="rssi",
        native_unit_of_measurement="dBm",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.rssi,
    ),
    TorpSensorEntityDescription(
        key="warning",
        name="Warning",
        translation_key="warning",
        value_fn=lambda data: data.warning,
    ),
    TorpSensorEntityDescription(
        key="error",
        name="Error",
        translation_key="error",
        value_fn=lambda data: data.error,
    ),
)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Torp sensors."""
    coordinator: TorpDataUpdateCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        TorpSensor(coordinator, entry, description) for description in SENSORS
    )


class TorpSensor(
    CoordinatorEntity[TorpDataUpdateCoordinator], SensorEntity, RestoreEntity
):
    """Torp sensor entity."""

    entity_description: TorpSensorEntityDescription

    def __init__(
        self,
        coordinator: TorpDataUpdateCoordinator,
        entry: ConfigEntry,
        description: TorpSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self._restored_native_value: Any = None
        self._attr_unique_id = f"{entry.data[CONF_ADDRESS]}_{description.key}"
        self._attr_has_entity_name = True
        self._attr_entity_category = description.entity_category
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.data[CONF_ADDRESS])},
            name=entry.title,
            manufacturer="Torp",
            model="TC500",
            connections={("bluetooth", entry.data[CONF_ADDRESS])},
        )

    async def async_added_to_hass(self) -> None:
        """Restore the last known value until the next successful BLE poll."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if (
            last_state is None
            or last_state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN)
            or self.coordinator.data is not None
        ):
            return
        try:
            self._restored_native_value = float(last_state.state)
        except ValueError:
            self._restored_native_value = last_state.state

    @property
    def available(self) -> bool:
        """Keep entities available even when the controller is asleep or unreachable."""
        return True

    @property
    def native_value(self) -> Any:
        """Return native sensor value."""
        if self.coordinator.data is None:
            return self._restored_native_value
        value = self.entity_description.value_fn(self.coordinator.data)
        if isinstance(value, float):
            return round(value, 3)
        return value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return diagnostic attributes."""
        data = self.coordinator.data
        if data is None or self.entity_description.key != "battery_soc":
            return None
        return {
            "cell_voltages": data.cell_voltages,
            "cell_sum_voltage": data.cell_sum_voltage,
            "temperatures": data.temperatures,
        }
