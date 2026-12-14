# ATC_MiThermometer – gas meter fork

Fork of [pvvx/ATC_MiThermometer](https://github.com/pvvx/ATC_MiThermometer), custom firmware for Telink BLE thermometers. Everything about the base firmware is documented there: supported devices, configuration, advertising formats and the control commands.

## Why this fork

A Xiaomi LYWSD03MMC with a reed switch reads a household gas meter. The magnet in the last digit wheel closes the switch once per turn. The upstream firmware only counts pulses. This fork turns the count into the real meter reading:

* The reading is stored in flash and survives a battery change or reboot.
* Each pulse adds a configurable volume (default 10 L, one turn of the 0.01 m³ wheel).
* The reading is broadcast as BTHome `gas` (0.001 m³). Home Assistant's BTHome integration shows it as a gas sensor that the Energy dashboard can use.
* The reading and the volume per pulse are set over BLE with `utils/gas_meter.py`.

Temperature, humidity and battery keep working as before.

## Hardware

Solder the reed switch between the test pad **"P8" (GPIO PA6)** and **GND** on the LYWSD03MMC board. The internal pull-up is used, so no other parts are needed. See [BoardPinout](BoardPinout) and [the upstream reed switch notes](https://github.com/pvvx/ATC_MiThermometer/issues/632#issuecomment-2783067934).

Place the switch at the meter's pulse magnet, usually marked near the last digit wheel. Check that one turn of the wheel gives exactly one pulse.

## Build

The feature is behind the `USE_GAS_METER` build flag. Normal builds are unchanged.

    make PROJECT_NAME=GAS POJECT_DEF="-DDEVICE_TYPE=DEVICE_LYWSD03MMC -DUSE_GAS_METER=1"

The TC32 toolchain is not in the repository. Point `TC32_PATH` at its `bin/` folder if it is not under `SDK/tools/linux/tc32/bin/`:

    make TC32_PATH=/path/to/tc32/bin/ PROJECT_NAME=GAS POJECT_DEF="-DDEVICE_TYPE=DEVICE_LYWSD03MMC -DUSE_GAS_METER=1"

The result is `GAS.bin`. This build sends only BTHome beacons. The ATC, Custom and MiHome formats are left out because the extra code would not fit in the retention RAM.

## Flash

Over the air from a device that already runs custom firmware:

* Browser: open [TelinkMiFlasher](https://pvvx.github.io/ATC_MiThermometer/TelinkMiFlasher.html), connect, choose `GAS.bin` with the file chooser and press _Start Flashing_.
* Command line (Linux, macOS, Raspberry Pi), needs `pip install bleak`:

      python3 utils/ble_ota.py --file GAS.bin A4:C1:38:0B:F8:E1

A device on the original Xiaomi firmware needs the first flash described upstream (TelinkMiFlasher _Do Activation_, or `ble_ota.py --stock --file GAS.bin`).

## Setup

1. In TelinkMiFlasher connect and set the reed switch mode to **Counter**, then _Send_. Only counter mode advances the reading.
2. Set the current meter reading and the volume per pulse:

       python3 utils/gas_meter.py A4:C1:38:0B:F8:E1 --set 1234.567 --step 10

   * `--set` is the reading in m³ as shown on the meter.
   * `--step` is the volume per pulse in litres. Use 10 when the magnet is in the 0.01 m³ wheel and 1 when it is in the 0.001 m³ wheel.
   * Without options the tool prints the stored values.
3. In Home Assistant the BTHome integration picks up the new `gas` entity automatically.

Below about 2 V the firmware stops working to protect the flash, so gas used while the battery is that low is not counted. Replace the battery in time.

Compare the reading with the meter now and then. If it drifts, check the switch position, then set the reading again.

## Command 0x40

Uses the config characteristic `0x1F1F` in service `0x1F10`, like the upstream commands.

| Request | Meaning |
| ------- | ------- |
| `40` | read |
| `40 <u32 litres> [<u16 litres per pulse>]` | set; values little-endian, litres = 0.001 m³ |
| `40 ffffffff <u16 litres per pulse>` | set only the step, keep the reading |

The reply is `40 <u32 litres> <u16 litres per pulse>`. A wrong length or a step of 0 is rejected with `40 fe`; a failed flash write answers `40 fd` and keeps the old values. Edges closer than 100 ms are ignored as contact bounce (`GAS_DEBOUNCE_MS`). Firmware built without the flag answers `40 ff`.
