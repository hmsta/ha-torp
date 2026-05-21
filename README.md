# Torp Controller for Home Assistant

Bring your Torp TC500 into Home Assistant. The TC500 is a compact,
high-performance aftermarket e-bike controller for bikes such as the Sur-Ron
Light Bee, with Bluetooth tuning and telemetry through the Torp mobile app. This
integration reads that local BLE telemetry directly, so Home Assistant can show
battery charge, cell health, temperatures, controller data, signal strength, and
fault status on your dashboard without opening the app.

![Torp Controller sensors in Home Assistant](docs/images/screenshot.jpg)

## Features

- Reads battery state of charge, state of health, voltage, current, cell count,
  min/max cell voltage, and battery temperatures.
- Reads controller values such as controller temperature, motor temperature,
  input voltage, input current, RPM, and fault code.
- Supports ESPHome Bluetooth Proxy with active connections.
- Adds diagnostic RSSI and a manual refresh button.
- Read-only: the integration does not change controller settings.

## Example Use Cases

- Stop charging at a chosen limit, for example by switching off a Shelly
  controlled socket when the battery reaches 80%.
- Send a phone notification when the controller reports a fault code or the BMS
  reports a warning/error.
- Alert when battery or controller temperature is higher than expected after a
  ride or during charging.
- Track state of charge in a dashboard without opening the Torp mobile app.
- Detect whether the bike is nearby or recently awake using the RSSI diagnostic
  sensor and the normal Home Assistant entity update time.

## Requirements

- Home Assistant with Bluetooth support enabled.
- A Bluetooth adapter or ESPHome Bluetooth Proxy that can actively connect to
  the controller.
- Torp controller Bluetooth name/address and PIN. These are usually printed on
  the controller label.

If you use an ESPHome proxy, it must have active BLE connections enabled:

```yaml
esp32_ble_tracker:

bluetooth_proxy:
  active: true
```

Shelly Bluetooth proxies are not sufficient for this integration because they
do not proxy active GATT connections.

## Installation

Copy this folder into your Home Assistant config directory:

```text
custom_components/torp_controller
```

Then restart Home Assistant.

## Configuration

1. Keep the ESPHome Bluetooth proxy online and close the Torp phone app fully.
2. Turn on or wake the Torp controller.
3. In Home Assistant, go to **Settings > Devices & services > Add integration**.
4. Search for **Torp Controller**.
5. Use the discovered Torp device, or enter the Bluetooth address shown in
   Home Assistant's Bluetooth advertisement monitor.

```text
Address: <your Torp controller Bluetooth address>
PIN: <your Torp controller Bluetooth PIN>
```

The Bluetooth name and PIN are usually printed on the Torp controller label.

Only one client should connect to the controller at a time. Fully close the
Torp mobile app before Home Assistant tries to read data.

## Entities

The integration exposes sensors for:

- Battery state of charge and health
- Battery voltage and current
- Controller input voltage and current
- Cell count and min/max cell voltage
- BMS and maximum cell temperature
- Controller and motor temperature
- Motor RPM
- Controller fault code
- BMS warning and error code
- RSSI diagnostic value

It also creates a **Refresh battery data** button for manual polling.

## Polling

The default polling interval is 20 seconds. This is intentionally short so Home
Assistant can capture the latest battery value when you arrive and switch the
bike off shortly afterwards.

## Limitations

The integration is read-only. It authenticates with the Bluetooth PIN, requests
`COMM_BMS_GET_VALUES`, and exposes battery sensors.

The first live run may need parser adjustment if the installed Torp firmware
uses a different BMS payload layout.

## Development Notes

The BLE protocol was derived from the Torp Android app. The controller exposes:

```text
Service: ebd40001-0082-4944-9afd-24162b54118c
Write:   ebd40002-0082-4944-9afd-24162b54118c
Notify:  ebd40003-0082-4944-9afd-24162b54118c
```

The packet format is VESC-like framing with Torp's CRC16 variant.
