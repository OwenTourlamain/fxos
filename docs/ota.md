# OTA updates and the boot loader

Every Tiny FX W board checks GitHub for its own file set at boot, downloads only what changed,
and keeps the previous files until the update has proved itself.

## On the board

```
/main.py              import fxboot; fxboot.main()          } the loader: put on once by USB,
/fxboot.py            stage-0: install, rollback, start     } never changed over the air
/config/secrets.py    Wi-Fi, MQTT, OTA_URL (+ OTA_KEY, OTA_TOKEN)   } local, never changed
/config/device.py     BOARD_ID = 1, OTA_CHANNEL = "main"            } over the air
/fxos/                platform code, incl. fxos/ota.py (stage-1)    } updated over the air
/lib/                 third-party libraries                         }
/board/               this diorama: config.py, scenes/, sounds/     }
/.ota/                loader state: state.json, journal.json, stage/, backup/
```

## A boot

1. **Board number:** the six outputs show `BOARD_ID` in binary for 1.5 s. Output 1 is the
   highest bit, so board 1 lights `000001` and board 10 lights `001010` (outputs 1 to 6).
   **Safe mode:** hold Boot during that time (not *while* plugging in: that's the UF2
   bootloader). Nothing starts, the number stays lit, and Thonny gets the REPL.
2. **Recover:** finish an install a power cut interrupted, or finish an interrupted rollback.
   An update on trial that has booted 3 times without the runtime reporting good is rolled back.
3. **Stage-1** (`fxos/ota.py`) joins Wi-Fi (15 s at most), fetches
   `<OTA_URL>/<OTA_CHANNEL>/board-<BOARD_ID>.json`, checks it, downloads changed files into
   `.ota/stage/` (each one checked against its SHA-256), then asks fxboot to install them.
   fxboot moves the old files to `.ota/backup/`, the new ones into place, and reboots.
4. **Runtime:** `from fxos import runtime; runtime.run()`.

## Trial and rollback

A new version is on trial until it has proved two things:

- **the runtime works:** the runtime calls `fxboot.mark_good()` after 60 s of clean running;
- **the new stage-1 can still update:** on a trial boot it fetches and checks the manifest
  (without installing anything). That stops a broken `fxos/ota.py` from being kept, which
  would end updates for good.

It's rolled back (old files restored, version remembered as bad and never fetched again) if:

- the runtime crashes (a crash at import or in the main loop; scene crashes are handled inside),
- stage-1 crashes or can't read the published manifest,
- 3 boots pass without the runtime reporting good (a hang, with the watchdog resetting it).

No Wi-Fi never causes a rollback: the trial just waits until stage-1 can reach the server.
While on trial, no newer update is installed.

## Publishing

Each board is known by its number. `boards.json` in the repo maps numbers to diorama folders,
e.g. `{"1": "sanctum", "2": "bugle"}`, so a folder can be renamed, or a board swapped into
another diorama, by editing that file and nothing on the board. Numbers run from 1 to 63.

`tools/fxos_build.py` writes one manifest per number, `board-<n>.json`:

| Repo | Board |
|---|---|
| `fxos/**` | `fxos/**` |
| `lib/**` | `lib/**` |
| `boards/<board>/**` | `board/**` |

Not shipped: `loader/`, `*.md`, `__pycache__`, dotfiles. The manifest's version is a hash of
the board's file list, so pushing a change to one diorama's scenes only updates that diorama.

The GitHub Action (`.github/workflows/ota.yml`) runs it on every push and commits the
manifests to the `ota` branch as `<branch>/board-<n>.json`, each pointing at the exact commit's
files. So:

- **Roll out:** push to `main`. Every board on channel `main` updates at its next boot.
- **Try on one diorama first:** push to a branch, e.g. `test`, and set that board's
  `OTA_CHANNEL = "test"` in `config/device.py`.
- **Update now:** press the board's Restart button in HA (or power-cycle it).
- **Develop without GitHub:** `python tools/fxos_build.py --base http://<pc-ip>:8000/ --out dist/main`
  then `python -m http.server 8000` in the repo, and `OTA_URL = "http://<pc-ip>:8000/dist"`.

## Security

The board can't check TLS certificates (it has no CA store), so the manifest's SHA-256 hashes
are only as trustworthy as the manifest. Set a shared key to close that gap: the
`FXOS_OTA_KEY` repo secret signs manifests (HMAC-SHA256, `<board>.json.sig`), and boards with
the same `OTA_KEY` in `config/secrets.py` refuse anything unsigned or wrongly signed.
A private repo also needs `OTA_TOKEN` (a fine-grained, read-only token) on each board.

## Setting up a new board

The **base image** is the handful of files a board needs before OTA can fetch the rest:
`main.py`, `fxboot.py`, `fxos/__init__.py`, `fxos/ota.py` and `config/` (templates for
`device.py` and `secrets.py`, with `OTA_URL` already pointing at this repo). Every published
GitHub release has it attached as `fxos-base.zip`, laid out exactly like the board, plus
`install.py`. The latest is always at
`https://github.com/OwenTourlamain/fxos/releases/latest/download/fxos-base.zip`.

Add the board's number to `boards.json` in the repo and push. Then either:

**One command (recommended).** Download `install.py` from the
[latest release](https://github.com/OwenTourlamain/fxos/releases/latest): it's the only file
you need, plus Python 3. Close Thonny, plug the board in by USB, and run:

    py install.py

It does the rest, asking only for what it can't know:

1. installs mpremote (which talks to the board over USB) if it's missing;
2. moves the board's `main.py` aside and restarts it, so nothing (FXOS included) runs while it
   works, and puts it back if you stop part-way. No safe mode needed;
3. checks the firmware. FXOS needs Pimoroni's Tiny FX W firmware v1.2 or later, for picofx 1.2,
   `tiny_fx` and `timing`. (`umqtt.simple`, which that firmware no longer includes, comes with
   FXOS in `lib/umqtt/`.) Older firmware (e.g. Oct 2024's v1.23.0 build)
   lacks them: the runtime can't start and the first update is rolled back. If it's missing
   or too old, it offers to flash the latest
   `tiny_fx_w-v<version>-pimoroni-micropython-with-libs-and-examples.uf2` from
   [pimoroni/picofx](https://github.com/pimoroni/picofx/releases): it puts the board in its
   bootloader, copies the .uf2 onto the RPI-RP2 drive and waits for it to restart. If the board
   doesn't switch by itself, it asks you to unplug it, hold Boot and plug it back in. A board
   that's already in its bootloader (no MicroPython at all) is flashed the same way. Flashing
   can wipe the board, so it reads the board's settings first and puts them back;
4. downloads the latest base image;
5. asks for the board number and update channel (or offers to keep the board's), and Wi-Fi and
   MQTT (or offers to keep the board's);
6. copies it all on, `main.py` last, and restarts the board.

Options: `--port COM5` if several boards are plugged in, `--flash` to reflash even new-enough
firmware, `--firmware file.uf2` to flash a file you have, `--drive E:\` if the RPI-RP2 drive
isn't found, and a base image zip as the argument to use it instead of the latest release.

To skip retyping Wi-Fi and MQTT, put a secrets file next to `install.py`, named
`fxos-secrets.py` (or `secrets.py`), with the same lines as `config/secrets.py`
(`WIFI_SSID = "..."` and so on). Its values become the defaults, so Enter accepts each one.
`--secrets file.py` picks a different file. With no such file, once you've typed your own
values it offers to save them as `fxos-secrets.py` for the next board. That file has
passwords in it: it's in `.gitignore`, so keep it out of the repo.

**By hand, with Thonny.** Flash the firmware above yourself (hold Boot while plugging in,
copy the .uf2 onto the RPI-RP2 drive), then unzip `fxos-base.zip`, edit `config/device.py` (`BOARD_ID`) and
`config/secrets.py` (Wi-Fi, MQTT) on your PC, then upload the whole folder's contents to `/`
on the board (in Thonny's Files pane, select them all, right-click, Upload to /).
Re-uploading the zip's `config/` over a set-up board would replace its settings, so skip that
folder when you only want to update the loader.

Power it on. It shows its number, downloads the rest from GitHub, reboots and starts.

**Making a release:** on GitHub, Releases > Draft a new release, choose a new tag (e.g.
`v1.0`), Publish. The `Base image` Action (`.github/workflows/release.yml`) builds the zip
and attaches it within a minute or so. Only needed when `loader/` or `fxos/ota.py` changes
much: boards update `fxos/ota.py` over the air anyway, so an older base image still works.
To build one locally: `python tools/fxos_base.py --out dist`.

Files already on a board that match the manifest are kept, not downloaded again, so the
Sanctum's current hand-copied files are adopted rather than re-fetched.

## Tests

`python3 tests/test_ota.py` runs the loader in the MicroPython unix port against a local
HTTP server: update, adoption of hand-copied files, rollback on runtime crash, broken
stage-1, silent runtime, a power cut at every step of install and rollback, no Wi-Fi on
trial, tampered files, protected paths, signatures, and files OTA doesn't manage.
