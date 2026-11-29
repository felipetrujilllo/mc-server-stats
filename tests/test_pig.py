"""Tests for the pacing pig (mcstats.pig)."""
import re
import unittest

from mcstats.page import render_page
from mcstats.pig import PIG_CSS, WALKS, pig_html


class PigTests(unittest.TestCase):
    def test_built_from_the_game_texture_with_every_part(self):
        html = pig_html()
        for part in ("pig-head", "pig-snout", "pig-body", "pig-fhead", "pig-fsnout"):
            self.assertEqual(html.count('class="{}"'.format(part)), 1)
        self.assertEqual(html.count("pig-leg"), 4)
        self.assertIn("url(pig.png)", PIG_CSS)

    def test_no_class_clashes_with_the_rest_of_the_page(self):
        # .head (skin heads) and .turn (page-turn buttons) once pushed the pig into the ground
        classes = set(" ".join(re.findall(r'class="([^"]+)"', pig_html())).split())
        self.assertTrue(all(c == "pig" or c.startswith("pig-") for c in classes), classes)

    def test_stands_on_the_grass_and_stays_out_of_reach(self):
        self.assertIn("top:64px", PIG_CSS)       # 64px tall, feet on the grass at 128px
        self.assertIn('aria-hidden="true"', pig_html())
        self.assertIn("pointer-events:none", PIG_CSS)
        self.assertIn("drop-shadow(8px 8px 0 rgba(0,0,0,.32))", PIG_CSS)

    def test_legs_only_move_while_walking(self):
        frames = re.search(r"@keyframes pig-legs-a\{(.*?)\}\n", PIG_CSS + "\n", re.S).group(1)
        for stop, rot in re.findall(r"([\d.]+)%\{transform:rotate\((-?\d+)deg\)\}", frames):
            walking = any(start < float(stop) < end for start, end in WALKS)
            if not walking:
                self.assertEqual(rot, "0", stop)

    def test_still_for_reduced_motion_and_on_every_page(self):
        self.assertIn("prefers-reduced-motion:reduce){.pig,.pig-turn,.pig-leg{animation:none}.pig-head,.pig-snout,.pig-fhead,.pig-fsnout{animation:none}", PIG_CSS)
        self.assertIn('class="pig-spot"', render_page([]))

    def test_periodically_turns_head_to_face_the_user(self):
        side = re.search(r"@keyframes pig-head-side\{(.*?)\}\n", PIG_CSS + "\n").group(1)
        front = re.search(r"@keyframes pig-head-front\{(.*?)\}\n", PIG_CSS + "\n").group(1)
        self.assertIn("33%,83%{opacity:0}", side)
        self.assertIn("33%,83%{opacity:1}", front)


if __name__ == "__main__":
    unittest.main()
