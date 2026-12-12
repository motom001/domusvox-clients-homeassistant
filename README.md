# DomusVox for Home Assistant

[Deutsch](README.de.md)

The Home Assistant integration of [DomusVox](https://github.com/motom001/domusvox). It shows what DomusVox works out about the home: the house status, whether something is open, open and tilted windows, open doors and gates, lights on, unreachable devices, maintenance that is due, airing advice and mould risk per room, and the wall tablets. Each room becomes a device in the matching area.

The integration reads only DomusVox's own results. It sends nothing back except three actions you trigger yourself: marking maintenance done, a tablet command, and a tablet's start view.

## Install with HACS

1. In HACS, open the menu (⋮) → **Custom repositories**.
2. Add `https://github.com/motom001/domusvox-clients-homeassistant` with the type **Integration**.
3. Search for **DomusVox** in HACS, download it and restart Home Assistant.

Home Assistant 2025.1 or newer is needed.

## Pair

1. In Home Assistant, **Settings → Devices & services** shows **DomusVox found**. Choose **Add**, then **Submit**.
2. In DomusVox, open the **Workbench → Tablets → Share with the smart home**. Under **Waiting to connect**, choose *Read* or *Read and act* and **Let in**. Home Assistant goes on by itself and gets its own key.

Finding DomusVox needs mDNS: in Docker, DomusVox runs with `network_mode: host`. Otherwise add the integration by hand: enter the address and leave the code empty to be let in the same way, or enter a code from **Show code** in the Workbench (also for an older DomusVox). With several homes on one DomusVox server, also enter the home's id there.

If the hub is removed in the Workbench, Home Assistant asks you to **re-authenticate**: leave the code empty and let it in again, or enter a new code.

### The hub's role

The hub gets a role in the Workbench, like a tablet:

| Role | Allows |
| --- | --- |
| View | reading only |
| Switch | also ticking off maintenance and the tablet buttons |
| Set up | also changing a tablet's start view |

Use **either** this integration **or** DomusVox's MQTT output for Home Assistant, not both, or every value shows twice.

## What you get

The integration keeps one connection to DomusVox open (no polling). While DomusVox cannot be reached, all its entities are unavailable; it tries again after 1 s, waiting up to 60 s between tries. Rooms, maintenance entries and tablets that are added later appear by themselves; those that are removed disappear.

**House** (device "DomusVox &lt;home&gt;")

| Entity | Type |
| --- | --- |
| Status | sensor: ok, attention |
| Something open | binary sensor (opening) |
| Open windows, tilted windows, open doors, open gates, lights on, unreachable devices | sensors with the device ids as attributes |
| Maintenance due, next maintenance | sensors; the next maintenance is a date with the entry's name as an attribute |
| Rooms to air, rooms at risk of mould | sensors with the room ids as attributes |
| House maintenance | to-do list: one item per maintenance entry, with its next date |
| Voltage drop, cable loss, cable too thin per circuit | diagnostic sensors (planning values, only if "Electrical" is shared) |

Ticking an item off the **House maintenance** list tells DomusVox it was done today; DomusVox works out the next date. Items cannot be added, renamed or deleted in Home Assistant.

**Each room** (in the area with the room's name)

| Entity | Type |
| --- | --- |
| Open, lights on | sensors |
| Airing | sensor: not needed, air now, fan running, fan helping |
| Airing advised | binary sensor, on while DomusVox advises airing now |
| Mould risk | sensor: none, watch, risk |

**Each tablet**

| Entity | Type |
| --- | --- |
| Online | binary sensor (connectivity) |
| Battery | sensor in %, if the tablet reports one |
| Start view | select: floor plan, 3D, list |
| Reload, back to start, wake | buttons |

Names of rooms, tablets and maintenance entries follow Home Assistant's language (German or English).

## Privacy

Home Assistant keeps values for a long time. Open windows, lights and airing show when someone is at home, so choose in the Workbench what goes out.

## Development

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements_test.txt ruff
ruff check . && ruff format --check .
pytest
```

Licence: Apache-2.0.
