# Genesis WP (Stiebel WPE-I fork)

<!-- ha-marketplace:exclude-start -->
[![License][license-shield]](LICENSE)
[![hacs][hacsbadge]][hacs]
<!-- ha-marketplace:exclude-end -->

A custom component for [Home Assistant](https://home-assistant.io/), domain `genesis_wp`, for heat pumps built on the Thermia Genesis controller platform. They are reached over Modbus TCP. The first target is the Stiebel Eltron WPE-I 07.1 Plus, which has an internal WPM-G controller.

> **This is the `ulrichwi/genesis-wp-ha` fork. Almost all of this integration is the work of [@david-aggeler](https://github.com/david-aggeler) (David Aggeler), [david-aggeler/genesis-wp-ha](https://github.com/david-aggeler/genesis-wp-ha) v0.4.2, which in turn builds on [CJNE/thermiagenesis](https://github.com/CJNE/thermiagenesis) by [@cjne](https://github.com/cjne).** This fork adds the explicit write opt-in with the Stiebel Eltron WPE-I setting limits, Marketplace metadata and icons, and it depends on the [ulrichwi/genesis-wp](https://github.com/ulrichwi/genesis-wp) fork of David's `genesis-wp` library.
>
> It uses the same domain `genesis_wp` as David's integration, so only one of the two can be installed at a time; installing one replaces the other. It can be installed alongside the upstream `thermiagenesis` integration. Not affiliated with or endorsed by Stiebel Eltron or Thermia; product names only describe compatibility.

> **Status: tested against the emulator and on a real Stiebel Eltron WPE-I 07.1 Plus (reads and writes).** The integration is read-only by default. Up to two writable `climate` entities (room set point; hot water start and stop) are available only after the explicit write opt-in (see *Changing settings*).

<!-- ha-marketplace:exclude-start -->
## Installation

Home Assistant 2026.11 and later (built-in Marketplace):

[Open this repository in the Home Assistant Marketplace](https://my.home-assistant.io/redirect/marketplace_repository/?owner=ulrichwi&repository=genesis-wp-ha&category=integration)

1. Use the link above. The Marketplace does not accept a plain GitHub URL as a custom repository, and its search may only show David's integration of the same name; the link opens this fork directly.
2. Install **Genesis WP (Stiebel WPE-I fork)** and restart Home Assistant. Home Assistant installs the pinned `genesis-wp` library itself.
3. Go to *Settings → Devices & services → Add integration* and search for **Genesis WP**.

Older Home Assistant with HACS: [![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ulrichwi&repository=genesis-wp-ha&category=integration), or add `https://github.com/ulrichwi/genesis-wp-ha` as a custom repository of type *Integration*.

Updates appear under *Settings → Updates*; no uninstall is needed. The catalog is checked periodically; to install a release right away, open the repository in the Marketplace (or HACS) and choose *Redownload* or another version. Restart Home Assistant afterwards.

Manual install: copy `custom_components/genesis_wp/` into your Home Assistant `custom_components/` folder and restart.
<!-- ha-marketplace:exclude-end -->

## Configuration is done in the UI

*Settings → Devices & services → Add integration → Genesis WP* asks what to add:

- **Real heat pump**: enter the host name or IP address and pick the model. The Modbus TCP port (default 502) sits under *Advanced*. By default the integration only reads; it never writes to the heat pump (see *Changing settings* below for the opt-in).
- **Emulated heat pump**: pick a firmware profile recorded from a real unit. The integration runs [genesis-wp-emulator](https://github.com/ulrichwi/genesis-wp) inside Home Assistant on `127.0.0.1` with a free port and simulated drift. It never reaches a real device. A second step offers the plant's modules (hot water, pool, cooling, second heating circuit and others) as switches, starting from what the recording contains; the library decides which modules can be switched. Entities follow the chosen modules. To change them later, remove the entry and add it again. The device is named "… (emulated)" and can sit next to a real one. Removing or reloading the entry stops the emulator.

Both kinds of entry have **Configure** (the options): one choice per module of the model. *Automatic* follows what the heat pump reports, and a module reported absent gets no entities. *Installed* keeps the entities of a fitted module the heat pump reports absent. A module that is fitted but switched off, such as passive cooling in winter, already keeps its entities on Automatic. *Not installed* hides a module the heat pump does not have. Saving reloads the entry.

The heat pump's entities sit on child devices of the heat pump, one per plant section: heating system, additional heating circuits, buffer tank, hot water, cooling, pool, internal heat pump, refrigerant safety module, electric meter and energy, controller. A section without entities gets no child device. Alarms and read-only settings appear under *Diagnostic*.

An emulator on another machine also works: run `genesis-wp-emulator --host 0.0.0.0 --port 5020 --dynamics` there (from the genesis-wp library's `emulator` extra), then add a **Real heat pump** with that host and port 5020.

## Changing settings (opt-in, off by default)

The integration is read-only until you switch on *Configure → Allow changing controller settings*. A second step lets you select which settings to change. They appear as thermostat (`climate`) entities: the room set point with a fixed heating mode, and *Start and stop temperature* on the hot water device with a two-handle range control. Both are regular entities (no *Configuration* category), so they show on the device page and can be added to dashboards; in the Genesis WP panel the changeable values sit in the section's head card with a pencil icon and open the thermostat. Unselected settings stay read-only; switching the global option off removes all write entities and makes the integration read-only again. Use Home Assistant's standard `climate.set_temperature` service (`temperature`, or `target_temp_low` and `target_temp_high` together for hot water); there are no integration-specific write services or other writable entities.

| Setting | Range | Step |
|---|---|---|
| Room set point (heating circuit 1; fixed heat mode) | 10.0 to 30.0 °C | 0.5 K |
| Hot water start temperature (low handle) | 25.0 °C up to 5 K below the stop temperature | 0.5 K |
| Hot water stop temperature (high handle) | 5 K above the start temperature (at least 30.0 °C) up to 65.0 °C | 0.5 K |

- The room thermostat shows the room temperature of an optional temperature sensor chosen in the same step (for example an averaged room sensor); without one it shows the heat pump's room sensor if fitted. The hot water thermostat shows the weighted hot water temperature.

- The ranges are those of the manufacturer's app. A value outside them, or one that breaks the 5 K rule, is refused before anything is sent. When both hot water values change, the integration writes them in an order that keeps the 5 K rule at every step.
- A change writes only the values that changed, reads each register back, and keeps the old state if the heat pump did not take the value. A refused change sets the control back to the heat pump's value.
- At most one write per setting per second and at most 100 writes in total in 24 hours are sent, to protect the controller's non-volatile memory; further changes are refused with a message and the control returns to the heat pump's value.
- The controller may ignore the hot water values unless its hot water mode is *Normal*; the integration cannot read that mode.
- The hot water thermostat exists only if the hot water module is present.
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

## Modbus interface documentation

The register map lives in the [genesis-wp](https://github.com/ulrichwi/genesis-wp) library. It follows the manufacturers' Modbus TCP descriptions:

- Thermia, Genesis platform V10: [Modbus protocol for Genesis platform 10 (PDF)](https://www.tcmadmin.thermia.se/docroot/dokumentbank/Modbus%20protocol%20for%20Genesis%20platform%2010.pdf)
- Thermia, Genesis platform V17.1: [Modbus protocol for Genesis platform 17.1 Calibra (PDF)](https://www.geotherma.be/wp-content/uploads/2026/02/Modbus-protocol-for-Genesis-platform-17.1-Calibra.pdf)
- Stiebel Eltron WPE-I 07.1-17.1 Plus: [Modbus WPE-I 07.1-17.1 Plus, German (PDF)](https://www.stiebel-eltron.at/toolbox/content/docs/anleitungen/bedienung/WPE_07.1_17.1_Plus_HW/372257-47978-0071_Modbus_WPE-I_07.1-17.1_Plus_de.pdf)

The documents belong to their manufacturers and are only linked here.

## Contributions are welcome!

If you want to contribute, please read the [contribution guidelines](CONTRIBUTING.md).

## Credits

This repository is maintained by [@ulrichwi](https://github.com/ulrichwi) (Ulrich Wirleitner). It is a fork of [CJNE/thermiagenesis](https://github.com/CJNE/thermiagenesis) by [@cjne](https://github.com/cjne).

The async integration was originally developed by [@david-aggeler](https://github.com/david-aggeler) (David Aggeler) in [david-aggeler/genesis-wp-ha](https://github.com/david-aggeler/genesis-wp-ha), and was merged into this repository. It now depends on the [ulrichwi/genesis-wp](https://github.com/ulrichwi/genesis-wp) fork (formerly `ulrichwi/pythermiagenesis17`) of his `genesis-wp` library.

MIT license. The copyright notices of all three authors are kept in [LICENSE](LICENSE).

Upstream was generated from [@oncleben31](https://github.com/oncleben31)'s [Home Assistant Custom Component Cookiecutter](https://github.com/oncleben31/cookiecutter-homeassistant-custom-component) template. The code template was mainly taken from [@Ludeeus](https://github.com/ludeeus)'s [integration_blueprint][integration_blueprint].

---

[integration_blueprint]: https://github.com/custom-components/integration_blueprint
[hacs]: https://hacs.xyz
[hacsbadge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[license-shield]: https://img.shields.io/github/license/ulrichwi/genesis-wp-ha.svg?style=for-the-badge
