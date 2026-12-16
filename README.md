# FXOS

A shared platform for Pimoroni Tiny FX W diorama boards (MicroPython), controlled from Home Assistant over MQTT.

| Folder | What | On the board |
|---|---|---|
| `fxos/` | the platform: runtime, main loop, stage, HA adapter, standard scenes | `/fxos/` |
| `boards/<name>/` | one diorama: `config.py`, `scenes/`, `sounds/` | `/board/` |
| `loader/` | boot loader + OTA (`main.py`, `fxboot.py`) | `/` |
| `tools/` | OTA manifest builder, base image builder, `install.py` (set up a new board) | - |
| `sim/` | desktop simulator (real runtime + picofx on a virtual clock) | - |
| `tests/` | `python3 -m pytest tests/` | - |
| `docs/` | design notes ([runtime](docs/runtime.md)) | - |

Local, never in this repo: `/config/secrets.py` (Wi-Fi, MQTT, OTA_URL) and `/config/device.py` (`BOARD_ID = 1`).

Try it without a board:

    python3 sim/simulate.py --board sanctum --until 30 --at "5 mode Battle" --at "12 play convergence"
