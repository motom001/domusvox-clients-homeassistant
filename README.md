# DomusVox for Home Assistant

**Homes speak human.** [DomusVox](https://github.com/motom001/domusvox) is an open-source digital twin of the home. It works out things no hub knows by itself: whether something is still open before you leave, which maintenance is due, whether a cable is too thin for its circuit. This integration brings these results into Home Assistant, so you can see them without a hallway tablet and use them in automations.

Only DomusVox's own results come in. A window sensor DomusVox reads from Home Assistant stays Home Assistant's; DomusVox never sends it back as a second sensor (one device, one source).

## What you get

| Entity | Example | Kind |
| --- | --- | --- |
| House status | `ok`, `attention` | sensor (enum) |
| Something open | on, off | binary sensor (opening) |
| Open and tilted windows, open doors and gates, lights on, unreachable devices | `2` | sensor, with history |
| Open and lights on per room | `1`, with the ids of the open devices as attributes | sensor on the room's device |
| Maintenance per entry: status, next date | `due`, `2027-03-01` | sensor (enum, date) |
| Maintenance due | `1` | sensor |
| Per circuit, if shared: voltage drop, cable loss, cable too thin | `2.4 %` | diagnostic, no history |

Each room becomes a device and is suggested for the area with the room's name. Names are in German if Home Assistant speaks German, else in English. What goes out is chosen in DomusVox's Workbench; status and maintenance are on by default.

## Install

1. In HACS, add this repository as a custom repository of type *Integration*, then install **DomusVox**, and restart Home Assistant.
2. In DomusVox, open the **Workbench → Tablets → Share with the smart home**, enter a name (for example "Home Assistant") and choose **Show code**.
3. In Home Assistant, go to **Settings → Devices & services → Add integration → DomusVox**, enter DomusVox's address (for example `http://192.168.1.20:8080`) and the code.

The code works once. Home Assistant gets its own key, as a hallway tablet does; remove it in the Workbench and the key stops working. Home Assistant then asks for a new code.

If DomusVox keeps several homes, enter the id of the one to show; add the integration once per home.

## How it works

Home Assistant pairs once (`POST /api/pair/hub`), reads everything (`GET /api/export`) and keeps the stream `GET /api/export/events` open: DomusVox pushes every change, nothing is polled. If the stream breaks, the entities show as unavailable and the integration tries again after 1 s, then up to every 60 s.

If DomusVox already publishes over MQTT with Home Assistant discovery, use either MQTT or this integration, not both, or every value shows twice.

## Privacy

Home Assistant keeps values for a long time. Open windows and lights show when someone is at home, so think about what you share. Camera pictures, names of people or Wi-Fi clients, notes and documents never leave DomusVox.

## Development

```sh
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-test.txt
ruff check . && pytest
```

Licence: Apache-2.0.
