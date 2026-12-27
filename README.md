# lepro-ha: Lepro LED strips in Home Assistant, over Bluetooth

[![Validate with HACS](https://img.shields.io/badge/HACS-validated-41BDF5)](https://hacs.xyz/)
[![hassfest](https://img.shields.io/badge/hassfest-passing-brightgreen)](https://developers.home-assistant.io/docs/creating_integration_manifest/)
[![MIT License](https://img.shields.io/badge/license-MIT-informational)](LICENSE)

A Home Assistant integration that controls Lepro LED strips directly over Bluetooth Low Energy. No WLED bridge, no Lepro account, no cloud and no app in between.

> [!IMPORTANT]
> **Only one model was tested in full: a Lepro S1-5.** A user also tried the ZB1 string lights. See [Supported models](#supported-models). This project is not made by Lepro and has no link with the company.

## What it does

- Finds the lights around your Bluetooth adapters and [ESPHome Bluetooth proxies](https://esphome.io/components/bluetooth_proxy/), and offers to add them.
- One light entity for the whole strip: power, brightness, color, color temperature and 12 effects.
- One light entity per segment, 25 on an S1-5, to give each its own color and brightness.
- Bulbs, spots and lamps get a single light with brightness, color and color temperature, as far as the model answers to them. **Nobody has tried one yet.**
- Two actions for what a light entity can't express: several colors along the strip, and scenes in the format of Lepro.
- Several strips at once, each with its own connection.
- A switch to hand the strip over to your PC or the Lepro app, and take it back. It works in automations.
- Comes back by itself when a strip was out of reach or unplugged.

It never changes the firmware, the Wi-Fi, the pairing or the stored length of a strip. The [library](library) it uses refuses to send those messages.

## Before you start

- Home Assistant 2026.10 or newer.
- A Bluetooth adapter that Home Assistant can use, or an ESPHome proxy with `active: true`. A proxy that only listens, such as a Shelly, can find a strip but can't control it.
- A strip already set up once in the Lepro app. A brand new one was never tried. Don't hold the button of the strip: that resets it.
- For a bulb that blinks blue, the same: set it up in the Lepro app first.
- **The Lepro app closed**, and any other program that uses the strip.

## Install

**Home Assistant 2026.11 or newer**

[![Open lepro-ha in the Marketplace of Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=alexistb2904&repository=lepro-ha&category=integration)

Press the button, install **Lepro Bluetooth**, then restart Home Assistant.

**Older versions, with HACS**

1. In HACS, open the menu at the top right and choose **Custom repositories**.
2. Add `https://github.com/alexistb2904/lepro-ha` with the type **Integration**.
3. Download **Lepro Bluetooth**, then restart Home Assistant.

**By hand**: copy `custom_components/lepro_ha` into the `custom_components` folder of your configuration, then restart Home Assistant.

Then go to **Settings**, **Devices & services**. The strip should be waiting there. If it isn't, press **Add integration** and choose **Lepro Bluetooth**.

## One connection at a time

A strip accepts a single Bluetooth connection and stops announcing itself while it has one. This integration keeps that connection open, so that orders are quick. The Lepro app, lepro-wled or DashHub can't use the strip meanwhile. Two switches on the page of the device let you share it:

- **Bluetooth connection**: turn it off to let go of the strip at once. Its lights become unavailable and Home Assistant stays away, even after a restart, until you turn it on again. If another device still has the strip at that moment, Home Assistant connects as soon as it is free.
- **Automatic disconnection**, off by default: Home Assistant hangs up one minute after the last order and connects again for the next one, which then takes a few seconds. It also connects briefly every 5 minutes to read the state. While another device has the strip, orders from Home Assistant fail.

Good to know:

- While the app holds the strip, Home Assistant can't see it and shows it as unavailable.
- Each strip takes one connection slot of the adapter or proxy that reaches it. An ESPHome proxy has three by default.
- While it stays connected, Home Assistant asks the strip for its state every 30 seconds. A change made with the button of the strip can take that long to show.

To lend the strip to a PC from an automation or a dashboard button, use the switch like any other. The name of yours is on the page of the device:

```yaml
automation:
  - alias: Give the strip to the PC while it is on
    triggers:
      - trigger: state
        entity_id: binary_sensor.my_pc
        to: ["on", "off"]
    actions:
      - action: "switch.turn_{{ 'off' if trigger.to_state.state == 'on' else 'on' }}"
        target:
          entity_id: switch.lepro_s1_5_eeff_bluetooth_connection
```

## Segments

Each segment is a light with its own color and brightness, named `light.…_segment_01` and up. Use them in scenes, scripts and automations like any other light.

- The light of the whole strip stays on top: its brightness dims every segment together, its switch turns everything off and brings the segments back as they were, and choosing a color on it paints them all.
- On string lights (ZB1, E1, EE1, PG1), each segment is a bulb and is named so: `light.…_bulb_01` and up.
- Changing a segment stops the effect that was running. Start an effect afterwards to move your own colors.
- Turning on a segment while the strip is off lights only that one.
- They are listed under **Configuration** on the page of the device. That keeps "turn on the bedroom" from reaching the strip and its 25 segments at once.

## Colors, effects and scenes

Choosing a color stops the effect. To color an effect, pass both, or choose the color and then the effect. Effects that need several colors, such as Move or Fade, start a rainbow from the current color when there is only one.

Home Assistant scenes and automations work as with any light:

```yaml
automation:
  - alias: Strip at sunset
    triggers:
      - trigger: sun
        event: sunset
    actions:
      - action: light.turn_on
        target:
          entity_id: light.lepro_s1_5_eeff
        data:
          color_temp_kelvin: 2700
          brightness_pct: 40
```

A Home Assistant scene keeps one color, the brightness and the effect. For several colors, use this action, in a script for example:

```yaml
action: lepro_ha.show_colors
target:
  entity_id: light.lepro_s1_5_eeff
data:
  colors: [[255, 0, 0], [255, 120, 0], [0, 0, 255]]
  effect: move
  speed: 70
  reverse: false
  brightness_pct: 60
```

The colors are spread evenly. Give as many as there are LEDs to set each one. `lepro_ha.play_scene` takes the text of a Lepro scene, described in the [protocol notes](library/docs/PROTOCOL.md#scenes).

## Supported models

| Model | Product id | State |
|---|---|---|
| S1-5 | 45 | **Tested** on a real strip |
| ZB1 string lights | 55 | **Tried by a user**: color, white and dimming |
| Other S1, S2, N1, SW1, OE1, PG1, E1, EE1, WL1, STV1 | 42, 44, 46, 47, 50, 63, 68 to 70, 72 to 75, 88, 96 to 112, 115 to 118 | May work: same protocol, never tried |
| Bulbs, spots and lamps: B1, B2, B3, BC1, BG1, BP1, BR1, BR2, R2, T1, O1 | other ids above 33 | May work: power, brightness, color and color temperature, never tried. No effects, no segments |
| Bulbs and lamps without white LEDs: F1, F2, SE1, ZC1, TB1, TB2 | 57, 58, 60, 71, 76, 87, 89, 120 to 122 | May work: power, brightness and color, never tried. No effects, no segments |
| Models with an id of 33 or lower | 1 to 33 | Won't work: Wi-Fi only |
| Plugs and cameras | 77 to 79, 82, 83, 86, 95, 113, 114, 123 | Won't work |

Home Assistant says so before it adds a model that nobody has tested. The functions offered also depend on what the strip answers. If you try another model, please [open an issue](https://github.com/alexistb2904/lepro-ha/issues) with the diagnostics file of the device (**Download diagnostics**). It holds no Bluetooth address.

Tried with Home Assistant 2026.12 and a real S1-5, on a local adapter, reading the strip back after each order: automatic discovery, power, brightness, colors, color temperature, every effect, both actions, coming back after a cut link (about 2 seconds) and reloading the entry.

Not tried on real hardware: ESPHome proxies, several strips at once, and a strip that loses its power. The automated tests cover several strips with simulated ones.

## Limits

- The white of the ZB1 string lights is always warm, so they get a white mode instead of a color temperature. In an action, use `white: 255`, where the number is the brightness.
- Colors and effects can't go under 10 % of the brightness. Whites go down to 1 %.
- Following a screen, music mode and calibrated color profiles are not here. [lepro-wled](https://github.com/alexistb2904/lepro-wled) has them.

## Troubleshooting

**The strip is not found, or is unavailable.** It has no power, it is too far away, or something else is connected to it. Close the Lepro app, turn off the Bluetooth of the phone for a moment, and bring an adapter or a proxy closer.

**It is found but the connection fails.** The signal is often too weak: aim for better than -75 dBm. If the strip is heard but every connection times out, the Bluetooth adapter itself may be stuck. It happened once during the tests on Linux, and turning the adapter off and on fixed it: `bluetoothctl power off`, then `bluetoothctl power on`.

**Orders are slow, or arrive late.** An order takes about 0.15 second with a good link. Delays of a second or more come from the radio. Bring an adapter or an ESPHome proxy closer. If Home Assistant runs on a machine whose Wi-Fi and Bluetooth share one card, such as an Intel AX210, turn its Wi-Fi off if it uses a cable, or use a USB Bluetooth adapter on an extension cord.

**More details.** Turn on **Enable debug logging** in the menu of the integration.

## Development

```sh
pip install pytest-homeassistant-custom-component
python tests/requirements.py > bluetooth.txt
pip install -r bluetooth.txt -r requirements-test.txt ./library
python -m pytest
(cd library && python -m pytest)
```

The tests use the simulated strip of the library and need no Bluetooth. The library lives in `library/` and has its own version, because other projects can use it from PyPI.

To release, in this order:

1. Publish `lepro-bluetooth` on PyPI with a tag such as `library-v0.1.0`, as its [README](library/README.md#development) says. Home Assistant installs it from there, at the exact version written in `manifest.json`.
2. Give this repository a description, topics and issues on GitHub. HACS checks them.
3. Put the new version in `manifest.json` and push a tag such as `v0.1.0`. The workflow runs the tests, hassfest and the HACS validation, then makes the GitHub release.
4. To be listed in HACS by default, open a pull request on [hacs/default](https://www.hacs.xyz/docs/publish/include/).

MIT license. Lepro is a trademark of its owner.
