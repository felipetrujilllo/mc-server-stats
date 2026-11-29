"""A pig pacing on the grass left of the title, built from the game's own pig texture (pig.png).

pig.png is Mojang's (textures/entity/pig/pig_temperate.png from the game jar): copy it next to index.html by
hand like the block textures, never commit it. Without it there is simply no pig; we don't draw the game's
mobs ourselves.

The pig is seen from its right side, facing right. Each part is a crop of the texture at 4x (one texture
pixel = 4 page pixels, so the pig is about one block tall, like the terrain). Coordinates below are in
texture pixels, taken from the game's pig model:
  head  8x8 side at (0,8); snout 1x3 side at (16,17); legs 4x6 sides at (0,20) near / (8,20) far;
  body  8x16 side at (28,16), stored standing up, so it's turned a quarter clockwise to lie along the pig.
"""

PX = 4  # page pixels per texture pixel
# Every class starts with "pig-": the page already has .head (skin heads) and .turn (page-turn buttons).
WALK_SECONDS = 20
# (start %, end %) of the loop when the pig is walking; it stands still the rest of the time
WALKS = [(0, 30), (50, 80)]
STEP = 1.5  # % of the loop per leg swing (about 0.3 s)


def _part(cls, x, y, w, h, u, v, extra=""):
    """A crop of pig.png: size w x h at (x, y) on the pig, showing the texture from (u, v). All in texture pixels."""
    return ('<i class="{}" style="left:{}px;top:{}px;width:{}px;height:{}px;background-position:{}px {}px{}"></i>'
            .format(cls, x * PX, y * PX, w * PX, h * PX, -u * PX, -v * PX, extra))


def pig_html():
    """Right after the caves in <body>: in front of the clouds, behind the title."""
    parts = [
        _part("pig-leg pig-far pig-a", 0, 10, 4, 6, 8, 20),   # far legs first, so the body covers their tops
        _part("pig-leg pig-far pig-b", 12, 10, 4, 6, 8, 20),
        # body: an 8x16 crop turned a quarter clockwise, centred on where the 16x8 body sits (x 1-17, y 2-10)
        _part("pig-body", 9 - 4, 6 - 8, 8, 16, 28, 16, ";transform:rotate(90deg)"),
        _part("pig-leg pig-b", 0, 10, 4, 6, 0, 20),
        _part("pig-leg pig-a", 12, 10, 4, 6, 0, 20),
        _part("pig-head", 15, 0, 8, 8, 0, 8),
        _part("pig-snout", 23, 4, 1, 3, 16, 17),
        # front-facing head from the same pig.png UVs: head front (8,8) 8x8, snout front (17,17) 4x3
        _part("pig-fhead", 13, 0, 8, 8, 8, 8),
        _part("pig-fsnout", 15, 4, 4, 3, 17, 17),
    ]
    return '<div class="pig-spot" aria-hidden="true"><div class="pig"><div class="pig-turn">{}</div></div></div>\n'.format("".join(parts))


def _legs(name, sign):
    """Leg swing keyframes: back and forth while walking, still while standing."""
    frames = []
    for start, end in WALKS:
        t, k = start, 0
        while t < end:
            frames.append("{:.2f}%{{transform:rotate({}deg)}}".format(t, sign * (25 if k % 2 == 0 else -25) if t > start else 0))
            t += STEP
            k += 1
        frames.append("{:.2f}%{{transform:rotate(0deg)}}".format(end))
    frames.append("100%{transform:rotate(0deg)}")
    return "@keyframes {}{{{}}}".format(name, "".join(frames))


PIG_CSS = (
    # where it walks: from 40px off the left edge, up to 260px further, but never under the title
    "\n.pig-spot{position:absolute;left:40px;top:" + str(128 - 16 * PX) + "px;width:" + str(24 * PX) + "px;height:" + str(16 * PX) + "px;"
    "--walk:max(0px,min(260px,calc(50vw - 470px)));pointer-events:none}"
    "\n.pig,.pig-turn{position:absolute;inset:0}"
    # blocky pixel drop shadow matching the page's hard unblurred shadow style, snapped to 8px (2-texel) blocks
    "\n.pig{animation:pig-walk " + str(WALK_SECONDS) + "s linear infinite;filter:drop-shadow(" + str(2 * PX) + "px " + str(2 * PX) + "px 0 rgba(0,0,0,.32))}"
    "\n.pig i{position:absolute;background-image:url(pig.png);background-size:" + str(64 * PX) + "px " + str(64 * PX) + "px;"
    "background-repeat:no-repeat;image-rendering:pixelated}"
    "\n.pig-far{filter:brightness(.7)}"
    "\n.pig-leg{transform-origin:50% 0}"
    "\n.pig-turn{animation:pig-turn " + str(WALK_SECONDS) + "s step-end infinite}"
    "\n.pig-head,.pig-snout{animation:pig-head-side " + str(WALK_SECONDS) + "s step-end infinite}"
    "\n.pig-fhead,.pig-fsnout{opacity:0;animation:pig-head-front " + str(WALK_SECONDS) + "s step-end infinite}"
    "\n.pig-leg.pig-a{animation:pig-legs-a " + str(WALK_SECONDS) + "s linear infinite}"
    "\n.pig-leg.pig-b{animation:pig-legs-b " + str(WALK_SECONDS) + "s linear infinite}"
    "\n@keyframes pig-walk{0%{transform:translateX(0)}30%,50%{transform:translateX(var(--walk))}80%,100%{transform:translateX(0)}}"
    # it faces the way it's going: right on the way out, turned round for the walk back
    "\n@keyframes pig-turn{0%{transform:scaleX(1)}50%{transform:scaleX(-1)}100%{transform:scaleX(-1)}}"
    # while paused, it periodically turns just its head to look at the user
    "\n@keyframes pig-head-side{0%,47%,97%,100%{opacity:1}33%,83%{opacity:0}}"
    "\n@keyframes pig-head-front{0%,47%,97%,100%{opacity:0}33%,83%{opacity:1}}"
    "\n" + _legs("pig-legs-a", 1) + "\n" + _legs("pig-legs-b", -1) +
    # phones: no room beside the title, so it stands at the very edge, a bit smaller
    "\n@media(max-width:700px){.pig-spot{left:8px;transform:scale(.75);transform-origin:0 100%}}"
    "\n@media(prefers-reduced-motion:reduce){.pig,.pig-turn,.pig-leg{animation:none}.pig-head,.pig-snout,.pig-fhead,.pig-fsnout{animation:none}}"
)
