"""The page background as a slice of a Minecraft world: sky, grass, 2 blocks of dirt, then stone with ores,
a couple of small caves, and diamonds at the bottom of the page.

Everything sits on one 64px block grid centred on the page (background positions are "50% + n blocks"),
so ores and caves line up with the stone tiles at any window width. Column 0 is the middle of the page;
the book covers about 8 columns either side, so most of the scenery shows in the side margins on wide
screens. Rows count down from the top of the page; the bottom rows count up from the bottom instead.

Real textures (coal_ore.png, iron_ore.png, gold_ore.png, diamond_ore.png, torch.png, like dirt.png and
stone.png) are Mojang's: copy them next to index.html by hand, never commit them. Each has a drawn
fallback underneath, so the page looks right without them.
"""

BLOCK = 64
GRASS_ROW = 2   # the sky is rows 0-1 (128px)
DIRT_ROWS = 2   # then 2 blocks of dirt
STONE_TOP = (GRASS_ROW + 1 + DIRT_ROWS) * BLOCK  # 320px: stone from here down


def _svg(body, size=16):
    return ("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {0} {0}' shape-rendering='crispEdges'>"
            "{1}</svg>").format(size, body).replace("#", "%23")


def _rects(fill, cells):
    return "<g fill='{}'>{}</g>".format(fill, "".join("<rect x='{}' y='{}' width='{}' height='{}'/>".format(*c) for c in cells))


# Our own 16x16 stone tile (drawn for this page, not Mojang's), under stone.png in case it's missing.
STONE = _svg("<rect width='16' height='16' fill='#7d7d7d'/>"
             + _rects("#6b6b6b", [(1, 2, 3, 1), (9, 1, 2, 2), (13, 5, 2, 1), (4, 7, 2, 2), (10, 9, 3, 1), (1, 12, 2, 1), (7, 13, 2, 2), (14, 13, 1, 2)])
             + _rects("#8f8f8f", [(5, 1, 2, 1), (12, 2, 1, 1), (2, 5, 1, 2), (8, 6, 2, 1), (14, 9, 1, 1), (4, 11, 2, 1), (11, 14, 2, 1)]))

# Ore fallbacks: just the mineral specks on a transparent tile, so they sit on whichever stone is underneath.
SPECKS = [(2, 2, 3, 2), (3, 4, 2, 1), (9, 1, 3, 2), (10, 3, 2, 1), (5, 6, 3, 3), (12, 7, 2, 3), (11, 8, 1, 1),
          (1, 10, 3, 2), (2, 12, 1, 1), (7, 11, 3, 2), (8, 13, 1, 1), (13, 12, 2, 2)]
SHINE = [(2, 2, 1, 1), (9, 1, 1, 1), (5, 6, 1, 1), (6, 7, 1, 1), (12, 7, 1, 1), (1, 10, 1, 1), (7, 11, 1, 1), (13, 12, 1, 1)]


def _ore(color, shine):
    return _svg(_rects(color, SPECKS) + _rects(shine, SHINE))


ORES = {
    "coal": ("coal_ore.png", _ore("#2b2b2b", "#454545")),
    "iron": ("iron_ore.png", _ore("#c9a07d", "#e8c8a8")),
    "gold": ("gold_ore.png", _ore("#e8c43a", "#fff28a")),
    "diamond": ("diamond_ore.png", _ore("#45d6cf", "#c8fff9")),
}
# (column, row from the top, ore). Kept sparse: a few per screen looks natural, more looks like wallpaper.
ORES_TOP = [
    (-10, 5, "coal"), (12, 6, "coal"), (9, 5, "iron"),  # just under the dirt
    (-12, 7, "coal"), (10, 8, "coal"), (-9, 10, "coal"), (12, 11, "coal"), (-12, 16, "coal"), (9, 18, "coal"), (-10, 22, "coal"),
    (11, 12, "iron"), (-9, 13, "iron"), (10, 15, "iron"), (-11, 19, "iron"), (12, 24, "iron"),
    (-10, 21, "gold"), (11, 21, "gold"),
]
# Caves: irregular pockets of air blocks, like a real cave seen in cross-section. Each lists its air blocks as
# (column, row from the top) and the block its torch hangs in (on that block's left wall).
# Ores sit on the rock right around them (ORES_TOP).
CAVES = [
    {"cells": [(-11, 7), (-10, 7), (-12, 8), (-11, 8), (-10, 8), (-9, 8), (-11, 9), (-10, 9), (-9, 9)], "torch": (-12, 8)},
    {"cells": [(10, 9), (11, 9), (9, 10), (10, 10), (11, 10), (12, 10)], "torch": (9, 10)},
]
FLOOR = 3 * BLOCK  # the deepest rows (where the diamonds are) showing under the book; caves stay above it


def cave_cells():
    """Every block a cave takes up, as (column, row)."""
    return {cell for cave in CAVES for cell in cave["cells"]}


# (column, row from the bottom, ore). Row 0 is the bottom row of the page; diamonds only down here, like in the game.
ORES_BOTTOM = [(-10, 0, "diamond"), (-9, 0, "diamond"), (-9, 1, "diamond"), (3, 0, "diamond"), (4, 1, "diamond"),
               (11, 1, "diamond"), (-4, 2, "gold"), (8, 2, "iron")]


def _x(col):
    return "calc(50% + {}px)".format(col * BLOCK) if col else "50%"


def _layers(dirt):
    """(layer, blend mode) from front to back. dirt: the drawn dirt tile, used under dirt.png."""
    size = "/{0}px {0}px".format(BLOCK)
    out = [("url(sun.png) right 64px top 0/128px no-repeat", "screen"),  # black background screened away, as the game does
           ("linear-gradient(#78a7ff,#78a7ff) 0 0/100% 128px no-repeat", "normal")]
    # grass row, then the dirt rows (each real texture over our drawn tile)
    out.append(("url(grass_block_side.png) 50% {}px{} repeat-x".format(GRASS_ROW * BLOCK, size), "normal"))
    out.append(("linear-gradient(#5d9e2f,#5d9e2f) 0 {}px/100% 12px no-repeat".format(GRASS_ROW * BLOCK), "normal"))
    for r in range(GRASS_ROW, GRASS_ROW + 1 + DIRT_ROWS):
        y = r * BLOCK
        out.append(("url(dirt.png) 50% {}px{} repeat-x".format(y, size), "normal"))
        out.append(('url("{}") 50% {}px{} repeat-x'.format(dirt, y, size), "normal"))
    # darken everything below the dirt a little, so the cream book pages stay the brightest thing on screen
    out.append(("linear-gradient(transparent {0}px,rgba(0,0,0,.14) {0}px) 0 0/100% 100% no-repeat".format(STONE_TOP), "normal"))
    for col, row, ore in ORES_BOTTOM:
        png, drawn = ORES[ore]
        pos = "{} calc(100% - {}px){} no-repeat".format(_x(col), row * BLOCK, size)
        out += [("url({}) {}".format(png, pos), "normal"), ('url("{}") {}'.format(drawn, pos), "normal")]
    # higher scenery goes behind the bottom rows, so on a short page nothing sits on top of the diamonds
    for col, row, ore in ORES_TOP:
        png, drawn = ORES[ore]
        pos = "{} {}px{} no-repeat".format(_x(col), row * BLOCK, size)
        out += [("url({}) {}".format(png, pos), "normal"), ('url("{}") {}'.format(drawn, pos), "normal")]
    out += [("url(stone.png) 50% 0{}".format(size), "normal"), ('url("{}") 50% 0{}'.format(STONE, size), "normal")]
    return out


def terrain_css(dirt):
    """The html{} rule that paints the whole background. Blend modes are listed one per layer:
    a shorter list would repeat and screen-blend layers it wasn't meant for."""
    layers = _layers(dirt)
    # min-height: on a page shorter than the window the floor still sits at the bottom of the window.
    # position:relative: the caves' container (.world) is sized to the page, not the window.
    return "html{{position:relative;min-height:100%;background:{};background-blend-mode:{};image-rendering:pixelated}}".format(
        ",\n".join(l for l, _ in layers), ",".join(b for _, b in layers)) + CAVE_CSS + _cave_rules()


# A torch drawn for this page, used only if torch.png (Mojang's, copied by hand) is missing.
TORCH = _svg(_rects("#6b4a2b", [(7, 7, 2, 9)]) + _rects("#8a6338", [(7, 7, 1, 9)])
             + _rects("#ffb43a", [(6, 4, 4, 3)]) + _rects("#fff27a", [(7, 5, 2, 2)]))

# Inside a cave you see the rock at the back, a bit farther away, so it's drawn in half-size blocks.
# Each air block is lit like the game does it: one light level less per block away from the torch.
# Where an air block meets solid rock, the rock edge throws a shadow into the hole (deepest under
# overhangs), which is what makes the opening read as a hole and not a painted patch.
_STONE = 'url(stone.png) var(--x) var(--y)/32px,url("' + STONE + '") var(--x) var(--y)/32px'
CAVE_CSS = (
    "\n.world{position:absolute;left:0;right:0;top:0;bottom:" + str(FLOOR) + "px;overflow:hidden;z-index:-1;"
    "pointer-events:none;container:world/size}"
    "\n.cave{position:absolute;image-rendering:pixelated}"
    "\n.cave>b{position:absolute;width:" + str(BLOCK) + "px;height:" + str(BLOCK) + "px;"
    "background:linear-gradient(rgba(0,0,0,var(--dark)),rgba(0,0,0,var(--dark)))," + _STONE + "}"
    # the torch's warm light: one pixelated picture per cave (see _glow), spread over all its blocks so it's continuous
    "\n.cave>b::after{content:'';position:absolute;inset:0;background:var(--x) var(--y)/var(--w) var(--h) no-repeat;"
    "image-rendering:pixelated;animation:flicker 3.2s step-end infinite}"
    "\n.cave .torch{position:absolute;width:48px;height:48px;transform:rotate(22deg);transform-origin:50% 100%}"
    "\n@keyframes flicker{0%,100%{opacity:1}30%{opacity:.82}34%{opacity:.96}62%{opacity:.88}66%{opacity:1}}"
    "\n@media(prefers-reduced-motion:reduce){.cave>b::after{animation:none}}"
)


def _box(cave):
    cols = [c for c, _ in cave["cells"]]
    rows = [r for _, r in cave["cells"]]
    return min(cols), min(rows), max(cols) - min(cols) + 1, max(rows) - min(rows) + 1


GLOW_PIXEL = 8  # the light is drawn in 8px squares: two texture pixels, so it looks pixelated like the game
GLOW_RADIUS = 190
GLOW_STEPS = 6


def _light_spot(cave):
    """Where the flame is, in px from the cave's top-left corner: a little out from the wall, near the top of its block."""
    col0, row0, _, _ = _box(cave)
    tc, tr = cave["torch"]
    return (tc - col0) * BLOCK + 30, (tr - row0) * BLOCK + 22


def _glow(cave):
    """The torch's light as a small pixel picture: brightness falls off in GLOW_STEPS hard steps, not a smooth blur."""
    _, _, w, h = _box(cave)
    lx, ly = _light_spot(cave)
    cols, rows = w * BLOCK // GLOW_PIXEL, h * BLOCK // GLOW_PIXEL
    rects = []
    for y in range(rows):
        x = 0
        while x < cols:
            def level(cx):
                d = (((cx + .5) * GLOW_PIXEL - lx) ** 2 + ((y + .5) * GLOW_PIXEL - ly) ** 2) ** .5
                return int(max(0.0, 1 - d / GLOW_RADIUS) * GLOW_STEPS + .5)
            lv, start = level(x), x
            while x < cols and level(x) == lv:
                x += 1
            if lv:
                rects.append("<rect x='{}' y='{}' width='{}' height='1' fill-opacity='{}'/>".format(start, y, x - start, round(lv / GLOW_STEPS * .55, 3)))
    return ("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {} {}' shape-rendering='crispEdges'>"
            "<g fill='%23ffc06e'>{}</g></svg>").format(cols, rows, "".join(rects))


def _cave_rules():
    """Each cave's spot on the block grid, its light, and hiding it on a page too short to show all of it (no half caves)."""
    out = []
    for i, cave in enumerate(CAVES):
        out.append('\n.cave-{}>b::after{{background-image:url("{}")}}'.format(i, _glow(cave)))
        col, row, w, h = _box(cave)
        left = col * BLOCK - BLOCK // 2  # block centres sit at 50% + n blocks
        out.append("\n.cave-{}{{left:calc(50% + {}px);top:{}px;width:{}px;height:{}px}}".format(i, left, row * BLOCK, w * BLOCK, h * BLOCK))
        out.append("\n@container world (max-height:{}px){{.cave-{}{{display:none}}}}".format((row + h) * BLOCK - 1, i))
    return "".join(out)


def _block(cave, cell):
    """One air block: where it sits in the cave, how dark it is, and the rock-edge shadows on its sides."""
    col0, row0, w, h = _box(cave)
    c, r = cell
    x, y = (c - col0) * BLOCK, (r - row0) * BLOCK
    tc, tr = cave["torch"]
    level = max(0, 14 - abs(c - tc) - abs(r - tr))  # torch light 14, one less per block, like the game
    dark = round(0.9 - level * 0.045, 3)
    air = set(cave["cells"])
    shadows = []
    # hard 4px bands (one texture pixel each), stacked so the shadow steps darker toward the rock, no blur
    def bands(dx, dy, alphas):
        return ["inset {}px {}px rgba(0,0,0,{})".format(dx * 4 * (i + 1), dy * 4 * (i + 1), a) for i, a in enumerate(alphas)]
    if (c, r - 1) not in air:
        shadows += bands(0, 1, [.5, .35, .25, .18, .12, .08])  # overhang: deepest shadow
    if (c - 1, r) not in air:
        shadows += bands(1, 0, [.4, .28, .18, .1])
    if (c + 1, r) not in air:
        shadows += bands(-1, 0, [.4, .28, .18, .1])
    if (c, r + 1) not in air:
        shadows += bands(0, -1, [.3, .15])  # the floor catches some light
    style = ("left:{x}px;top:{y}px;--x:{nx}px;--y:{ny}px;--w:{W}px;--h:{H}px;--dark:{d}"
             .format(x=x, y=y, nx=-x, ny=-y, W=w * BLOCK, H=h * BLOCK, d=dark))
    if shadows:
        style += ";box-shadow:" + ",".join(shadows)
    return '<b style="{}"></b>'.format(style)


def caves_html():
    """The caves, placed right after <body> so they sit behind the book."""
    out = []
    for i, cave in enumerate(CAVES):
        col0, row0, _, _ = _box(cave)
        tc, tr = cave["torch"]
        torch = ('<img class="torch" src="torch.png" alt="" style="left:{}px;top:{}px" '
                 'onerror="this.onerror=null;this.src=\'{}\'">').format(
                     (tc - col0) * BLOCK - 6, (tr - row0) * BLOCK + 2, TORCH.replace("'", "%27"))
        out.append('<div class="cave cave-{}">{}{}</div>'.format(i, "".join(_block(cave, c) for c in cave["cells"]), torch))
    return '<div class="world" aria-hidden="true">' + "".join(out) + "</div>\n"
