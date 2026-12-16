"""
fxos.ota - stage-1: check for an update and download it. Updated over the air itself.

fxboot (stage-0) calls run(boot) once per boot, before the runtime starts. It returns one of:
  "updated"            new files are in place; fxboot reboots into them (on trial)
  "ok"                 already up to date
  "proven"             (on trial) this stage-1 fetched and checked the manifest, so it can
                       still update; nothing is installed while on trial
  "off"                OTA_URL or BOARD_ID isn't set
  "no-network: ..."    no Wi-Fi or the server didn't answer; nothing changed
  "error: <what>"      bad manifest or download; nothing changed
On trial, a bad manifest or any bug raises instead, and fxboot rolls the update back.

Settings (local to the board, never sent by OTA):
  config/secrets.py  OTA_URL = "https://raw.githubusercontent.com/<you>/fxos/ota"
                     OTA_KEY = "..."      optional: manifests must carry a matching HMAC
                     OTA_TOKEN = "..."    optional: GitHub token, for a private repo
  config/device.py   BOARD_ID = 1         this board's number; boards.json in the repo maps
                                          it to a diorama folder (boards/<name>/)
                     OTA_CHANNEL = "main" optional: which branch's build to follow

The manifest is <OTA_URL>/<OTA_CHANNEL>/board-<BOARD_ID>.json, written by tools/fxos_build.py:
  {"format": 1, "board": 1, "name": "sanctum", "version": "...", "source": "...",
   "base": "https://raw.githubusercontent.com/<you>/fxos/<commit>/",
   "files": {"fxos/stage.py": {"sha256": "...", "size": 1234, "src": "fxos/stage.py"}, ...}}
"""

import binascii
import hashlib
import json
import os
import socket
import time

FORMAT = 1
CHUNK = 1024
TIMEOUT = 10                # seconds, for each network step
WIFI_WAIT = 15              # seconds to wait for Wi-Fi at boot
MANIFEST_MAX = 32 * 1024
SPARE_BYTES = 16 * 1024     # keep this much flash free after downloading


class OtaError(Exception):
    pass


# ---- settings ----------------------------------------------------------------
def _settings():
    out = {}
    for name in ("secrets", "device"):
        try:
            module = __import__("config." + name, None, None, [name])
        except ImportError:
            continue
        for key in ("WIFI_SSID", "WIFI_PASSWORD", "OTA_URL", "OTA_KEY", "OTA_TOKEN",
                    "BOARD_ID", "OTA_CHANNEL"):
            if hasattr(module, key):
                out[key] = getattr(module, key)
    return out


# ---- Wi-Fi ---------------------------------------------------------------------
def _wifi(ssid, password):
    try:
        import network
    except ImportError:
        return True                 # not a Pico (tests): assume the host is online
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if wlan.isconnected():
        return True
    if not ssid:
        return False
    wlan.connect(ssid, password)
    end = time.ticks_add(time.ticks_ms(), WIFI_WAIT * 1000)
    while time.ticks_diff(end, time.ticks_ms()) > 0:
        if wlan.isconnected():
            return True
        time.sleep_ms(200)
    return False


# ---- HTTP(S) -------------------------------------------------------------------
def _split(url):
    scheme, rest = url.split("://", 1)
    if scheme not in ("http", "https"):
        raise OtaError("unsupported URL " + url)
    host, _, path = rest.partition("/")
    port = 443 if scheme == "https" else 80
    if ":" in host:
        host, port = host.split(":")
        port = int(port)
    return scheme, host, port, "/" + path


def _wrap(sock, host):
    import ssl
    if hasattr(ssl, "SSLContext"):
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.verify_mode = ssl.CERT_NONE     # no CA store on the board: the manifest's hashes
        return ctx.wrap_socket(sock, server_hostname=host)     # (and OTA_KEY) carry the trust
    return ssl.wrap_socket(sock, server_hostname=host)


class _Chunked:
    """Reads a chunked HTTP body as a plain stream."""

    def __init__(self, sock):
        self.sock = sock
        self.left = 0
        self.done = False

    def read(self, n):
        if self.done:
            return b""
        if self.left == 0:
            size = int(self.sock.readline().split(b";")[0].strip() or b"0", 16)
            if size == 0:
                self.done = True
                return b""
            self.left = size
        data = self.sock.read(min(n, self.left))
        if not data:
            raise OSError("cut short")
        self.left -= len(data)
        if self.left == 0:
            self.sock.readline()        # the CRLF after each chunk
        return data

    def close(self):
        self.sock.close()


def _get(url, token_host=None, token=None, redirects=4):
    """Open url; returns (stream, length or None) where stream has read(n) and close()."""
    for _ in range(redirects + 1):
        scheme, host, port, path = _split(url)
        addr = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)[0][-1]
        sock = socket.socket()
        sock.settimeout(TIMEOUT)
        try:
            sock.connect(addr)
            if scheme == "https":
                sock = _wrap(sock, host)
            head = ("GET {} HTTP/1.1\r\nHost: {}\r\nUser-Agent: fxos-ota\r\nConnection: close\r\n"
                    "Accept-Encoding: identity\r\n").format(path, host)
            if token and host == token_host:
                head += "Authorization: token {}\r\n".format(token)
            sock.write((head + "\r\n").encode())
            status = sock.readline().split(None, 2)
            code = int(status[1]) if len(status) > 1 else 0
            length = None
            location = None
            chunked = False
            while True:
                line = sock.readline()
                if not line or line == b"\r\n":
                    break
                name, _, value = line.decode().partition(":")
                name = name.strip().lower()
                if name == "content-length":
                    length = int(value.strip())
                elif name == "location":
                    location = value.strip()
                elif name == "transfer-encoding" and "chunked" in value.lower():
                    chunked = True
        except Exception:
            sock.close()
            raise
        if code in (301, 302, 303, 307, 308) and location:
            sock.close()
            if location.startswith("/"):
                location = "{}://{}:{}{}".format(scheme, host, port, location)
            url = location
            continue
        if code != 200:
            sock.close()
            raise OSError("HTTP {} for {}".format(code, url))
        if chunked:
            return _Chunked(sock), None
        return sock, length
    raise OSError("too many redirects for " + url)


def _fetch_bytes(url, limit, cfg):
    sock, length = _get(url, _token_host(cfg), cfg.get("OTA_TOKEN"))
    try:
        if length is not None and length > limit:
            raise OtaError("too big: " + url)
        data = b""
        while True:
            chunk = sock.read(CHUNK)
            if not chunk:
                break
            data += chunk
            if len(data) > limit:
                raise OtaError("too big: " + url)
        if length is not None and len(data) != length:
            raise OSError("cut short: " + url)
        return data
    finally:
        sock.close()


def _token_host(cfg):
    return _split(cfg["OTA_URL"])[1] if cfg.get("OTA_URL") else None


def _download(url, dest, sha, size, cfg, boot):
    """Stream url into dest, checking the size and SHA-256 as it goes."""
    boot.makedirs(boot._parent(dest))
    sock, length = _get(url, _token_host(cfg), cfg.get("OTA_TOKEN"))
    h = hashlib.sha256()
    got = 0
    try:
        with open(dest, "wb") as f:
            while True:
                chunk = sock.read(CHUNK)
                if not chunk:
                    break
                got += len(chunk)
                if got > size:
                    raise OtaError("bigger than the manifest says: " + url)
                h.update(chunk)
                f.write(chunk)
    finally:
        sock.close()
    if got != size or _hex(h.digest()) != sha:
        os.remove(dest)
        raise OtaError("hash mismatch: " + url)


# ---- hashing -------------------------------------------------------------------
def _hex(digest):
    return binascii.hexlify(digest).decode()


def hash_file(path):
    h = hashlib.sha256()
    buf = bytearray(CHUNK)
    with open(path, "rb") as f:
        while True:
            n = f.readinto(buf)
            if not n:
                break
            h.update(buf[:n] if n < CHUNK else buf)
    return _hex(h.digest())


def hmac_sha256(key, msg):
    if isinstance(key, str):
        key = key.encode()
    if len(key) > 64:
        key = hashlib.sha256(key).digest()
    key = key + bytes(64 - len(key))
    inner = hashlib.sha256(bytes(b ^ 0x36 for b in key))
    inner.update(msg)
    outer = hashlib.sha256(bytes(b ^ 0x5C for b in key))
    outer.update(inner.digest())
    return _hex(outer.digest())


def _free_bytes():
    try:
        st = os.statvfs("/" if _on_board() else ".")
        return st[0] * st[3]
    except (OSError, AttributeError):
        return None


def _on_board():
    import sys
    return sys.platform == "rp2"


# ---- the check -----------------------------------------------------------------
def manifest_url(cfg):
    return "{}/{}/board-{}.json".format(cfg["OTA_URL"].rstrip("/"), cfg.get("OTA_CHANNEL") or "main",
                                        cfg["BOARD_ID"])


def load_manifest(raw, board):
    try:
        m = json.loads(raw)
    except ValueError:
        raise OtaError("manifest isn't JSON")
    if not isinstance(m, dict) or m.get("format") != FORMAT:
        raise OtaError("manifest format isn't {}".format(FORMAT))
    if m.get("board") != board:
        raise OtaError("manifest is for board {}, this is board {}".format(m.get("board"), board))
    if not isinstance(m.get("version"), str) or not isinstance(m.get("files"), dict) \
            or not isinstance(m.get("base"), str):
        raise OtaError("manifest is missing version, base or files")
    for path, info in m["files"].items():
        if not isinstance(info, dict) or not isinstance(info.get("sha256"), str) \
                or len(info["sha256"]) != 64 or not isinstance(info.get("size"), int) \
                or not isinstance(info.get("src"), str):
            raise OtaError("bad manifest entry for " + str(path))
    return m


def check(boot, cfg):
    s = boot.state()
    trial = s["trial"] is not None
    url = manifest_url(cfg)
    raw = _fetch_bytes(url, MANIFEST_MAX, cfg)
    if cfg.get("OTA_KEY"):
        sig = _fetch_bytes(url + ".sig", 256, cfg).decode().strip()
        if sig != hmac_sha256(cfg["OTA_KEY"], raw):
            raise OtaError("manifest signature doesn't match OTA_KEY")
    m = load_manifest(raw, cfg["BOARD_ID"])
    del raw
    for path in m["files"]:
        if not boot.safe_path(path):
            raise OtaError("manifest may not write " + path)
    if trial:
        return "proven"
    version = m["version"]
    if version == s["version"]:
        return "ok"
    if version in s["bad"]:
        return "ok (skipping {}: it was rolled back)".format(version)

    files = {}
    fetch = []
    for path, info in m["files"].items():
        files[path] = info["sha256"]
        if s["files"].get(path) == info["sha256"] and boot.exists(path):
            continue
        if path not in s["files"] and boot.exists(path) and hash_file(path) == info["sha256"]:
            continue                # already here (put there by hand): adopt it
        fetch.append(path)
    remove = [p for p in s["files"] if p not in files]

    if not fetch and not remove:
        boot.adopt(version, files)
        return "ok"

    need = sum(m["files"][p]["size"] for p in fetch) + SPARE_BYTES
    free = _free_bytes()
    if free is not None and free < need:
        raise OtaError("not enough flash: need {} bytes, {} free".format(need, free))

    print("ota: {} -> {}: {} to fetch, {} to remove".format(s["version"], version, len(fetch), len(remove)))
    boot.rmtree(boot.STAGE)
    try:
        for path in fetch:
            info = m["files"][path]
            print("ota: fetching", path)
            _download(m["base"] + info["src"], boot.STAGE + path, info["sha256"], info["size"], cfg, boot)
    except Exception:
        boot.rmtree(boot.STAGE)
        raise
    boot.commit(version, files, fetch, remove)
    return "updated"


def run(boot):
    cfg = _settings()
    trial = boot.state()["trial"] is not None
    if not cfg.get("OTA_URL") or not cfg.get("BOARD_ID"):
        return "proven" if trial else "off"
    if not _wifi(cfg.get("WIFI_SSID"), cfg.get("WIFI_PASSWORD")):
        return "no-network: no Wi-Fi"
    try:
        return check(boot, cfg)
    except OSError as e:
        # The network or the server: never the update's fault, so never a rollback
        return "no-network: {}".format(e)
    except OtaError as e:
        if trial:
            raise           # this stage-1 can't read what's published: let fxboot roll it back
        return "error: {}".format(e)
