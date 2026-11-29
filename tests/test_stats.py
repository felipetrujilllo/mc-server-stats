"""Tests for mcstats.stats.load_players, using the fake players in tests/fixtures/."""
import io
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mcstats.stats import count_advancements, distance_blocks, load_players

FIXTURES = Path(__file__).parent / "fixtures"
OTTER = "3f9c2a71-8d4e-4b6a-9c15-7e2d0b8a4f63"
FAKE_UUID = "00000000-0000-4000-8000-000000000000"  # made up, not in usercache


def by_name(players):
    return {p["name"]: p for p in players}


class LoadPlayersTests(unittest.TestCase):
    def setUp(self):
        self.players = by_name(load_players(FIXTURES))

    def test_each_player_has_name_hours_deaths_mob_kills_and_kills(self):
        self.assertEqual(set(self.players), {"CraftyOtter", "PixelMoth", "NewbieNova"})
        otter = self.players["CraftyOtter"]
        self.assertEqual(otter["uuid"], OTTER)
        self.assertEqual(otter["deaths"], 7)
        self.assertEqual(otter["mob_kills"], 55)
        self.assertEqual(otter["kills"], {"minecraft:zombie": 40, "minecraft:skeleton": 12, "minecraft:creeper": 3})
        moth = self.players["PixelMoth"]
        self.assertEqual(moth["deaths"], 2)
        self.assertEqual(moth["mob_kills"], 50)
        self.assertEqual(moth["kills"]["minecraft:skeleton"], 30)

    def test_hours_are_ticks_divided_by_72000(self):
        self.assertAlmostEqual(self.players["CraftyOtter"]["hours"], 18.0)  # 1,296,000 ticks
        self.assertAlmostEqual(self.players["PixelMoth"]["hours"], 6.0)  # 432,000 ticks
        self.assertAlmostEqual(self.players["NewbieNova"]["hours"], 2400 / 72000)

    def test_distance_adds_every_movement_stat_in_blocks(self):
        self.assertEqual(self.players["CraftyOtter"]["distance_blocks"], 37924)  # walk + sprint + swim, 100 cm per block
        self.assertEqual(self.players["PixelMoth"]["distance_blocks"], 11354)
        self.assertEqual(self.players["NewbieNova"]["distance_blocks"], 15)

    def test_distance_skips_falls(self):
        custom = {"minecraft:walk_one_cm": 1000, "minecraft:fall_one_cm": 5000, "minecraft:deaths": 3}
        self.assertEqual(distance_blocks(custom), 10)

    def test_missing_sections_mean_zero(self):
        nova = self.players["NewbieNova"]
        self.assertEqual(nova["deaths"], 0)
        self.assertEqual(nova["mob_kills"], 0)
        self.assertEqual(nova["kills"], {})

    def test_missing_custom_section_means_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            stats_dir = Path(tmp) / "world" / "players" / "stats"
            stats_dir.mkdir(parents=True)
            (stats_dir / (FAKE_UUID + ".json")).write_text(json.dumps({"stats": {}, "DataVersion": 4556}))
            [p] = load_players(tmp)
        self.assertEqual((p["hours"], p["deaths"], p["mob_kills"], p["kills"], p["distance_blocks"]), (0, 0, 0, {}, 0))

    def test_player_not_in_usercache_is_labelled_by_uuid(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(FIXTURES / "world", Path(tmp) / "world")
            shutil.copy(FIXTURES / "usercache.json", tmp)
            stats_dir = Path(tmp) / "world" / "players" / "stats"
            shutil.copy(stats_dir / (OTTER + ".json"), stats_dir / (FAKE_UUID + ".json"))
            players = by_name(load_players(tmp))
        self.assertIn("CraftyOtter", players)
        self.assertEqual(players[FAKE_UUID]["uuid"], FAKE_UUID)
        self.assertEqual(players[FAKE_UUID]["deaths"], 7)

    def test_missing_usercache_labels_everyone_by_uuid(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(FIXTURES / "world", Path(tmp) / "world")
            players = load_players(tmp)
        self.assertEqual(len(players), 3)
        for p in players:
            self.assertEqual(p["name"], p["uuid"])

    def test_server_dir_comes_from_mc_server_dir(self):
        with mock.patch.dict(os.environ, {"MC_SERVER_DIR": str(FIXTURES)}):
            players = by_name(load_players())
        self.assertEqual(players["CraftyOtter"]["deaths"], 7)

    def test_unset_mc_server_dir_raises_clear_error(self):
        env = {k: v for k, v in os.environ.items() if k != "MC_SERVER_DIR"}
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaisesRegex(RuntimeError, "MC_SERVER_DIR"):
                load_players()

    def test_missing_stats_folder_raises_naming_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(FileNotFoundError, "players.stats"):
                load_players(tmp)

    def test_truncated_stats_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(FIXTURES / "world", Path(tmp) / "world")
            shutil.copy(FIXTURES / "usercache.json", tmp)
            (Path(tmp) / "world" / "players" / "stats" / (FAKE_UUID + ".json")).write_text('{"stats": {"minecr')
            with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
                players = by_name(load_players(tmp))
        self.assertEqual(set(players), {"CraftyOtter", "PixelMoth", "NewbieNova"})
        self.assertIn(FAKE_UUID + ".json", err.getvalue())

    def test_truncated_advancements_file_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            shutil.copytree(FIXTURES / "world", Path(tmp) / "world")
            shutil.copy(FIXTURES / "usercache.json", tmp)
            (Path(tmp) / "world" / "players" / "advancements" / (OTTER + ".json")).write_text('{"minecraft:sto')
            with mock.patch("sys.stderr", new_callable=io.StringIO) as err:
                players = by_name(load_players(tmp))
        self.assertEqual(set(players), {"PixelMoth", "NewbieNova"})
        self.assertIn(OTTER + ".json", err.getvalue())


class CountAdvancementsTests(unittest.TestCase):
    def test_only_done_true_counts(self):
        adv = {
            "minecraft:story/root": {"criteria": {}, "done": True},
            "minecraft:adventure/adventuring_time": {"criteria": {}, "done": False},
            "minecraft:story/mine_stone": {"criteria": {}},  # no done key at all
        }
        self.assertEqual(count_advancements(adv), 1)

    def test_recipes_and_dataversion_are_ignored(self):
        adv = {
            "minecraft:story/root": {"criteria": {}, "done": True},
            "minecraft:recipes/misc/stick": {"criteria": {}, "done": True},
            "minecraft:recipes/tools/stone_pickaxe": {"criteria": {}, "done": True},
            "DataVersion": 4556,
        }
        self.assertEqual(count_advancements(adv), 1)

    def test_non_dict_values_are_skipped(self):
        self.assertEqual(count_advancements({"minecraft:story/root": True, "minecraft:x/y": None}), 0)

    def test_fixture_players_get_exact_counts(self):
        players = by_name(load_players(FIXTURES))
        self.assertEqual(players["PixelMoth"]["advancements"], 2)  # 2 real + 5 recipes + 1 partial
        self.assertEqual(players["CraftyOtter"]["advancements"], 5)  # 5 real + 2 recipes + 1 partial
        self.assertEqual(players["NewbieNova"]["advancements"], 0)  # only a recipe entry

    def test_missing_advancements_file_means_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            stats_dir = Path(tmp) / "world" / "players" / "stats"
            stats_dir.mkdir(parents=True)
            shutil.copy(FIXTURES / "world" / "players" / "stats" / (OTTER + ".json"), stats_dir)
            [p] = load_players(tmp)
        self.assertEqual(p["advancements"], 0)


if __name__ == "__main__":
    unittest.main()
