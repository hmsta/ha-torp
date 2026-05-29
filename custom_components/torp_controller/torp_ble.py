"""BLE protocol helpers for Torp controllers."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, UTC
import logging
import struct
import time
from typing import Any

from bleak import BleakClient
from bleak.backends.device import BLEDevice
from bleak_retry_connector import establish_connection

from homeassistant.components import bluetooth
from homeassistant.core import HomeAssistant

from .const import (
    BMS_STARTUP_RETRY_INTERVAL,
    BMS_STARTUP_RETRY_TIMEOUT,
    COMM_BMS_GET_VALUES,
    COMM_EXT_NRF_PASSWORD,
    COMM_GET_VALUES,
    NRF_PASSWORD_ENTER,
    TORP_RX,
    TORP_SERVICE,
    TORP_TX,
)

_LOGGER = logging.getLogger(__name__)


def first_plausible_bms_payload(payloads: list[bytes]) -> TorpBmsValues | None:
    """Return the first plausible BMS payload from received packets."""
    for payload in payloads:
        if payload and payload[0] == COMM_BMS_GET_VALUES:
            bms_values = decode_bms_values(payload)
            if is_bms_values_plausible(bms_values):
                return bms_values
    return None


@dataclass(slots=True)
class TorpControllerValues:
    """Decoded controller values."""

    temp_mosfet: float | None = None
    temp_motor: float | None = None
    motor_current: float | None = None
    input_current: float | None = None
    current_id: float | None = None
    current_iq: float | None = None
    duty_cycle: float | None = None
    rpm: float | None = None
    input_voltage: float | None = None
    amp_hours: float | None = None
    amp_hours_charged: float | None = None
    watt_hours: float | None = None
    watt_hours_charged: float | None = None
    tachometer: int | None = None
    tachometer_abs: int | None = None
    fault_code: int | None = None
    raw_hex: str | None = None


@dataclass(slots=True)
class TorpBmsValues:
    """Decoded BMS values."""

    controller: TorpControllerValues | None = None
    last_sync: datetime | None = None
    rssi: int | None = None
    voltage: float | None = None
    charge_voltage: float | None = None
    current: float | None = None
    current_ic: float | None = None
    amp_hours: float | None = None
    watt_hours: float | None = None
    cell_count: int | None = None
    cell_voltages: list[float] = field(default_factory=list)
    temperatures: list[float] = field(default_factory=list)
    temp_ic: float | None = None
    temp_humidity: float | None = None
    humidity: float | None = None
    temp_max_cell: float | None = None
    soc: float | None = None
    soh: float | None = None
    can_id: int | None = None
    warning: int | None = None
    error: int | None = None
    raw_hex: str | None = None

    @property
    def min_cell_voltage(self) -> float | None:
        """Return minimum cell voltage."""
        return min(self.cell_voltages) if self.cell_voltages else None

    @property
    def max_cell_voltage(self) -> float | None:
        """Return maximum cell voltage."""
        return max(self.cell_voltages) if self.cell_voltages else None

    @property
    def cell_sum_voltage(self) -> float | None:
        """Return battery voltage calculated from cell voltages."""
        return round(sum(self.cell_voltages), 3) if self.cell_voltages else None

    @property
    def max_temperature(self) -> float | None:
        """Return maximum reported BMS temperature."""
        candidates = list(self.temperatures)
        if self.temp_ic is not None:
            candidates.append(self.temp_ic)
        if self.temp_max_cell is not None:
            candidates.append(self.temp_max_cell)
        return max(candidates) if candidates else None


def is_bms_values_plausible(values: TorpBmsValues) -> bool:
    """Return whether decoded BMS values look usable."""
    if values.cell_count is None or values.cell_count <= 0:
        return False
    if values.cell_voltages and len(values.cell_voltages) != values.cell_count:
        return False
    if values.soc is not None and not 0 <= values.soc <= 100:
        return False
    if values.soh is not None and not 0 <= values.soh <= 100:
        return False
    if values.cell_voltages and not all(1.5 <= voltage <= 5.0 for voltage in values.cell_voltages):
        return False
    return True


class TorpProtocolError(Exception):
    """Raised when the Torp protocol exchange fails."""


def crc16(data: bytes) -> int:
    """Return Torp packet CRC16."""
    table = []
    for value in range(256):
        entry = value
        for _ in range(8):
            if entry & 1:
                entry = ((entry >> 1) ^ 0xA001) & 0xFFFF
            else:
                entry = (entry >> 1) & 0xFFFF
        table.append(entry)

    crc = 0
    for byte in data:
        crc = (table[((crc >> 8) ^ byte) & 0xFF] ^ ((crc << 8) & 0xFFFF)) & 0xFFFF
    return crc


def frame(payload: bytes) -> bytes:
    """Frame a Torp command payload."""
    crc = crc16(payload)
    if len(payload) < 256:
        return bytes([2, len(payload)]) + payload + struct.pack(">H", crc) + bytes([3])
    return bytes([3]) + struct.pack(">H", len(payload)) + payload + struct.pack(">H", crc) + bytes([3])


class PacketDecoder:
    """Incrementally decode Torp framed packets."""

    def __init__(self) -> None:
        """Initialize the decoder."""
        self._buffer = bytearray()

    def feed(self, data: bytes) -> list[bytes]:
        """Feed notification bytes and return complete payloads."""
        self._buffer.extend(data)
        decoded: list[bytes] = []

        while True:
            while self._buffer and self._buffer[0] not in (2, 3):
                self._buffer.pop(0)
            if len(self._buffer) < 5:
                return decoded

            start = self._buffer[0]
            if start == 2:
                payload_len = self._buffer[1]
                header_len = 2
            else:
                if len(self._buffer) < 6:
                    return decoded
                payload_len = (self._buffer[1] << 8) | self._buffer[2]
                header_len = 3

            total_len = header_len + payload_len + 2 + 1
            if len(self._buffer) < total_len:
                return decoded

            packet = bytes(self._buffer[:total_len])
            del self._buffer[:total_len]
            if packet[-1] != 3:
                continue

            payload = packet[header_len : header_len + payload_len]
            got_crc = struct.unpack(
                ">H", packet[header_len + payload_len : header_len + payload_len + 2]
            )[0]
            if crc16(payload) != got_crc:
                _LOGGER.warning("Ignoring Torp packet with CRC mismatch: %s", packet.hex())
                continue
            decoded.append(payload)


class BufferReader:
    """Read big-endian typed values with bounds checks."""

    def __init__(self, data: bytes) -> None:
        """Initialize the reader."""
        self.data = data
        self.offset = 0

    @property
    def remaining(self) -> int:
        """Return remaining unread bytes."""
        return len(self.data) - self.offset

    def u8(self) -> int:
        """Read an unsigned byte."""
        self._need(1)
        value = self.data[self.offset]
        self.offset += 1
        return value

    def i16(self) -> int:
        """Read a signed int16."""
        self._need(2)
        value = struct.unpack_from(">h", self.data, self.offset)[0]
        self.offset += 2
        return value

    def u16(self) -> int:
        """Read an unsigned int16."""
        self._need(2)
        value = struct.unpack_from(">H", self.data, self.offset)[0]
        self.offset += 2
        return value

    def i32(self) -> int:
        """Read a signed int32."""
        self._need(4)
        value = struct.unpack_from(">i", self.data, self.offset)[0]
        self.offset += 4
        return value

    def f16(self, scale: float) -> float:
        """Read a scaled signed int16."""
        return self.i16() / scale

    def f32(self, scale: float) -> float:
        """Read a scaled signed int32."""
        return self.i32() / scale

    def _need(self, size: int) -> None:
        if self.remaining < size:
            raise TorpProtocolError("BMS payload ended while decoding")


def decode_bms_values(payload: bytes) -> TorpBmsValues:
    """Decode a COMM_BMS_GET_VALUES response.

    This follows the VESC/Torp BMS order found in the Android app. The parser is
    deliberately bounds-tolerant because battery firmware variants may append or
    omit trailing fields.
    """
    if not payload or payload[0] != COMM_BMS_GET_VALUES:
        raise TorpProtocolError(f"Unexpected BMS payload: {payload.hex()}")

    reader = BufferReader(payload[1:])
    values = TorpBmsValues(raw_hex=payload.hex())

    try:
        values.voltage = reader.f32(1_000_000)
        values.charge_voltage = reader.f32(1_000_000)
        values.current = reader.f32(1_000_000)
        values.current_ic = reader.f32(1_000_000)
        values.amp_hours = reader.f32(1_000)
        values.watt_hours = reader.f32(1_000)
        values.cell_count = reader.u8()

        if values.cell_count is not None and 0 <= values.cell_count <= 32:
            values.cell_voltages = [reader.f16(1_000) for _ in range(values.cell_count)]
            for _ in range(values.cell_count):
                if reader.remaining:
                    reader.u8()

        if reader.remaining:
            temp_count = reader.u8()
            if 0 <= temp_count <= 16:
                for _ in range(temp_count):
                    if reader.remaining >= 2:
                        values.temperatures.append(reader.f16(100))

        if reader.remaining >= 2:
            values.temp_ic = reader.f16(100)
        if reader.remaining >= 2:
            values.temp_humidity = reader.f16(100)
        if reader.remaining >= 2:
            values.humidity = reader.f16(100)
        if reader.remaining >= 2:
            values.temp_max_cell = reader.f16(100)
        if reader.remaining >= 2:
            values.soc = reader.f16(10)
        if reader.remaining >= 2:
            values.soh = reader.f16(10)
        if reader.remaining >= 1:
            values.can_id = reader.u8()
        if reader.remaining >= 2:
            values.warning = reader.u16()
        if reader.remaining >= 2:
            values.error = reader.u16()
    except TorpProtocolError:
        _LOGGER.debug("Could not fully decode BMS payload: %s", payload.hex(), exc_info=True)

    return values


def decode_controller_values(payload: bytes) -> TorpControllerValues:
    """Decode a COMM_GET_VALUES response."""
    if not payload or payload[0] != COMM_GET_VALUES:
        raise TorpProtocolError(f"Unexpected controller payload: {payload.hex()}")

    reader = BufferReader(payload[1:])
    values = TorpControllerValues(raw_hex=payload.hex())

    try:
        values.temp_mosfet = reader.f16(10)
        values.temp_motor = reader.f16(10)
        values.motor_current = reader.f32(100)
        values.input_current = reader.f32(100)
        values.current_id = reader.f32(100)
        values.current_iq = reader.f32(100)
        values.duty_cycle = reader.f16(1000)
        values.rpm = float(reader.i32())
        values.input_voltage = reader.f16(10)
        values.amp_hours = reader.f32(10_000)
        values.amp_hours_charged = reader.f32(10_000)
        values.watt_hours = reader.f32(10_000)
        values.watt_hours_charged = reader.f32(10_000)
        values.tachometer = reader.i32()
        values.tachometer_abs = reader.i32()
        values.fault_code = reader.u8()
    except TorpProtocolError:
        _LOGGER.debug(
            "Could not fully decode controller payload: %s", payload.hex(), exc_info=True
        )

    return values


class TorpBleClient:
    """BLE client for Torp controller read-only commands."""

    def __init__(
        self,
        hass: HomeAssistant,
        address: str,
        pin: int,
        name: str,
    ) -> None:
        """Initialize the client."""
        self.hass = hass
        self.address = address
        self.pin = pin
        self.name = name

    def _device(self) -> BLEDevice | None:
        """Return the best current BLE device from Home Assistant Bluetooth."""
        return bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        )

    def _rssi(self) -> int | None:
        """Return the latest RSSI from Home Assistant Bluetooth advertisements."""
        service_info = bluetooth.async_last_service_info(
            self.hass, self.address, connectable=True
        )
        if service_info is None:
            service_info = bluetooth.async_last_service_info(
                self.hass, self.address, connectable=False
            )
        return service_info.rssi if service_info is not None else None

    async def read_bms_values(self) -> TorpBmsValues:
        """Connect, authenticate, request BMS values, and disconnect."""
        device = self._device()
        if device is None:
            raise TorpProtocolError(f"Torp controller {self.address} is not currently visible")
        rssi = self._rssi()

        decoder = PacketDecoder()
        payloads: list[bytes] = []
        bms_event = asyncio.Event()
        controller_event = asyncio.Event()

        def on_notify(_sender: Any, data: bytearray) -> None:
            for payload in decoder.feed(bytes(data)):
                _LOGGER.debug("Torp notification payload: %s", payload.hex())
                payloads.append(payload)
                if payload and payload[0] == COMM_BMS_GET_VALUES:
                    bms_event.set()
                if payload and payload[0] == COMM_GET_VALUES:
                    controller_event.set()

        def get_device() -> BLEDevice | None:
            latest = self._device()
            if latest is None:
                return None
            return latest

        client = await establish_connection(
            BleakClient,
            device,
            self.name,
            ble_device_callback=get_device,
            use_services=[TORP_SERVICE],
        )

        try:
            await client.start_notify(TORP_RX, on_notify)

            auth_payload = (
                bytes([COMM_EXT_NRF_PASSWORD, NRF_PASSWORD_ENTER])
                + struct.pack(">I", self.pin)
            )
            await client.write_gatt_char(TORP_TX, frame(auth_payload), response=False)
            await asyncio.sleep(0.35)
            await client.write_gatt_char(TORP_TX, frame(bytes([COMM_BMS_GET_VALUES])), response=False)
            await asyncio.sleep(0.35)
            await client.write_gatt_char(TORP_TX, frame(bytes([COMM_GET_VALUES])), response=False)

            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if bms_event.is_set() and controller_event.is_set():
                    break
                await asyncio.sleep(0.1)

            controller_values = None
            for payload in payloads:
                if payload and payload[0] == COMM_GET_VALUES:
                    controller_values = decode_controller_values(payload)
                    break

            if bms_values := first_plausible_bms_payload(payloads):
                bms_values.controller = controller_values
                bms_values.last_sync = datetime.now(UTC)
                bms_values.rssi = rssi
                return bms_values

            retry_deadline = time.monotonic() + BMS_STARTUP_RETRY_TIMEOUT
            while time.monotonic() < retry_deadline:
                await asyncio.sleep(BMS_STARTUP_RETRY_INTERVAL)
                await client.write_gatt_char(TORP_TX, frame(bytes([COMM_BMS_GET_VALUES])), response=False)
                await asyncio.sleep(0.2)
                if bms_values := first_plausible_bms_payload(payloads):
                    bms_values.controller = controller_values
                    bms_values.last_sync = datetime.now(UTC)
                    bms_values.rssi = rssi
                    return bms_values

            # Ask for controller values as a harmless second ping to wake noisy firmware.
            await client.write_gatt_char(TORP_TX, frame(bytes([COMM_GET_VALUES])), response=False)
            await asyncio.sleep(1.0)
            if bms_values := first_plausible_bms_payload(payloads):
                bms_values.controller = controller_values
                bms_values.last_sync = datetime.now(UTC)
                bms_values.rssi = rssi
                return bms_values

            raise TorpProtocolError(
                "No plausible BMS response from Torp controller; BMS may still be waking"
            )
        finally:
            try:
                await client.stop_notify(TORP_RX)
            except Exception:
                _LOGGER.debug("Failed to stop Torp notifications cleanly", exc_info=True)
            await client.disconnect()
