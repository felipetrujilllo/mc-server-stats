"""Tests for mcstats.skins: looking up skins by UUID and keeping a daily copy next to the page. No real network."""
import base64
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from mcstats.page import head, render_page, render_player_page
from mcstats.skins import MAX_SKIN_BYTES, PNG_MAGIC, existing_skins, fetch_skin, update_skins

ONLINE = "3f9c2a71-8d4e-4b6a-9c15-7e2d0b8a4f63"   # version 4: a real (online-mode) account
OFFLINE = "3f9c2a71-8d4e-3b6a-9c15-7e2d0b8a4f63"  # version 3: offline-mode player, no skin
SKIN = PNG_MAGIC + b"fake skin"


def profile(url="http://textures.minecraft.net/texture/abc"):
    textures = {"textures": {"SKIN": {"url": url}} if url else {}}
    value = base64.b64encode(json.dumps(textures).encode()).decode()
    return json.dumps({"id": ONLINE.replace("-", ""), "name": "CraftyOtter",
                       "properties": [{"name": "textures", "value": value}]}).encode()


def opener(responses, calls=None):
    """A stand-in for urlopen: returns the body for each URL (by prefix) and records what was asked."""
    def urlopen(url, timeout=None):
        if calls is not None:
            calls.append(url)
        for prefix, body in responses.items():
            if url.startswith(prefix):
                if isinstance(body, Exception):
                    raise body
                return io.BytesIO(body)
        raise OSError("unexpected URL " + url)
    return urlopen


class FetchSkinTests(unittest.TestCase):
    def test_looks_up_by_uuid_and_downloads_over_https(self):
        calls = []
        data = fetch_skin(ONLINE, opener({"https://sessionserver.mojang.com/": profile(),
                                          "https://textures.minecraft.net/": SKIN}, calls))
        self.assertEqual(data, SKIN)
        self.assertEqual(calls[0], "https://sessionserver.mojang.com/session/minecraft/profile/" + ONLINE.replace("-", ""))
        self.assertEqual(calls[1], "https://textures.minecraft.net/texture/abc")  # http:// link upgraded

    def test_offline_mode_players_are_not_looked_up(self):
        calls = []
        self.assertIsNone(fetch_skin(OFFLINE, opener({}, calls)))
        self.assertEqual(calls, [])

    def test_no_account_or_default_skin_means_none(self):
        self.assertIsNone(fetch_skin(ONLINE, opener({"https://sessionserver": b""})))
        self.assertIsNone(fetch_skin(ONLINE, opener({"https://sessionserver": profile(url=None)})))

    def test_rejects_links_off_mojangs_texture_server(self):
        with self.assertRaises(ValueError):
            fetch_skin(ONLINE, opener({"https://sessionserver": profile("https://evil.example/skin.png")}))

    def test_rejects_files_that_arent_small_pngs(self):
        for body in (b"<html>nope</html>", PNG_MAGIC + b"x" * MAX_SKIN_BYTES):
            with self.assertRaises(ValueError):
                fetch_skin(ONLINE, opener({"https://sessionserver": profile(), "https://textures": body}))


class UpdateSkinsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.out = Path(self.tmp.name)
        self.players = [{"uuid": ONLINE, "name": "CraftyOtter"}]
        self.calls = 0

    def fetch(self, result):
        def f(uuid):
            self.calls += 1
            if isinstance(result, Exception):
                raise result
            return result
        return f

    def test_downloads_once_then_reuses_for_a_day(self):
        self.assertEqual(update_skins(self.out, self.players, self.fetch(SKIN), now=1000), {ONLINE})
        path = self.out / "skins" / (ONLINE + ".png")
        self.assertEqual(path.read_bytes(), SKIN)
        self.assertTrue(os.stat(path).st_mode & 0o004)  # readable by the web server
        os.utime(path, (1000, 1000))
        update_skins(self.out, self.players, self.fetch(SKIN), now=1000 + 3600)
        self.assertEqual(self.calls, 1)
        update_skins(self.out, self.players, self.fetch(SKIN), now=1000 + 25 * 3600)
        self.assertEqual(self.calls, 2)

    def test_failed_download_keeps_the_old_skin_and_waits_before_retrying(self):
        update_skins(self.out, self.players, self.fetch(SKIN), now=1000)
        path = self.out / "skins" / (ONLINE + ".png")
        os.utime(path, (1000, 1000))
        with redirect_stderr(io.StringIO()) as err:
            skins = update_skins(self.out, self.players, self.fetch(OSError("down")), now=1000 + 25 * 3600)
        self.assertIn("no skin for CraftyOtter", err.getvalue())
        self.assertEqual(skins, {ONLINE})
        self.assertEqual(path.read_bytes(), SKIN)
        update_skins(self.out, self.players, self.fetch(OSError("down")), now=1000 + 26 * 3600)
        self.assertEqual(self.calls, 2)  # remembered the failure: no new lookup within 6 hours

    def test_players_without_skins_are_not_asked_about_every_minute(self):
        self.assertEqual(update_skins(self.out, self.players, self.fetch(None), now=1000), set())
        update_skins(self.out, self.players, self.fetch(None), now=1060)
        self.assertEqual(self.calls, 1)
        update_skins(self.out, self.players, self.fetch(None), now=1000 + 7 * 3600)
        self.assertEqual(self.calls, 2)

    def test_odd_uuids_are_never_used_as_file_names(self):
        players = [{"uuid": "../../etc/passwd", "name": "x"}]
        self.assertEqual(update_skins(self.out, players, self.fetch(SKIN), now=1000), set())
        self.assertEqual(self.calls, 0)

    def test_existing_skins_never_downloads(self):
        self.assertEqual(existing_skins(self.out, self.players), set())
        update_skins(self.out, self.players, self.fetch(SKIN), now=1000)
        self.assertEqual(existing_skins(self.out, self.players), {ONLINE})


class HeadsOnPagesTests(unittest.TestCase):
    def setUp(self):
        self.player = {"name": "CraftyOtter", "uuid": ONLINE, "hours": 1.0, "deaths": 0, "mob_kills": 0, "advancements": 0,
                       "distance_blocks": 0, "alive_hours": 0, "kills": {}, "all_stats": {}}

    def test_skin_head_or_default(self):
        self.assertIn("--skin:url(skins/{}.png)".format(ONLINE), head(self.player, {ONLINE}))
        self.assertEqual(head(self.player, set()), '<span class="head"></span>')

    def test_heads_next_to_names_and_big_on_the_player_page(self):
        skin = '<span class="head" style="--skin:url(skins/{}.png)"></span>'.format(ONLINE)
        self.assertIn(skin + "CraftyOtter</a>", render_page([self.player], skins={ONLINE}))
        self.assertIn("<h1>" + skin + "CraftyOtter</h1>", render_player_page(self.player, [self.player], skins={ONLINE}))


if __name__ == "__main__":
    unittest.main()
