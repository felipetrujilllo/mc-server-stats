"""Tests for the leaderboard page (mcstats.page) and the build command, using fake fixtures."""
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mcstats.page import render_page, render_player_page, render_players_page, write_page, xp_bar
from mcstats.stats import load_players

FIXTURES = (Path(__file__).parent / "fixtures").resolve()
REPO = Path(__file__).parent.parent.resolve()
NAMES = ["CraftyOtter", "PixelMoth", "NewbieNova"]


def section(html, title):
    """The HTML of one board, from its <h2> to the end of its <section>."""
    match = re.search(r"<h2>{}</h2>(.*?)</section>".format(re.escape(title)), html, re.S)
    assert match, title
    return match.group(1)


def name_order(html):
    return sorted((n for n in NAMES if n in html), key=html.index)


def untag(html):
    return re.sub(r"<[^>]+>", "", html)


def rows(html):
    return [[untag(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", r)] for r in re.findall(r"<tr>(.*?)</tr>", html)][1:]


def crowned(html):
    return [untag(c) for c in re.findall(r'<td class="top">(.*?)</td>', html)]


class ServeCommandTests(unittest.TestCase):
    def test_serve_builds_fresh_page_on_each_load(self):
        import socket, time, urllib.request
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.Popen(
                [sys.executable, "-m", "mcstats", "serve", "--out", tmp, "--port", str(port)],
                cwd=REPO, env=dict(os.environ, MC_SERVER_DIR=str(FIXTURES)),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.addCleanup(proc.wait)
            self.addCleanup(proc.terminate)
            url = "http://127.0.0.1:{}/".format(port)
            for _ in range(50):
                try:
                    body = urllib.request.urlopen(url, timeout=2).read().decode()
                    break
                except OSError:
                    time.sleep(0.1)
            else:
                self.fail("serve never answered")
            for name in NAMES:  # the folder started empty, so the GET itself built the page
                self.assertIn(name, body)
            (Path(tmp) / "index.html").write_text("stale")
            self.assertIn("CraftyOtter", urllib.request.urlopen(url, timeout=2).read().decode())


class BuildCommandTests(unittest.TestCase):
    def run_build(self, env, out):
        return subprocess.run([sys.executable, "-m", "mcstats", "build", "--out", out],
                              cwd=REPO, env=env, capture_output=True, text=True)

    def test_build_writes_index_html_with_all_players(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_build(dict(os.environ, MC_SERVER_DIR=str(FIXTURES)), tmp)
            self.assertEqual(result.returncode, 0, result.stderr)
            html = (Path(tmp) / "index.html").read_text(encoding="utf-8")
        for name in NAMES:
            self.assertIn(name, html)

    def test_build_writes_one_page_per_player(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_build(dict(os.environ, MC_SERVER_DIR=str(FIXTURES)), tmp)
            self.assertEqual(result.returncode, 0, result.stderr)
            pages = sorted(p.name for p in (Path(tmp) / "players").iterdir())
            otter = (Path(tmp) / "players" / "3f9c2a71-8d4e-4b6a-9c15-7e2d0b8a4f63.html").read_text(encoding="utf-8")
        self.assertEqual(len(pages), 3)
        self.assertIn("CraftyOtter</h1>", otter)

    def test_build_without_mc_server_dir_fails_with_message(self):
        env = {k: v for k, v in os.environ.items() if k != "MC_SERVER_DIR"}
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_build(env, tmp)
            self.assertFalse((Path(tmp) / "index.html").exists())
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("MC_SERVER_DIR", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_build_with_wrong_folder_fails_with_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_build(dict(os.environ, MC_SERVER_DIR=tmp), str(Path(tmp) / "out"))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("stats", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


class RenderPageTests(unittest.TestCase):
    def setUp(self):
        self.html = render_page(load_players(FIXTURES))

    def test_page_is_html5_with_charset_viewport_title_and_utc_time(self):
        self.assertTrue(self.html.startswith("<!DOCTYPE html>"))
        self.assertIn('<meta charset="utf-8">', self.html)
        self.assertIn('name="viewport"', self.html)
        self.assertIn("<title>", self.html)
        self.assertRegex(self.html, r'<time datetime="\d{4}-\d\d-\d\dT\d\d:\d\dZ">\d{4}-\d\d-\d\d \d\d:\d\d UTC</time>')

    def test_play_time_highest_first_rounded_to_one_decimal(self):
        board = section(self.html, "Most play time")
        self.assertEqual(name_order(board), ["CraftyOtter", "PixelMoth", "NewbieNova"])  # 18h, 6h, 0.03h
        self.assertEqual([r[1] for r in rows(board)], ["18.0", "6.0", "0.0"])

    def test_deaths_highest_first(self):
        board = section(self.html, "Most deaths")
        self.assertEqual(name_order(board), ["CraftyOtter", "PixelMoth", "NewbieNova"])  # 7, 2, 0
        self.assertEqual([r[1] for r in rows(board)], ["7", "2", "0"])

    def test_mob_kills_highest_first(self):
        board = section(self.html, "Most mob kills")
        self.assertEqual(name_order(board), ["CraftyOtter", "PixelMoth", "NewbieNova"])  # 55, 50, 0

    def test_advancements_highest_first(self):
        board = section(self.html, "Most advancements")
        self.assertEqual(name_order(board), ["CraftyOtter", "PixelMoth", "NewbieNova"])  # 5, 2, 0

    def test_distance_highest_first_in_blocks(self):
        board = section(self.html, "Most distance traveled")
        self.assertEqual(name_order(board), ["CraftyOtter", "PixelMoth", "NewbieNova"])
        self.assertEqual([r[1] for r in rows(board)], ["37,924", "11,354", "15"])

    def test_longest_alive_in_hours(self):
        board = section(self.html, "Longest alive right now")
        self.assertEqual([r[1] for r in rows(board)], ["0.5", "0.1", "0.0"])  # 36000, 8000, 2400 ticks

    def test_names_carry_data_player_for_online_dots(self):
        self.assertIn('data-player="PixelMoth"', section(self.html, "Most play time"))
        self.assertIn("dots(d)", self.html)

    def test_players_with_zero_still_listed(self):
        self.assertIn("NewbieNova", section(self.html, "Most deaths"))

    def test_top_killer_per_mob(self):
        board = rows(section(self.html, "Top killer per mob"))
        self.assertEqual(board, [
            ["Zombie", "CraftyOtter", "40"],
            ["Skeleton", "PixelMoth", "30"],
            ["Spider", "PixelMoth", "15"],
            ["Creeper", "CraftyOtter", "3"],
        ])

    def test_ties_broken_by_name_and_zero_kills_skipped(self):
        players = [
            {"name": "Zed_", "uuid": "u-Zed_", "hours": 1.0, "deaths": 3, "mob_kills": 0, "advancements": 0, "distance_blocks": 0, "alive_hours": 0,
             "kills": {"minecraft:zombie": 4, "minecraft:cave_spider": 0}},
            {"name": "Amy", "uuid": "u-Amy", "hours": 1.0, "deaths": 3, "mob_kills": 0, "advancements": 0, "distance_blocks": 0, "alive_hours": 0,
             "kills": {"minecraft:zombie": 4}},
        ]
        html = render_page(players)
        self.assertLess(section(html, "Most deaths").index("Amy"), section(html, "Most deaths").index("Zed_"))
        self.assertEqual(rows(section(html, "Top killer per mob")), [["Zombie", "Amy", "4"]])

    def test_crown_on_first_place_ties_share_it_and_zero_gets_none(self):
        self.assertEqual(crowned(section(self.html, "Most play time")), ["CraftyOtter"])
        self.assertEqual(crowned(section(self.html, "Most deaths")), ["CraftyOtter"])  # 7 deaths
        self.assertNotIn('class="top"', section(self.html, "Top killer per mob"))
        players = [
            {"name": "Amy", "uuid": "u-Amy", "hours": 2.0, "deaths": 0, "mob_kills": 0, "advancements": 0, "distance_blocks": 0, "alive_hours": 0, "kills": {}},
            {"name": "Zed_", "uuid": "u-Zed_", "hours": 2.0, "deaths": 0, "mob_kills": 0, "advancements": 0, "distance_blocks": 0, "alive_hours": 0, "kills": {}},
        ]
        html = render_page(players)
        self.assertEqual(crowned(section(html, "Most play time")), ["Amy", "Zed_"])
        self.assertNotIn('class="top"', section(html, "Most mob kills"))
        self.assertNotIn('class="top"', section(html, "Most deaths"))  # nobody has died yet

    def test_names_are_html_escaped(self):
        players = [{"name": "<b>", "uuid": "u-b", "hours": 1.0, "deaths": 1, "mob_kills": 1, "advancements": 1, "distance_blocks": 0, "alive_hours": 0,
                    "kills": {"minecraft:<i>": 2}}]
        html = render_page(players)
        self.assertIn('<a href="players/u-b.html" data-player="&lt;b&gt;"><span class="head"></span>&lt;b&gt;</a>', html)
        self.assertNotIn("<b>", html)
        self.assertNotIn("<i>", html)
        self.assertIn("&lt;I&gt;", html)


class PlayerPageTests(unittest.TestCase):
    def setUp(self):
        self.players = load_players(FIXTURES)
        self.otter = next(p for p in self.players if p["name"] == "CraftyOtter")
        self.html = render_player_page(self.otter, self.players)

    def test_leaderboard_names_link_to_player_pages(self):
        html = render_page(self.players)
        self.assertIn('<a href="players/3f9c2a71-8d4e-4b6a-9c15-7e2d0b8a4f63.html" data-player="CraftyOtter"><span class="head"></span>CraftyOtter</a>', html)
        self.assertNotIn('<a href="players/', section(html, "Top killer per mob").split("</tr>")[0])  # headers stay plain

    def test_assets_and_back_link_resolve_from_site_root(self):
        self.assertIn('<base href="../">', self.html)
        self.assertIn('href="index.html"', self.html)

    def test_overview_shows_value_and_rank(self):
        self.assertEqual(rows(section(self.html, "Overview")), [
            ["Play time", "18.0 hrs", "#1 of 3"],
            ["Deaths", "7", "#1 of 3"],
            ["Mob kills", "55", "#1 of 3"],
            ["Advancements", "5", "#1 of 3"],
            ["Distance (blocks)", "37,924", "#1 of 3"],
        ])

    def test_general_lists_every_custom_stat_in_friendly_units(self):
        general = dict(rows(section(self.html, "General")))
        self.assertEqual(len(general), 14)  # 15 in the file, minus time since rest
        self.assertNotIn("Time since rest", general)
        self.assertEqual(general["Distance walked"], "25,438 blocks")
        self.assertEqual(general["Time sneaking"], "0.1 hrs")
        self.assertEqual(general["Damage dealt"], "922.5 hearts")
        self.assertEqual(general["Jumps"], "4,821")
        self.assertEqual(general["Times quit"], "42")
        self.assertEqual(general["Time in world"], "18.2 hrs")

    def test_general_goes_on_the_right_page(self):
        left, right = self.html.split('<div class="page">')[1:3]
        self.assertIn("<h2>Overview</h2>", left)
        self.assertIn("<h2>General</h2>", right)

    def test_buttons_back_to_leaderboard_and_players(self):
        self.assertIn('<nav class="crumbs"><a href="index.html">&#9664; Leaderboard</a><a href="players.html">Players</a></nav>', self.html)

    def test_categories_highest_first_and_empty_ones_skipped(self):
        self.assertEqual(rows(section(self.html, "Blocks mined"))[0], ["Stone", "5,230"])
        self.assertEqual(rows(section(self.html, "Killed by"))[-1], ["Player", "1"])
        self.assertNotIn("Items crafted", self.html)

    def test_xp_bar_shows_advancements_out_of_all(self):
        self.assertIn('aria-valuenow="5"', self.html)
        self.assertIn("5 of 126 advancements (3%)", self.html)
        self.assertIn('style="width:4.0%"', self.html)

    def test_xp_bar_never_overflows(self):
        self.assertIn('style="width:100.0%"', xp_bar(130, 126))  # datapack advancements on top of vanilla
        self.assertIn('style="width:0.0%"', xp_bar(0, 126))

    def test_player_with_no_stats_still_renders(self):
        nova = {"name": "<Nova>", "uuid": "u1", "hours": 0, "deaths": 0, "mob_kills": 0, "advancements": 0,
                "distance_blocks": 0, "alive_hours": 0, "kills": {}, "all_stats": {}}
        html = render_player_page(nova, [nova])
        self.assertIn('<h1><span class="head"></span>&lt;Nova&gt;</h1>', html)
        self.assertIn("Nothing yet.", html)
        self.assertNotIn("<Nova>", html)


class PlayersPageTests(unittest.TestCase):
    def setUp(self):
        self.players = load_players(FIXTURES)
        self.html = render_players_page(self.players)

    def test_leaderboard_turns_to_players_and_back(self):
        self.assertIn('<nav class="turn next"><a href="players.html">', render_page(self.players))
        self.assertIn('<nav class="turn prev"><a href="index.html">', self.html)

    def test_every_player_a_to_z_with_a_link(self):
        board = section(self.html, "Players")
        self.assertEqual([r[0] for r in rows(board)], ["CraftyOtter", "NewbieNova", "PixelMoth"])
        self.assertIn('<a href="players/3f9c2a71-8d4e-4b6a-9c15-7e2d0b8a4f63.html" data-player="CraftyOtter"><span class="head"></span>CraftyOtter</a>', board)

    def test_server_totals(self):
        totals = dict(rows(section(self.html, "Server totals")))
        self.assertEqual(totals["Players"], "3")
        self.assertEqual(totals["Deaths"], "9")
        self.assertEqual(totals["Mob kills"], "105")
        self.assertEqual(totals["Distance (blocks)"], "49,293")

    def test_page_flip_only_between_the_two_spreads(self):
        self.assertIn("@view-transition", self.html)
        self.assertIn("@view-transition", render_page(self.players))
        self.assertNotIn("@view-transition", render_player_page(self.players[0], self.players))

    def test_long_mob_list_capped_on_leaderboard_and_full_on_players(self):
        players = [{"name": "Amy", "uuid": "u-Amy", "hours": 1.0, "deaths": 0, "mob_kills": 0, "advancements": 0,
                    "distance_blocks": 0, "alive_hours": 0, "kills": {"minecraft:mob_%02d" % i: 20 - i for i in range(14)}}]
        board = section(render_page(players), "Top killer per mob")
        self.assertEqual(len(rows(board)), 10)
        self.assertIn('<a href="players.html#mobs">+4 more mobs</a>', board)
        self.assertEqual(len(rows(section(render_players_page(players), "Top killer per mob"))), 14)
        self.assertNotIn("Top killer per mob", self.html)  # 4 mobs in the fixtures: the leaderboard has them all

    def test_status_boxes_come_after_the_book_with_a_favicon(self):
        html = render_page(self.players)
        self.assertGreater(html.index('<div class="status">'), html.index("</main>"))
        self.assertIn('<link rel="icon" href="data:image/svg+xml', html)

    def test_no_players_yet(self):
        self.assertIn("Nobody has played yet.", render_players_page([]))


class WritePageTests(unittest.TestCase):
    def test_writes_index_and_leaves_no_temp_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "new" / "site"  # created if missing
            write_page(out, "<p>hi</p>")
            self.assertEqual(os.listdir(out), ["index.html"])
            self.assertEqual((out / "index.html").read_text(encoding="utf-8"), "<p>hi</p>")

    def test_failed_swap_keeps_old_page_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_page(tmp, "old page")
            with mock.patch("mcstats.page.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    write_page(tmp, "new page")
            self.assertEqual(os.listdir(tmp), ["index.html"])
            self.assertEqual((Path(tmp) / "index.html").read_text(encoding="utf-8"), "old page")

    def test_page_is_readable_by_others(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_page(tmp, "x")
            mode = os.stat(Path(tmp) / "index.html").st_mode
        self.assertTrue(mode & stat.S_IROTH)


if __name__ == "__main__":
    unittest.main()
