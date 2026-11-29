"""Tests for the background world (mcstats.terrain)."""
import re
import unittest
import urllib.parse
import xml.etree.ElementTree as ET

from mcstats.page import CSS, DIRT
from mcstats.terrain import CAVES, ORES_BOTTOM, ORES_TOP, STONE_TOP, cave_cells, caves_html, terrain_css


def rule():
    return re.match(r"html\{(.*)\}$", terrain_css(DIRT), re.S).group(1)


class TerrainTests(unittest.TestCase):
    def test_one_blend_mode_per_layer(self):
        # a shorter list repeats, and the sun's "screen" would land on layers it wasn't meant for
        body = rule()
        layers = re.search(r"background:(.*?);background-blend-mode", body, re.S).group(1).split(",\n")
        modes = re.search(r"background-blend-mode:([^;]*)", body).group(1).split(",")
        self.assertEqual(len(layers), len(modes))
        self.assertEqual(modes.count("screen"), 1)
        self.assertTrue(layers[0].startswith("url(sun.png)"))

    def test_two_blocks_of_dirt_then_stone(self):
        self.assertEqual(STONE_TOP, 320)  # 128px of sky + 1 grass row + 2 dirt rows of 64px
        self.assertEqual(len(re.findall(r"url\(dirt\.png\) 50% \d+px", rule())), 3)  # under the grass + 2 rows
        self.assertTrue(rule().split(",\n")[-2].startswith("url(stone.png)"))  # stone fills everything behind

    def test_diamonds_only_near_the_bottom(self):
        self.assertTrue(all(row <= 3 for _, row, ore in ORES_BOTTOM if ore == "diamond"))
        self.assertNotIn("diamond", {ore for _, _, ore in ORES_TOP})
        self.assertNotIn("deepslate", rule())  # plain stone all the way down
        self.assertNotIn("bedrock", rule())

    def test_scenery_stays_in_the_side_margins_and_off_each_other(self):
        # the book covers about 8 columns either side of the middle
        self.assertTrue(all(abs(col) >= 9 for col, _, _ in ORES_TOP))
        self.assertTrue(all(abs(col) >= 9 for col, _ in cave_cells()))
        self.assertFalse({(c, r) for c, r, _ in ORES_TOP} & cave_cells())

    def test_caves_are_irregular_lit_by_their_torch_and_never_show_half(self):
        html = caves_html()
        for cave in CAVES:
            cells = set(cave["cells"])
            cols = {c for c, _ in cells}
            rows = {r for _, r in cells}
            self.assertLess(len(cells), len(cols) * len(rows))  # not a rectangle
            self.assertIn(cave["torch"], cells)
            self.assertNotIn((cave["torch"][0] - 1, cave["torch"][1]), cells)  # the torch hangs on a rock wall
        self.assertEqual(html.count("<b "), len(cave_cells()))
        self.assertEqual(html.count('src="torch.png"'), len(CAVES))
        # fallback data URI sits inside single quotes in onerror="...this.src='...'", so raw quotes would break JS
        fallbacks = re.findall(r"this\.src='([^']*)'", html)
        self.assertEqual(len(fallbacks), len(CAVES))
        for uri in fallbacks:
            self.assertTrue(uri.startswith("data:image/svg+xml,"))
            ET.fromstring(urllib.parse.unquote(uri.split(",", 1)[1]))
        darks = [float(d) for d in re.findall(r"--dark:([0-9.]+)", html)]
        self.assertEqual(min(darks), round(0.9 - 14 * 0.045, 3))  # the torch's own block is the brightest
        css = terrain_css(DIRT)
        self.assertEqual(css.count("@container world (max-height:"), len(CAVES))  # hidden when the page is too short
        self.assertIn("prefers-reduced-motion:reduce){.cave>b::after{animation:none}", css)

    def test_page_uses_it(self):
        self.assertTrue(CSS.startswith(terrain_css(DIRT)))


if __name__ == "__main__":
    unittest.main()
