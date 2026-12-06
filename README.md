# Genesis WP

<!-- ha-marketplace:exclude-start -->
[![License][license-shield]](LICENSE)
[![hacs][hacsbadge]][hacs]
<!-- ha-marketplace:exclude-end -->

A custom component for [Home Assistant](https://home-assistant.io/), domain `genesis_wp`, for heat pumps built on the Thermia Genesis controller platform. They are reached over Modbus TCP. The first target is the Stiebel Eltron WPE-I 07.1 Plus, which has an internal WPM-G controller.

It is built on the [pythermiagenesis17](https://github.com/ulrichwi/pythermiagenesis17) fork of the `genesis-wp` library, and it can be installed alongside the upstream `thermiagenesis` integration.

> **Status: in development, not released.** The integration is read-only by default. Up to three writable entities (one `climate` and two `number` entities) are available only after the explicit write opt-in (see *Changing settings*).

<!-- ha-marketplace:exclude-start -->
## Installation

HACS custom repository, once a release is tagged:

1. In HACS, add `https://github.com/ulrichwi/thermiagenesis` as a custom repository of type *Integration*.
2. Install **Genesis WP** and restart Home Assistant.
3. Go to *Settings → Devices & services → Add integration* and search for **Genesis WP**.

Manual install: copy `custom_components/genesis_wp/` into your Home Assistant `custom_components/` folder and restart.
<!-- ha-marketplace:exclude-end -->

## Configuration is done in the UI

*Settings → Devices & services → Add integration → Genesis WP* asks what to add:

- **Real heat pump**: enter the host name or IP address and pick the model. The Modbus TCP port (default 502) sits under *Advanced*. By default the integration only reads; it never writes to the heat pump (see *Changing settings* below for the opt-in).
- **Emulated heat pump**: pick a firmware profile recorded from a real unit. The integration runs [genesis-wp-emulator](https://github.com/ulrichwi/pythermiagenesis17) inside Home Assistant on `127.0.0.1` with a free port and simulated drift. It never reaches a real device. A second step offers the plant's modules (hot water, pool, cooling, second heating circuit and others) as switches, starting from what the recording contains; the library decides which modules can be switched. Entities follow the chosen modules. To change them later, remove the entry and add it again. The device is named "… (emulated)" and can sit next to a real one. Removing or reloading the entry stops the emulator.

Both kinds of entry have **Configure** (the options): one choice per module of the model. *Automatic* follows what the heat pump reports, and a module reported absent gets no entities. *Installed* keeps the entities of a fitted module the heat pump reports absent. A module that is fitted but switched off, such as passive cooling in winter, already keeps its entities on Automatic. *Not installed* hides a module the heat pump does not have. Saving reloads the entry.

The heat pump's entities sit on child devices of the heat pump, one per plant section: heating system, additional heating circuits, buffer tank, hot water, cooling, pool, internal heat pump, refrigerant safety module, electric meter and energy, controller. A section without entities gets no child device. Alarms and read-only settings appear under *Diagnostic*.

An emulator on another machine also works: run `genesis-wp-emulator --host 0.0.0.0 --port 5020 --dynamics` there (from the genesis-wp library's `emulator` extra), then add a **Real heat pump** with that host and port 5020.

## Changing settings (opt-in, off by default)

The integration is read-only until you switch on *Configure → Allow changing controller settings*. A second step lets you select which settings to expose as a `climate` or `number` entity (category *Configuration*). The room set point is a climate entity with a fixed heating mode; hot water start and stop temperatures remain number entities. Unselected settings stay read-only; switching the global option off removes all write entities and makes the integration read-only again. Use Home Assistant's standard `climate.set_temperature` and `number.set_value` services; there are no integration-specific write services or other writable entities.

| Entity | Range | Step |
|---|---|---|
| Room set point (heating circuit 1; fixed heat mode) | 10.0 to 30.0 °C | 0.5 K |
| Hot water start temperature | 25.0 °C up to 5 K below the stop temperature | 0.5 K |
| Hot water stop temperature | 5 K above the start temperature (at least 30.0 °C) up to 65.0 °C | 0.5 K |

- The ranges are those of the manufacturer's app. A value outside them, or one that breaks the 5 K rule, is refused before anything is sent. To move both hot water values up, raise the stop temperature first, then the start temperature; to move them down, lower the start temperature first.
- A change sends one write, reads the register back, and keeps the old state if the heat pump did not take the value.
- The controller may ignore the hot water values unless its hot water mode is *Normal*; the integration cannot read that mode.
- The hot water entities exist only if the hot water module is present.
- Writes require a signed-in user; service calls without a user ID, including automations, are refused. Rapid changes are debounced for 0.5 seconds so only the final value in a burst is sent.
- Try this first on an **Emulated heat pump** entry. The integration is provided without warranty; you are responsible for damage caused by writes. Writes can wear the controller's non-volatile memory. Writing to a real plant is at your own risk.

## Heating curve card

The integration ships a dashboard card and loads it automatically; there is no resource to add. The card draws the heating curves of the listed circuits in one chart: supply temperature over outdoor temperature through the seven curve points of each circuit, a marker for each circuit's current operating point, and a legend with each circuit's current set temperature.

```yaml
type: custom:genesis-wp-heating-curve-card
entities:
  - sensor.stiebel_eltron_wpe_i_07_1_heating_circuit_1_set_temperature
  - sensor.stiebel_eltron_wpe_i_07_1_heating_circuit_2_set_temperature
# title: Heating curves   (optional; defaults to the device name)
```

For a single circuit, use `entity: <set temperature sensor>` instead of `entities`. The card only reads; it cannot change the curves.

## Contributions are welcome!

If you want to contribute, please read the [contribution guidelines](CONTRIBUTING.md).

## Credits

This repository is maintained by [@ulrichwi](https://github.com/ulrichwi) (Ulrich Wirleitner). It is a fork of [CJNE/thermiagenesis](https://github.com/CJNE/thermiagenesis) by [@cjne](https://github.com/cjne).

The async integration was originally developed by [@david-aggeler](https://github.com/david-aggeler) (David Aggeler) in [david-aggeler/genesis-wp-ha](https://github.com/david-aggeler/genesis-wp-ha), and was merged into this repository. It now depends on the [pythermiagenesis17](https://github.com/ulrichwi/pythermiagenesis17) fork of his `genesis-wp` library.

MIT license. The copyright notices of all three authors are kept in [LICENSE](LICENSE).

Upstream was generated from [@oncleben31](https://github.com/oncleben31)'s [Home Assistant Custom Component Cookiecutter](https://github.com/oncleben31/cookiecutter-homeassistant-custom-component) template. The code template was mainly taken from [@Ludeeus](https://github.com/ludeeus)'s [integration_blueprint][integration_blueprint].

---

[integration_blueprint]: https://github.com/custom-components/integration_blueprint
[hacs]: https://hacs.xyz
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[license-shield]: https://img.shields.io/github/license/ulrichwi/thermiagenesis.svg?style=for-the-badge
