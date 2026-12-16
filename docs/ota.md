# OTA updates and the boot loader

Every Tiny FX W board checks GitHub for its own file set at boot, downloads only what changed,
and keeps the previous files until the update has proved itself.

## On the board

```
/main.py              import fxboot; fxboot.main()          } the loader: put on once by USB,
/fxboot.py            stage-0: install, rollback, start     } never changed over the air
/config/secrets.py    Wi-Fi, MQTT, OTA_URL (+ OTA_KEY, OTA_TOKEN)   } local, never changed
/config/device.py     BOARD = "sanctum", OTA_CHANNEL = "main"       } over the air
/fxos/                platform code, incl. fxos/ota.py (stage-1)    } updated over the air
/lib/                 third-party libraries                         }
/board/               this diorama: config.py, scenes/, sounds/     }
/.ota/                loader state: state.json, journal.json, stage/, backup/
```

## A boot

1. **Safe mode:** hold Boot in the first 1.5 s after power-up (not *while* plugging in: that's
   the UF2 bootloader). Nothing starts and Thonny gets the REPL. Ctrl+C in Thonny works too.
2. **Recover:** finish an install a power cut interrupted, or finish an interrupted rollback.
   An update on trial that has booted 3 times without the runtime reporting good is rolled back.
3. **Stage-1** (`fxos/ota.py`) joins Wi-Fi (15 s at most), fetches
   `<OTA_URL>/<OTA_CHANNEL>/<BOARD>.json`, checks it, downloads changed files into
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

`tools/fxos_build.py` writes one manifest per folder in `boards/`:

| Repo | Board |
|---|---|
| `fxos/**` | `fxos/**` |
| `lib/**` | `lib/**` |
| `boards/<board>/**` | `board/**` |

Not shipped: `loader/`, `*.md`, `__pycache__`, dotfiles. The manifest's version is a hash of
the board's file list, so pushing a change to one diorama's scenes only updates that diorama.

The GitHub Action (`.github/workflows/ota.yml`) runs it on every push and commits the
manifests to the `ota` branch as `<branch>/<board>.json`, each pointing at the exact commit's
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

## First install (once per board, by USB with Thonny)

1. Copy `loader/main.py`, `loader/fxboot.py` to `/`.
2. Make `/config/device.py` (from `loader/config/device.py`) and `/config/secrets.py`
   (from `loader/config/secrets.example.py`).
3. Either copy `fxos/`, `lib/` and `boards/<board>/` (as `/board/`) too, or leave them off:
   with only the loader there, the first boot has no stage-1, so copy at least `fxos/ota.py`
   and `fxos/__init__.py` and the board downloads the rest itself.
   Files already on the board that match the manifest are kept, not downloaded again.

## Tests

`python3 tests/test_ota.py` runs the loader in the MicroPython unix port against a local
HTTP server: update, adoption of hand-copied files, rollback on runtime crash, broken
stage-1, silent runtime, a power cut at every step of install and rollback, no Wi-Fi on
trial, tampered files, protected paths, signatures, and files OTA doesn't manage.
