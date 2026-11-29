"""Download each player's skin once a day and save it next to the page, so the page can show their head.

Visitors' browsers only ever load skins/<uuid>.png from this site, never from Mojang or a head service.
Players are looked up by UUID, so heads stay right after a name change. Only real (online-mode) accounts
have skins; offline-mode players and anyone the lookup fails for get the page's default head.
"""
import base64
import json
import os
import re
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

PROFILE_URL = "https://sessionserver.mojang.com/session/minecraft/profile/"
SKIN_HOSTS = ("http://textures.minecraft.net/", "https://textures.minecraft.net/")  # Mojang hands out http:// links
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
MAX_SKIN_BYTES = 100 * 1024  # real skins are a few KB
REFRESH = 24 * 3600  # re-download a skin once a day, so changed skins show up
RETRY = 6 * 3600  # after a failed or empty lookup, wait this long before asking again
UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")


def fetch_skin(uuid, opener=urllib.request.urlopen, timeout=5):
    """The player's skin PNG bytes, or None if they have no custom skin or aren't a real account.
    Raises OSError/ValueError when Mojang can't be reached or answers nonsense."""
    if uuid[14] != "4":  # online-mode accounts have version-4 UUIDs; offline-mode ones (version 3) have no skin
        return None
    with opener(PROFILE_URL + uuid.replace("-", ""), timeout=timeout) as r:
        body = r.read(64 * 1024)
    if not body:  # 204 No Content: no such account
        return None
    profile = json.loads(body.decode("utf-8"))
    textures = next((p["value"] for p in profile.get("properties", []) if p.get("name") == "textures"), None)
    if textures is None:
        return None
    url = json.loads(base64.b64decode(textures)).get("textures", {}).get("SKIN", {}).get("url")
    if not url:  # default skin, nothing custom to download
        return None
    if not url.startswith(SKIN_HOSTS):
        raise ValueError("skin link not on textures.minecraft.net: {}".format(url))
    with opener("https://" + url.split("://", 1)[1], timeout=timeout) as r:
        data = r.read(MAX_SKIN_BYTES + 1)
    if len(data) > MAX_SKIN_BYTES or not data.startswith(PNG_MAGIC):
        raise ValueError("not a skin PNG")
    return data


def update_skins(out_dir, players, fetch=fetch_skin, now=None):
    """Download missing or day-old skins into <out_dir>/skins/. Return the UUIDs that have a skin file.
    A failed download keeps the old file; failed or empty lookups are remembered so Mojang isn't asked every minute."""
    now = time.time() if now is None else now
    folder = Path(out_dir) / "skins"
    folder.mkdir(parents=True, exist_ok=True)
    checked_path = folder / "checked.json"
    try:
        checked = json.loads(checked_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        checked = {}
    for p in players:
        uuid = p["uuid"]
        if not UUID.match(uuid):
            continue
        path = folder / (uuid + ".png")
        if path.exists() and now - path.stat().st_mtime < REFRESH:
            continue
        if uuid in checked and now - checked[uuid] < RETRY:
            continue
        try:
            data = fetch(uuid)
        except (OSError, ValueError, KeyError, TypeError) as e:
            print("warning: no skin for {} ({})".format(p["name"], e), file=sys.stderr)
            data = None
        if data:
            _write(path, data)
            checked.pop(uuid, None)
        else:
            checked[uuid] = now
    _write(checked_path, json.dumps(checked).encode())
    return existing_skins(out_dir, players)


def existing_skins(out_dir, players):
    """UUIDs that already have a skin file, without downloading anything."""
    folder = Path(out_dir) / "skins"
    return {p["uuid"] for p in players if UUID.match(p["uuid"]) and (folder / (p["uuid"] + ".png")).exists()}


def _write(path, data):
    """Temp file + rename in the same folder, so the web server never serves half a file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".skin-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise
