"""Render the leaderboard HTML page (plus stats.json for the Discord bot) and write them atomically."""
import json
import os
import tempfile
from datetime import datetime, timezone
from html import escape
from pathlib import Path

from mcstats.pig import PIG_CSS, pig_html
from mcstats.terrain import caves_html, terrain_css

from mcstats.stats import ADVANCEMENTS_TOTAL, FIRSTS

# Our own 16x16 dirt-style pixel tile (not Mojang's texture file), inlined so the page stays one file.
DIRT = ("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' shape-rendering='crispEdges'>"
        "<rect width='16' height='16' fill='%23866043'/>"
        "<g fill='%23593d29'><rect x='1' y='1' width='2' height='1'/><rect x='6' y='2' width='1' height='2'/>"
        "<rect x='11' y='1' width='2' height='1'/><rect x='3' y='6' width='2' height='1'/><rect x='9' y='5' width='1' height='1'/>"
        "<rect x='13' y='7' width='2' height='1'/><rect x='0' y='10' width='1' height='2'/><rect x='6' y='9' width='2' height='1'/>"
        "<rect x='10' y='12' width='2' height='1'/><rect x='3' y='13' width='1' height='2'/><rect x='14' y='13' width='1' height='1'/></g>"
        "<g fill='%23b9855c'><rect x='4' y='3' width='1' height='1'/><rect x='14' y='3' width='1' height='1'/>"
        "<rect x='8' y='7' width='1' height='1'/><rect x='1' y='8' width='1' height='1'/><rect x='12' y='10' width='1' height='1'/>"
        "<rect x='5' y='11' width='1' height='1'/><rect x='8' y='14' width='1' height='1'/></g>"
        "<g fill='%2379553a'><rect x='8' y='0' width='2' height='1'/><rect x='0' y='4' width='1' height='1'/>"
        "<rect x='11' y='4' width='1' height='2'/><rect x='5' y='8' width='1' height='1'/><rect x='15' y='10' width='1' height='1'/>"
        "<rect x='1' y='14' width='1' height='1'/><rect x='12' y='15' width='2' height='1'/></g></svg>")

# dirt.png = the real texture, copied by hand next to index.html (Mojang's asset: never commit it).
# grass_block_side.png, sun.png and stone.png (title letters, logo-style): same, from the same jar. If dirt.png is missing, the drawn DIRT tile underneath shows instead.
# Monocraft.otf (text) + Monocraft-Black.otf (titles) = a Minecraft-style font (OFL, github.com/IdreesInc/Monocraft), also copied by hand; falls back to monospace.
# Layers top to bottom: sun (black bg screened away, as the game does), sky strip, one row of grass blocks, then dirt (64px grid, so grass sits on whole tiles).
# Flat blocky clouds (64x16 units -> 8px blocks), tiled across the sky strip.
CLOUDS = ("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 64 16' shape-rendering='crispEdges'>"
          "<g fill='%23fff' fill-opacity='.85'><rect x='3' y='2' width='10' height='2'/><rect x='1' y='4' width='16' height='2'/>"
          "<rect x='34' y='7' width='8' height='1'/><rect x='30' y='8' width='18' height='2'/><rect x='33' y='10' width='10' height='1'/>"
          "<rect x='54' y='3' width='6' height='2'/></g></svg>")

# 16x16 grass block for the browser tab, drawn for this page.
FAVICON = ("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16' shape-rendering='crispEdges'>"
           "<rect width='16' height='16' fill='%23866043'/><rect width='16' height='5' fill='%235d9e2f'/>"
           "<g fill='%2379c241'><rect x='2' y='1' width='2' height='1'/><rect x='9' y='0' width='2' height='2'/><rect x='13' y='2' width='2' height='1'/><rect x='5' y='3' width='1' height='1'/></g>"
           "<g fill='%235d9e2f'><rect x='1' y='5' width='1' height='2'/><rect x='4' y='5' width='2' height='1'/><rect x='8' y='5' width='1' height='3'/><rect x='12' y='5' width='2' height='2'/><rect x='15' y='5' width='1' height='1'/></g>"
           "<g fill='%23593d29'><rect x='3' y='9' width='2' height='1'/><rect x='10' y='10' width='1' height='2'/><rect x='6' y='13' width='2' height='1'/><rect x='13' y='13' width='1' height='1'/></g>"
           "<g fill='%23b9855c'><rect x='1' y='11' width='1' height='1'/><rect x='7' y='8' width='1' height='1'/><rect x='12' y='9' width='1' height='1'/><rect x='3' y='14' width='1' height='1'/></g></svg>")

# 8x8 default head for players without a downloaded skin: a plain hooded face drawn for this page.
DEFAULT_HEAD = ("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 8 8' shape-rendering='crispEdges'>"
                "<rect width='8' height='8' fill='%23575757'/><rect x='1' y='2' width='6' height='5' fill='%23a98a6d'/>"
                "<rect x='1' y='2' width='6' height='1' fill='%238b6d52'/><g fill='%231e1e1e'><rect x='2' y='4' width='1' height='1'/>"
                "<rect x='5' y='4' width='1' height='1'/></g><rect x='3' y='6' width='2' height='1' fill='%23705540'/></svg>")

# 8x6 pixel crown drawn for this page, shown before each first-place name.
CROWN = ("data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 8 6' shape-rendering='crispEdges'>"
         "<g fill='%23f7c32e'><rect x='0' width='1' height='5'/><rect x='7' width='1' height='5'/><rect x='3' width='2' height='5'/>"
         "<rect x='2' y='1' width='4' height='4'/><rect x='1' y='2' width='6' height='3'/></g>"
         "<rect y='5' width='8' height='1' fill='%23c8901a'/><g fill='%23e0303a'><rect x='1' y='3' width='1' height='1'/>"
         "<rect x='6' y='3' width='1' height='1'/></g><rect x='3' y='3' width='2' height='1' fill='%2338c8e0'/></svg>")

CSS = terrain_css(DIRT) + PIG_CSS + """
/* bottom padding: the three deepest rows of the world (where the diamonds are) show under the book */
body{font-family:Monocraft,monospace;margin:0;padding-bottom:192px}
main{box-sizing:border-box;max-width:64rem;margin:96px auto 0;padding:16px;display:grid;grid-template-columns:1fr 1fr;gap:20px;
/* pixel corners: outline drawn by 4 one-axis shadows, so each corner pixel stays empty (stepped look).
   Last: a hard drop shadow (no blur, like the game's text shadows) that lifts the book off the stone */
background:#7a3b22;box-shadow:inset 0 0 0 4px #a0522d,0 -6px #3b1a0e,0 6px #3b1a0e,-6px 0 #3b1a0e,6px 0 #3b1a0e,14px 14px rgba(0,0,0,.35)}""" + """
/* book look: leather cover (main), two cream pages, red stitching down the spine */
.page{padding:.5rem 1.5rem 1rem;background:#f6efd9;box-shadow:inset 0 0 0 4px #dccfae}
.page:first-child{border-right:4px dashed #b8262c}.page:last-child{border-left:4px dashed #b8262c}
@media(max-width:700px){main{grid-template-columns:1fr}.page{border:0!important;padding:.5rem 1rem 1rem}}
h2{margin:1rem 0 .5rem;padding:.3rem;text-align:center;font:900 1.1rem Monocraft,monospace;color:#f3e9dc;text-shadow:2px 2px #3e2418;
background:#8a5a44;box-shadow:inset 0 -4px #6b4232,0 -3px #3e2418,0 3px #3e2418,-3px 0 #3e2418,3px 0 #3e2418}
@font-face{font-family:Monocraft;font-weight:400;src:url(Monocraft.otf)}@font-face{font-family:Monocraft;font-weight:900;src:url(Monocraft-Black.otf)}
h1{position:relative;margin:0;text-align:center;text-transform:uppercase;font-size:min(3.5rem,5.5vw);white-space:nowrap;line-height:128px;font-family:Monocraft,monospace;font-weight:900;
color:transparent;background:linear-gradient(#fff7,#fff7),url(stone.png) 0 0/32px,#a9a4a1;-webkit-background-clip:text;background-clip:text;
/* logo look: 4 chained 2px drops = deep dark 3D side, then a black outline, then a hard shadow on the sky (no blur, like the book's) */
filter:drop-shadow(0 2px 0 #3c3c3c) drop-shadow(0 2px 0 #333) drop-shadow(0 2px 0 #2a2a2a) drop-shadow(0 2px 0 #222) drop-shadow(2px 0 0 #000) drop-shadow(-2px 0 0 #000) drop-shadow(0 2px 0 #000) drop-shadow(0 -2px 0 #000) drop-shadow(6px 6px 0 rgba(0,0,0,.3))}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.3rem .5rem;border-bottom:1px solid #dccfae}
.n,th:last-child{text-align:right}td.n{white-space:nowrap}
/* status boxes, stacked bottom right: who's online on top, when the stats were built in the corner.
   Below the book by default; pinned to the corner only when the space beside the book (1600px+) fits them, so they never cover it */
.status{box-sizing:border-box;max-width:64rem;margin:24px auto 0;padding:0 16px;display:flex;flex-direction:column;align-items:flex-end;gap:16px}
.status>*{margin:0;box-sizing:border-box;max-width:16rem}
@media(min-width:1600px){.status{position:fixed;right:16px;bottom:16px;margin:0;padding:0;width:16rem}.status>*{width:100%}}
/* advancement-style toast; icon = grass block, like the game's root advancement */
.toast{display:flex;align-items:center;gap:12px;padding:10px 14px;background:#212121;color:#fff;
box-shadow:inset 0 0 0 3px #555,0 -3px #000,0 3px #000,-3px 0 #000,3px 0 #000}
.toast p{margin:0;font-size:.85rem;line-height:1.5}.toast strong{font-weight:400;color:#ff5}
.toast .icon{width:32px;height:32px;background:url(grass_block_side.png) 0 0/100%}
td.top::before{content:"";display:inline-block;width:16px;height:12px;margin-right:.4rem;vertical-align:-1px;background:url(\"""" + CROWN + """\") 0 0/100%}
/* clouds: their own layer so only they move; one 512px tile per 60s loops seamlessly. h1 is position:relative to stay in front */
body::before{content:"";position:absolute;top:0;left:0;right:0;height:128px;pointer-events:none;
background:url(\"""" + CLOUDS + """\") 0 0/512px 128px repeat-x;animation:drift 60s linear infinite}
@keyframes drift{to{background-position-x:512px}}
@media(prefers-reduced-motion:reduce){body::before{animation:none}}
/* live box (who's online now), same look as the toast; hidden until live.json loads and is fresh */
.live{padding:10px 14px;background:#212121;color:#fff;font-size:.85rem;line-height:1.5;
box-shadow:inset 0 0 0 3px #555,0 -3px #000,0 3px #000,-3px 0 #000,3px 0 #000}
.live strong{font-weight:400;color:#5f5}.live.off strong{color:#f55}.live p{margin:0}.live p+p{color:#aaa}
/* player pages: names link to them; back link at the top of the left page */
/* skin heads: the face (8,8) and hat layer (40,8) cut out of the 64px skin file by CSS; --s is the head size */
.head{--s:16px;display:inline-block;width:var(--s);height:var(--s);margin-right:.45rem;vertical-align:-3px;image-rendering:pixelated;
background:var(--skin,none) calc(var(--s)*-5) calc(var(--s)*-1)/calc(var(--s)*8) auto no-repeat,
var(--skin,none) calc(var(--s)*-1) calc(var(--s)*-1)/calc(var(--s)*8) auto no-repeat,url(\"""" + DEFAULT_HEAD + """\") 0 0/100%}
h1 .head{--s:min(3rem,5vw);margin-right:min(1.2rem,2vw);vertical-align:-.1em}
td a{color:inherit;text-decoration:none;white-space:nowrap}
td a.on::after{content:"";display:inline-block;width:8px;height:8px;margin-left:.45rem;vertical-align:1px;background:#5f5;box-shadow:0 0 0 2px #1e6b1e}td a:hover,td a:focus-visible{text-decoration:underline}
.empty{margin:.3rem .5rem;color:#8a7a5c}
.more{margin:.4rem .5rem 0;text-align:right;font-size:.85rem}.more a{color:#6b4232}
/* XP bar (player page): advancements done out of all of them, drawn like the game's experience bar */
.xp{margin:.6rem 0 0;text-align:center}
.xp b{display:block;font:900 1.6rem/1 Monocraft,monospace;color:#80ff20;text-shadow:2px 0 #000,-2px 0 #000,0 2px #000,0 -2px #000,2px 2px #000,-2px -2px #000,2px -2px #000,-2px 2px #000;margin-bottom:.35rem}
.xp-bar{position:relative;height:14px;margin:0 3px;background:#1e1e1e;box-shadow:0 -3px #000,0 3px #000,-3px 0 #000,3px 0 #000}
.xp-bar i{display:block;height:100%;background:linear-gradient(#c8ff7a 0 3px,#80ff20 3px 10px,#4c9a12 10px)}
.xp-bar::after{content:"";position:absolute;inset:0;background:repeating-linear-gradient(90deg,transparent 0 calc(100%/18 - 2px),#000 calc(100%/18 - 2px) calc(100%/18))}
.xp p{margin:.45rem 0 0;font-size:.85rem;color:#6b4232}
/* page-turn buttons: sit at the bottom corner of a book page, same pixel look as the headings */
.page{display:flex;flex-direction:column}
.turn{margin:auto 0 0;padding-top:1.2rem;align-self:flex-end}.turn.prev{align-self:flex-start}
.crumbs{display:flex;flex-wrap:wrap;gap:12px;margin:1rem 3px .2rem}
.turn a,.crumbs a{display:inline-block;padding:.35rem .9rem;font:900 .95rem Monocraft,monospace;color:#f3e9dc;text-decoration:none;text-shadow:2px 2px #3e2418;
background:#8a5a44;box-shadow:inset 0 -4px #6b4232,0 -3px #3e2418,0 3px #3e2418,-3px 0 #3e2418,3px 0 #3e2418}
.turn a:hover,.turn a:focus-visible,.crumbs a:hover,.crumbs a:focus-visible{background:#9c6a52;outline:none}.turn a:active,.crumbs a:active{box-shadow:inset 0 4px #6b4232,0 -3px #3e2418,0 3px #3e2418,-3px 0 #3e2418,3px 0 #3e2418}"""

# Page flip between the leaderboard and players spreads (browsers with cross-page view transitions; others just change page).
# The styles come from the page being opened: players.html turns forward, index.html turns back. Player pages don't opt in.
FLIP = """@media(prefers-reduced-motion:no-preference){@view-transition{navigation:auto}}
.page:first-child{view-transition-name:left}.page:last-child{view-transition-name:right}
/* pages snap to their new size (the snapshots keep their shape), the cover resizes smoothly, the title swaps without overlapping */
main{view-transition-name:book}h1{view-transition-name:title}
::view-transition-group(left),::view-transition-group(right){animation:none}::view-transition-group(book){animation-duration:.6s}
::view-transition-old(title){animation:.15s ease-in both vt-out}::view-transition-new(title){animation:.15s .15s ease-out both vt-in}
@keyframes vt-out{to{opacity:0}}@keyframes vt-in{from{opacity:0}}
::view-transition-old(left),::view-transition-new(left),::view-transition-old(right),::view-transition-new(right){animation:none;mix-blend-mode:normal;backface-visibility:hidden}
@keyframes fold-left{to{transform:perspective(1600px) rotateY(-90deg)}}@keyframes unfold-left{from{transform:perspective(1600px) rotateY(90deg)}}
@keyframes fold-right{to{transform:perspective(1600px) rotateY(90deg)}}@keyframes unfold-right{from{transform:perspective(1600px) rotateY(-90deg)}}"""
# forward: the right page lifts off the spine and lands as the new left page
FLIP_FORWARD = FLIP + """
::view-transition-old(right){z-index:1;transform-origin:left center;animation:fold-left .3s ease-in forwards}
::view-transition-new(left){transform-origin:right center;animation:unfold-left .3s .3s ease-out both}
::view-transition-old(left){animation:vt-out .3s .3s ease-out both}"""
# back: the left page lifts off the spine and lands as the new right page
FLIP_BACK = FLIP + """
::view-transition-old(left){z-index:1;transform-origin:right center;animation:fold-right .3s ease-in forwards}
::view-transition-new(right){transform-origin:left center;animation:unfold-right .3s .3s ease-out both}
::view-transition-old(right){animation:vt-out .3s .3s ease-out both}"""


# Turns the UTC build time into "5 min ago" in the reader's browser; without JS the UTC time stays.
AGO_JS = """const t=document.querySelector("time"),ago=()=>{const m=Math.round((Date.now()-new Date(t.dateTime))/6e4);
t.textContent=m<1?"just now":m<60?m+" min ago":m<1440?Math.round(m/60)+" h ago":Math.round(m/1440)+" days ago"};ago();setInterval(ago,3e4);"""

# Fills the live box from live.json (copied from the Discord bot by each build). Hidden when the file is
# missing or older than 3 minutes, so a stopped bot never shows a stale "online". textContent only: no HTML injection.
# Green dot after the name of everyone online (from live.json); none when the file is missing or stale.
DOTS_JS = """const dots=d=>{const on=new Set(d&&d.online?d.players:[]);document.querySelectorAll("a[data-player]").forEach(a=>{
const o=on.has(a.dataset.player);a.classList.toggle("on",o);if(o)a.title="Online now";else a.removeAttribute("title")})};"""

# Pages without the live box just fetch live.json for the dots.
ONLINE_JS = DOTS_JS + """
async function online(){try{const r=await fetch("live.json",{cache:"no-store"});if(!r.ok)throw 0;const d=await r.json();
if(Date.now()-new Date(d.updated)>18e4)throw 0;dots(d)}catch(e){dots(null)}}online();setInterval(online,3e4);"""

LIVE_JS = DOTS_JS + """
const L=document.getElementById("live"),el=(t,x)=>{const e=document.createElement(t);e.textContent=x;return e},
dur=s=>{const m=Math.floor(s/60);return m>=60?Math.floor(m/60)+"h "+m%60+"m":m+"m"};
async function live(){try{const r=await fetch("live.json",{cache:"no-store"});if(!r.ok)throw 0;const d=await r.json();
if(Date.now()-new Date(d.updated)>18e4)throw 0;L.replaceChildren();L.classList.toggle("off",!d.online);
L.append(el("strong",d.online?"Server online":"Server offline"));
if(d.online)L.append(el("p",d.count?d.count+" online: "+d.players.join(", "):"Nobody playing right now"));
const t=Object.entries(d.today.players||{});if(t.length)L.append(el("p","Today: "+t.slice(0,5).map(([n,s])=>n+" "+dur(s)).join(", ")));L.hidden=false;dots(d)}catch(e){L.hidden=true;dots(null)}}
live();setInterval(live,3e4);"""


def ranked(players, key):
    """Highest first; ties broken by name so the page is stable between builds."""
    return sorted(players, key=lambda p: (-p[key], p["name"]))


def top_killers(players):
    """One (mob, player name, count) row per mob anyone has killed, highest count first."""
    best = {}
    for p in sorted(players, key=lambda p: p["name"]):
        for mob, count in p["kills"].items():
            if count > 0 and count > best.get(mob, (None, 0))[1]:
                best[mob] = (p["name"], count)
    rows = [(pretty(mob), name, count) for mob, (name, count) in best.items()]
    return sorted(rows, key=lambda r: (-r[2], r[0]))


def table(headers, rows, crown=None, links=None, heads=None):
    """rows sorted highest first. crown="most": rows tied for the highest value (if above 0) get a crown.
    links: player name -> page address; cells under a "Player" header become links.
    heads: player name -> head HTML, shown before the name inside the link."""
    links, heads = links or {}, heads or {}
    head = "".join("<th>{}</th>".format(h) for h in headers)
    top = None
    if crown == "most" and rows and rows[0][-1] > 0:
        top = rows[0][-1]
    def text(i, c):
        if headers[i] == "Player" and c in links:
            return '<a href="{}" data-player="{}">{}{}</a>'.format(escape(links[c]), escape(c), heads.get(c, ""), escape(c))
        return escape(c)

    body = "".join(
        "<tr>" + "".join('<td class="n">{:,}</td>'.format(c) if isinstance(c, (int, float))
                         else '<td class="top">{}</td>'.format(text(i, c)) if i == 0 and top is not None and row[-1] == top
                         else "<td>{}</td>".format(text(i, c))
                         for i, c in enumerate(row)) + "</tr>\n"
        for row in rows
    )
    return "<table><tr>{}</tr>\n{}</table>".format(head, body)


def boards(players):
    """(title, column headers, rows, crown) for every board. Shared by the page and stats.json."""
    return [
        ("Most play time", ["Player", "Hours"], [(p["name"], round(p["hours"], 1)) for p in ranked(players, "hours")], "most"),
        ("Most deaths", ["Player", "Deaths"], [(p["name"], p["deaths"]) for p in ranked(players, "deaths")], "most"),
        ("Longest alive right now", ["Player", "Hours"], [(p["name"], round(p["alive_hours"], 1)) for p in ranked(players, "alive_hours")], "most"),
        ("Most mob kills", ["Player", "Mob kills"], [(p["name"], p["mob_kills"]) for p in ranked(players, "mob_kills")], "most"),
        ("Most advancements", ["Player", "Advancements"], [(p["name"], p["advancements"]) for p in ranked(players, "advancements")], "most"),
        ("Most distance traveled", ["Player", "Blocks"], [(p["name"], p["distance_blocks"]) for p in ranked(players, "distance_blocks")], "most"),
        ("Top killer per mob", ["Mob", "Player", "Kills"], top_killers(players), None),
    ]


def render_stats_json(players, now=None):
    """The same boards as the page, as JSON for the Discord bot's /mc leaderboard and #1 alerts.
    Each row is [player, value], or [player, mob, kills] for the per-mob board.
    "firsts" says who got each milestone advancement first (see firsts())."""
    now = now or datetime.now(timezone.utc)
    out = []
    for title, headers, rows, _ in boards(players):
        if headers[0] == "Mob":  # bot shows the player first: [player, mob, kills]
            rows = [(name, mob, kills) for mob, name, kills in rows]
        out.append({"title": title, "unit": headers[-1].lower(), "rows": [list(r) for r in rows]})
    return json.dumps({"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "boards": out,
                       "firsts": firsts(players)}, indent=1) + "\n"


def firsts(players):
    """Who finished each FIRSTS advancement first: [{"key", "title", "player", "time"}], in FIRSTS order.
    Advancements nobody has yet are left out; the bot announces each one when it first shows up."""
    out = []
    for key, title in FIRSTS.items():
        done = [(p["milestones"][key], p["name"]) for p in players if key in p.get("milestones", {})]
        if done:
            when, name = min(done)
            out.append({"key": key, "title": title, "player": name,
                        "time": when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")})
    return out


def head(player, skins):
    """The player's head: cut from their downloaded skin (skins/<uuid>.png) if there is one, else the default head."""
    if player["uuid"] in skins:  # only UUIDs that passed the format check in skins.py get a file
        return '<span class="head" style="--skin:url(skins/{}.png)"></span>'.format(escape(player["uuid"]))
    return '<span class="head"></span>'


def player_path(player):
    """Where a player's own page lives, relative to index.html."""
    return "players/{}.html".format(player["uuid"])


def shell(title, heading, body, now, script, base="", toast="Leaderboard updated!", extra="", css="", badge=""):
    """The page around the boards: sky, title, the two-page book, and the "updated" toast."""
    site_url = os.environ.get("SITE_URL", "").rstrip("/")
    og_url = '<meta property="og:url" content="{}">\n'.format(escape(site_url + "/")) if site_url else ""
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta property="og:type" content="website">
<meta property="og:title" content="{title}">
<meta property="og:description" content="Minecraft server stats and leaderboards.">
{og_url}{base}<title>{title}</title>
<link rel="icon" href="{icon}">
<style>{css}</style>
</head>
<body>
{world}<h1>{badge}{heading}</h1>
<main>
{body}
</main>
<div class="status">
{extra}<aside class="toast"><span class="icon"></span><p><strong>{toast}</strong><br>
<time datetime="{iso}">{updated}</time></p></aside>
</div>
<script>{script}</script>
</body>
</html>
""".format(world=caves_html() + pig_html(), badge=badge, icon=FAVICON, base=base, og_url=og_url, title=escape(title), heading=escape(heading), css=CSS + "\n" + css, body=body, toast=toast, extra=extra, script=script,
           iso=now.strftime("%Y-%m-%dT%H:%MZ"), updated=now.strftime("%Y-%m-%d %H:%M UTC"))


def turn(href, label, side):
    """A page-turn button for the bottom of a book page; side is "prev" (left page) or "next" (right page)."""
    arrow = ("&#9664; {}", "{} &#9654;")[side == "next"].format(escape(label))
    return '<nav class="turn {}"><a href="{}">{}</a></nav>'.format(side, href, arrow)


def spread(left, right, left_end="", right_end=""):
    """Two book pages from lists of section HTML, with an optional page-turn button at the bottom of each."""
    return '<div class="page">\n{}\n</div>\n<div class="page">\n{}\n</div>'.format(
        "\n".join(left + [left_end]).strip(), "\n".join(right + [right_end]).strip())


def book(sections, left_end="", right_end="", left_extra=0):
    """Two book pages from (title, html) sections: fill the left page with about half the rows, the rest go right."""
    sizes = [max(1, html.count("<tr>")) + 2 for _, html in sections]  # +2 for the heading
    left, total, half = 0, left_extra, (sum(sizes) + left_extra) / 2  # left_extra: rows' worth of things above the first section
    while left < len(sections) - 1 and total + sizes[left] / 2 <= half:
        total += sizes[left]
        left += 1
    left = max(left, 1)
    html = ['<section><h2>{}</h2>\n{}</section>'.format(escape(title), t) for title, t in sections]
    return spread(html[:left], html[left:], left_end, right_end)


MOBS_SHOWN = 10  # the per-mob board grows with every new mob; past this the full list is on the Players spread


def render_page(players, now=None, skins=frozenset()):
    """Return the full HTML page. Every player and mob name is HTML-escaped. skins: UUIDs with a downloaded skin."""
    now = now or datetime.now(timezone.utc)
    links = {p["name"]: player_path(p) for p in players}
    heads = {p["name"]: head(p, skins) for p in players}
    sections = []
    for title, headers, rows, crown in boards(players):
        more = ""
        if title == "Top killer per mob" and len(rows) > MOBS_SHOWN:
            more = '\n<p class="more"><a href="players.html#mobs">+{} more mobs</a></p>'.format(len(rows) - MOBS_SHOWN)
            rows = rows[:MOBS_SHOWN]
        sections.append((title, table(headers, rows, crown=crown, links=links, heads=heads) + more))
    boards_html = ['<section><h2>{}</h2>\n{}</section>'.format(title, t) for title, t in sections]
    # Two book pages: first four boards on the left, the rest on the right; turn the page for the player list.
    body = spread(boards_html[:4], boards_html[4:], right_end=turn("players.html", "Players", "next"))
    return shell("Server leaderboard", "Server leaderboard", body, now, AGO_JS + "\n" + LIVE_JS,
                 extra='<aside class="live" id="live" hidden></aside>\n', css=FLIP_BACK)


def render_players_page(players, now=None, skins=frozenset()):
    """The next spread of the book: every player (A to Z, linking to their page) and server-wide totals."""
    now = now or datetime.now(timezone.utc)
    links = {p["name"]: player_path(p) for p in players}
    heads = {p["name"]: head(p, skins) for p in players}
    roster = sorted(players, key=lambda p: p["name"].lower())
    total = lambda key: sum(p[key] for p in players)
    totals = [
        ("Players", "{:,}".format(len(players))),
        ("Play time", duration(total("hours") * 72000)),
        ("Deaths", "{:,}".format(total("deaths"))),
        ("Mob kills", "{:,}".format(total("mob_kills"))),
        ("Advancements", "{:,}".format(total("advancements"))),
        ("Distance (blocks)", "{:,}".format(total("distance_blocks"))),
    ]
    sections = [
        ("Players", table(["Player", "Hours"], [(p["name"], round(p["hours"], 1)) for p in roster], links=links, heads=heads)
         if players else '<p class="empty">Nobody has played yet.</p>'),
        ("Server totals", kv_table(["Stat", "Total"], totals)),
    ]
    mobs = top_killers(players)
    if len(mobs) > MOBS_SHOWN:  # the leaderboard shows the top few and links here for the rest
        sections.append(("Top killer per mob", '<div id="mobs"></div>' + table(["Mob", "Player", "Kills"], mobs, links=links, heads=heads)))
    body = book(sections, left_end=turn("index.html", "Leaderboard", "prev"))
    return shell("Players - Server stats", "Players", body, now, AGO_JS + "\n" + ONLINE_JS, toast="Stats updated!", css=FLIP_FORWARD)


# Player page: the stats file's categories, in this order, with their headings and first column.
CATEGORIES = [
    ("minecraft:killed", "Mobs killed", "Mob"),
    ("minecraft:killed_by", "Killed by", "Mob"),
    ("minecraft:mined", "Blocks mined", "Block"),
    ("minecraft:crafted", "Items crafted", "Item"),
    ("minecraft:used", "Items used", "Item"),
    ("minecraft:broken", "Tools broken", "Item"),
    ("minecraft:picked_up", "Picked up", "Item"),
    ("minecraft:dropped", "Dropped", "Item"),
]


def pretty(key):
    """minecraft:diamond_ore -> Diamond Ore (the game's own capitalisation)"""
    return key.split(":", 1)[-1].replace("_", " ").title()


def duration(ticks):
    """Hours with one decimal, like the leaderboard: 18.0 hrs."""
    return "{:,.1f} hrs".format(ticks / 72000)  # 20 ticks/second * 3600


# What the game's statistics screen calls them (sentence case). Anything not listed gets a tidied-up name.
STAT_NAMES = {
    "jump": "Jumps", "leave_game": "Times quit", "total_world_time": "Time in world", "play_time": "Play time",
    "sneak_time": "Time sneaking", "time_since_death": "Time since death", "deaths": "Deaths", "mob_kills": "Mob kills",
    "player_kills": "Player kills", "damage_dealt": "Damage dealt", "damage_taken": "Damage taken",
    "animals_bred": "Animals bred", "fish_caught": "Fish caught", "traded_with_villager": "Villager trades",
    "talked_to_villager": "Talked to villagers", "enchant_item": "Items enchanted", "sleep_in_bed": "Times slept in a bed",
    "open_chest": "Chests opened", "open_enderchest": "Ender chests opened", "eat_cake_slice": "Cake slices eaten",
    "drop": "Items dropped", "raid_win": "Raids won", "raid_trigger": "Raids triggered", "bell_ring": "Bells rung",
    "interact_with_crafting_table": "Crafting table uses", "interact_with_furnace": "Furnace uses",
    "walk_one_cm": "Distance walked", "sprint_one_cm": "Distance sprinted", "swim_one_cm": "Distance swum",
    "crouch_one_cm": "Distance crouched", "climb_one_cm": "Distance climbed", "fall_one_cm": "Distance fallen",
    "fly_one_cm": "Distance flown", "aviate_one_cm": "Distance by elytra", "boat_one_cm": "Distance by boat",
    "horse_one_cm": "Distance by horse", "minecart_one_cm": "Distance by minecart", "pig_one_cm": "Distance by pig",
    "strider_one_cm": "Distance by strider", "walk_on_water_one_cm": "Distance walked on water",
    "walk_under_water_one_cm": "Distance walked under water",
}
HIDDEN_STATS = {"minecraft:time_since_rest"}  # only matters for phantoms; nobody wants to read it


def general_row(key, value):
    """One line of the custom stats: a friendly name, and the value in the unit a player would expect."""
    short = key.split(":", 1)[-1]
    name = STAT_NAMES.get(short) or pretty(key).lower().replace(" one cm", " distance").capitalize()
    if key.endswith("_one_cm"):
        return (name, "{:,} blocks".format(value // 100))
    if key.endswith("_time") or "time_since" in key:
        return (name, duration(value))
    if key.startswith("minecraft:damage_"):  # stored as tenths of a health point; a heart is 2 points
        return (name, "{:,.1f} hearts".format(value / 20))
    return (name, "{:,}".format(value))


def kv_table(headers, rows):
    """A table whose cells are already text; every column after the first is right-aligned and kept on one line."""
    head = "".join('<th class="n">{}</th>'.format(escape(h)) if i else "<th>{}</th>".format(escape(h)) for i, h in enumerate(headers))
    body = "".join("<tr>" + "".join('<td class="n">{}</td>'.format(escape(c)) if i else "<td>{}</td>".format(escape(c))
                                    for i, c in enumerate(row)) + "</tr>\n" for row in rows)
    return "<table><tr>{}</tr>\n{}</table>".format(head, body)


def rank(players, player, key):
    """1 + how many players beat this one on key (ties share a rank)."""
    return 1 + sum(1 for p in players if p[key] > player[key])


def xp_bar(done, total=ADVANCEMENTS_TOTAL):
    """The game's XP bar: the level number is advancements done, the bar fills toward all of them."""
    share = min(done / total, 1) if total else 0  # datapack advancements could push past the vanilla total
    return ('<div class="xp" role="progressbar" aria-label="Advancements completed" aria-valuemin="0" '
            'aria-valuemax="{total}" aria-valuenow="{done}"><b>{done}</b>'
            '<div class="xp-bar"><i style="width:{pct:.1f}%"></i></div>'
            '<p>{done} of {total} advancements ({whole}%)</p></div>').format(
        done=done, total=total, pct=share * 100, whole=int(share * 100))


def render_player_page(player, players, now=None, skins=frozenset()):
    """One player's own page: where they rank on each board, then every stat in their stats file."""
    now = now or datetime.now(timezone.utc)
    n = len(players)
    overview = [
        ("Play time", duration(player["hours"] * 72000), "hours"),
        ("Deaths", "{:,}".format(player["deaths"]), "deaths"),
        ("Mob kills", "{:,}".format(player["mob_kills"]), "mob_kills"),
        ("Advancements", "{:,}".format(player["advancements"]), "advancements"),
        ("Distance (blocks)", "{:,}".format(player["distance_blocks"]), "distance_blocks"),
    ]
    sections = [("Overview", kv_table(["Stat", "Value", "Rank"],
                                      [(label, value, "#{} of {}".format(rank(players, player, key), n)) for label, value, key in overview]))]
    stats = player.get("all_stats", {})
    custom = {k: v for k, v in stats.get("minecraft:custom", {}).items() if k not in HIDDEN_STATS}
    for key, title, first in CATEGORIES:
        counts = {k: v for k, v in stats.get(key, {}).items() if v > 0}
        if counts:
            rows = [(pretty(k), "{:,}".format(v)) for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))]
            sections.append((title, kv_table([first, "Count"], rows)))
    # the long general list goes last, so the book puts it on the right page under the shorter lists
    sections.append(("General", kv_table(["Stat", "Value"], sorted(general_row(k, v) for k, v in custom.items()))
                     if custom else '<p class="empty">Nothing yet.</p>'))
    top = ('<nav class="crumbs"><a href="index.html">&#9664; Leaderboard</a><a href="players.html">Players</a></nav>\n'
           + xp_bar(player["advancements"]) + "\n")
    body = book(sections, left_extra=5).replace('<div class="page">\n', '<div class="page">\n' + top, 1)
    # <base> makes the textures, fonts and links resolve from the site root, since this page sits in players/.
    return shell(player["name"] + " - Server stats", player["name"], body, now, AGO_JS,
                 base='<base href="../">\n', toast="Stats updated!", badge=head(player, skins))


def write_page(out_dir, html, name="index.html"):
    """Write out_dir/<name> via a temp file + rename, so readers never see a half-written file."""
    target = Path(out_dir) / name  # name may include a subfolder, e.g. players/<uuid>.html
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".{}-".format(target.stem), suffix=".tmp")  # same folder: rename stays atomic
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(html)
        os.chmod(tmp, 0o644)  # mkstemp makes 0600; the web server user must be able to read it
        os.replace(tmp, target)
    except BaseException:
        os.unlink(tmp)
        raise
