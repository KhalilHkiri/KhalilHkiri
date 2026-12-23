#!/usr/bin/env python3
"""Draws the profile SVGs in assets/. Standard library only.

  python scripts/render.py            fetch live data (needs GITHUB_TOKEN), then draw
  python scripts/render.py --offline  redraw from data.json
"""
import base64, datetime as dt, hashlib, json, math, os, pathlib, random, sys, textwrap, urllib.request
from xml.sax.saxutils import escape

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "assets"
CFG = json.loads((ROOT / "config.json").read_text("utf-8"))
SANS = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"
MONO = "ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono',monospace"
CARD, EDGE, GREEN, WHITE, GREY = "#151b23", "#1f2630", "#2ea043", "#f0f6fc", "#8b949e"

# ---------------------------------------------------------------- live data

def request(url, body=None):
    headers = {"User-Agent": "profile-readme"}
    if body is not None:
        headers["Authorization"] = "Bearer " + os.environ["GITHUB_TOKEN"]
        body = json.dumps(body).encode()
    with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=30) as r:
        return r.read(), r.headers.get_content_type()

def gql(query, **variables):
    res = json.loads(request("https://api.github.com/graphql", {"query": query, "variables": variables})[0])
    if not res.get("data"):
        raise SystemExit(f"GitHub API error: {res.get('errors')}")
    return res["data"]

def streaks(days):
    best = run = 0
    for d in days:
        run = run + 1 if d["contributionCount"] else 0
        best = max(best, run)
    # Today may simply not have a contribution yet, so it does not break a streak.
    tail = days[:-1] if days and not days[-1]["contributionCount"] else days
    cur = 0
    for d in reversed(tail):
        if not d["contributionCount"]:
            break
        cur += 1
    return cur, best

def fetch():
    u = gql("""query($l:String!){user(login:$l){
      followers{totalCount} pullRequests{totalCount}
      repositories(first:100,ownerAffiliations:OWNER,privacy:PUBLIC){totalCount nodes{stargazerCount}}
      contributionsCollection{totalCommitContributions contributionCalendar{totalContributions
        weeks{contributionDays{contributionCount contributionLevel weekday}}}}}}""", l=CFG["login"])["user"]
    cc = u["contributionsCollection"]
    weeks = cc["contributionCalendar"]["weeks"]
    cur, best = streaks([d for w in weeks for d in w["contributionDays"]])
    level = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
    grid = []
    for w in weeks[-26:]:
        col = [-1] * 7
        for d in w["contributionDays"]:
            col[d["weekday"]] = level[d["contributionLevel"]]
        grid.append(col)

    names = {n.lower() for n in CFG["commit_names"]}
    projects, commits, langs = [], [], {}
    for p in CFG["projects"]:
        owner, name = p["repo"].split("/")
        r = gql("""query($o:String!,$n:String!){repository(owner:$o,name:$n){
          isPrivate description forkCount primaryLanguage{name color}
          languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name color}}}
          defaultBranchRef{target{... on Commit{history(first:100){nodes{
            messageHeadline committedDate parents{totalCount} author{name user{login}}}}}}}}}""",
                o=owner, n=name)["repository"]
        if not r or r["isPrivate"]:  # never publish anything from a private repository
            projects.append({"repo": p["repo"], "description": p["description"], "forks": 0,
                             "language": "", "color": p["color"]})
            continue
        lang = r["primaryLanguage"] or {"name": "", "color": None}
        projects.append({"repo": p["repo"], "description": r["description"] or p["description"],
                         "forks": r["forkCount"], "language": lang["name"], "color": lang["color"] or p["color"]})
        for e in r["languages"]["edges"]:
            n = e["node"]
            size = langs.get(n["name"], (0,))[0] + e["size"]
            langs[n["name"]] = (size, n["color"] or "#8b949e")
        if r["defaultBranchRef"]:
            for c in r["defaultBranchRef"]["target"]["history"]["nodes"]:
                a = c["author"] or {}
                mine = (a.get("user") or {}).get("login", "").lower() == CFG["login"].lower()
                if (mine or (a.get("name") or "").lower() in names) and c["parents"]["totalCount"] < 2:
                    commits.append((c["committedDate"], c["messageHeadline"]))
    commits.sort(reverse=True)
    img, mime = request(f"https://github.com/{CFG['login']}.png?size=40")
    return {
        "followers": u["followers"]["totalCount"], "repositories": u["repositories"]["totalCount"],
        "stars": sum(n["stargazerCount"] for n in u["repositories"]["nodes"]),
        "commits": cc["totalCommitContributions"], "pull_requests": u["pullRequests"]["totalCount"],
        "current_streak": cur, "best_streak": best, "year": cc["contributionCalendar"]["totalContributions"],
        "grid": grid, "projects": projects, "recent_commits": [m for _, m in commits[:8]],
        "languages": [[n, c] for n, (s, c) in sorted(langs.items(), key=lambda x: -x[1][0])[:12]],
        "avatar": f"data:{mime};base64," + base64.b64encode(img).decode(),
    }

# ---------------------------------------------------------------- drawing

FONT = {k: v.split("/") for k, v in {
 "A": "01110/10001/10001/11111/10001/10001/10001", "B": "11110/10001/10001/11110/10001/10001/11110",
 "C": "01111/10000/10000/10000/10000/10000/01111", "D": "11110/10001/10001/10001/10001/10001/11110",
 "E": "11111/10000/10000/11110/10000/10000/11111", "F": "11111/10000/10000/11110/10000/10000/10000",
 "G": "01111/10000/10000/10011/10001/10001/01111", "H": "10001/10001/10001/11111/10001/10001/10001",
 "I": "11111/00100/00100/00100/00100/00100/11111", "J": "00111/00010/00010/00010/00010/10010/01100",
 "K": "10001/10010/10100/11000/10100/10010/10001", "L": "10000/10000/10000/10000/10000/10000/11111",
 "M": "10001/11011/10101/10101/10001/10001/10001", "N": "10001/11001/10101/10011/10001/10001/10001",
 "O": "01110/10001/10001/10001/10001/10001/01110", "P": "11110/10001/10001/11110/10000/10000/10000",
 "Q": "01110/10001/10001/10001/10101/10010/01101", "R": "11110/10001/10001/11110/10100/10010/10001",
 "S": "01111/10000/10000/01110/00001/00001/11110", "T": "11111/00100/00100/00100/00100/00100/00100",
 "U": "10001/10001/10001/10001/10001/10001/01110", "V": "10001/10001/10001/10001/10001/01010/00100",
 "W": "10001/10001/10001/10101/10101/11011/10001", "X": "10001/10001/01010/00100/01010/10001/10001",
 "Y": "10001/10001/01010/00100/00100/00100/00100", "Z": "11111/00001/00010/00100/01000/10000/11111",
 "0": "01110/10001/10011/10101/11001/10001/01110", "1": "00100/01100/00100/00100/00100/00100/01110",
 "2": "01110/10001/00001/00110/01000/10000/11111", "3": "11110/00001/00001/01110/00001/00001/11110",
 "4": "10010/10010/10010/11111/00010/00010/00010", "5": "11111/10000/11110/00001/00001/10001/01110",
 "6": "01110/10000/10000/11110/10001/10001/01110", "7": "11111/00001/00010/00100/01000/01000/01000",
 "8": "01110/10001/10001/01110/10001/10001/01110", "9": "01110/10001/10001/01111/00001/00001/01110",
 ">": "10000/01000/00100/00010/00100/01000/10000", "-": "00000/00000/00000/11111/00000/00000/00000",
}.items()}

def pixels(rows, x, y, s, fill, extra=""):
    d = []
    for j, row in enumerate(rows):
        i = 0
        while i < len(row):
            if row[i] == "1":
                n = i
                while n < len(row) and row[n] == "1":
                    n += 1
                d.append(f"M{x+i*s:g} {y+j*s:g}h{(n-i)*s:g}v{s:g}h{-(n-i)*s:g}z")
                i = n
            i += 1
    return f'<path fill="{fill}" d="{"".join(d)}" {extra}/>'

def ptext(t, x, y, s, fill):
    return "".join(pixels(FONT[c], x + i * 6 * s, y, s, fill) for i, c in enumerate(t.upper()) if c in FONT)

def rect(x, y, w, h, fill, extra=""):
    return f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" fill="{fill}" {extra}/>'

def text(t, x, y, size, fill, font=SANS, weight=400, extra=""):
    return f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill}" font-family="{font}" font-weight="{weight}" {extra}>{escape(str(t))}</text>'

def cut(t, n):
    return t if len(t) <= n else t[:n - 1].rstrip() + "…"

def save(name, w, h, title, body, style="", card=True):
    bg = f'<rect x=".5" y=".5" width="{w-1}" height="{h-1}" rx="12" fill="{CARD}" stroke="{EDGE}"/>' if card else ""
    css = f"<style>{style}@media(prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>" if style else ""
    (OUT / name).write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img">'
        f"<title>{escape(title)}</title>{css}{bg}{body}</svg>\n", "utf-8")

def c(x, y, w, h, fill, extra=""):
    """A rectangle in scene cells of 4 px."""
    return rect(x * 4, y * 4, w * 4, h * 4, fill, extra)

def room(d):
    s = [c(0, 0, 210, 84, "#1b2030")]
    s += [c(x, 0, 8, 84, "#1f2436") for x in range(0, 210, 16)]
    # floor
    s += [c(0, 84, 210, 23, "#3a2a24"), c(0, 84, 210, 2, "#573725")]
    for j, y in enumerate((91, 97, 103)):
        s.append(c(0, y, 210, 1, "#30221d"))
        s += [c(x, y, 2, 1, "#3a2a24") for x in range(40 - j * 4, 210, 43)]
    # window
    s += [c(8, 12, 49, 40, "#10141c"), c(10, 14, 45, 36, "#7cc0ff")]
    s += [c(42, 19, 8, 8, "#ffd54a"), c(41, 20, 10, 6, "#ffd54a")]
    s.append('<g clip-path="url(#win)"><g class="cloud">' + c(0, 20, 9, 2, "#fff") + c(2, 18, 4, 2, "#fff")
             + c(-16, 38, 11, 2, "#fff") + c(-13, 36, 5, 2, "#fff") + "</g></g>")
    s += [c(31, 14, 2, 36, "#10141c"), c(10, 31, 45, 2, "#10141c"), c(5, 52, 55, 3, "#6b4a30")]
    # name sign
    name = CFG["name"].upper()
    px = min(4, 284 / (len(name) * 6 - 1))
    s += [c(64, 9, 77, 13, "#10141c"), c(65, 10, 75, 11, "#f4e9d6")]
    s.append(ptext(name, 410 - (len(name) * 6 - 1) * px / 2, 62 - 3.5 * px, px, "#2b1d17"))
    # clock
    s += [f'<circle cx="732" cy="60" r="27" fill="#f4e9d6" stroke="#10141c" stroke-width="5"/>',
          '<path d="M720 53L732 60L750 49" fill="none" stroke="#2b1d17" stroke-width="3.5"/>']
    # plant
    s += [c(39, 60, 2, 16, "#2ea043"), c(41, 62, 7, 3, "#2ea043"), c(34, 64, 5, 3, "#2ea043"),
          c(41, 68, 7, 3, "#238636"), c(32, 69, 7, 3, "#238636"),
          c(34, 76, 12, 10, "#9b5a3a"), c(33, 75, 14, 2, "#7d472d")]
    # desk
    s += [c(66, 69, 3, 16, "#573725"), c(144, 69, 3, 16, "#573725"),
          c(63, 63, 88, 4, "#6b4a30"), c(63, 67, 88, 2, "#573725")]
    # monitor
    s += [c(78, 27, 57, 34, "#3b4252"), c(80, 29, 53, 30, "#0b1a33"), c(92, 61, 30, 2, "#333a49"),
          c(99, 63, 15, 1, "#4b5468")]
    lines = [(cut("- " + m, 38), "#5fd08a") for m in d["recent_commits"]] or [("no recent public commits", "#5fd08a")]
    lines = [("$ git log --oneline", "#c9d1d9")] + lines
    lines += [("", "#fff")]
    step, view = 14, 120
    loop = len(lines) * step
    scroll = loop > view
    reps = 2 + view // loop if scroll else 1
    s.append('<g clip-path="url(#scr)"><g class="log">' if scroll else '<g clip-path="url(#scr)"><g>')
    for r in range(reps):
        for i, (t, col) in enumerate(lines):
            if t:
                s.append(text(t, 326, 130 + r * loop + i * step, 8.6, col, MONO))
    s.append("</g></g>")
    # lamp
    s += [c(70, 38, 2, 25, "#5a5f69"), '<path d="M272 152H320L356 252H240z" fill="#ffd866" opacity=".13"/>',
          c(67, 33, 13, 5, "#f2cc60")]
    # mug
    s += [c(131, 56, 6, 7, "#ddd5c7"), c(137, 58, 2, 3, "#ddd5c7")]
    s += [c(133, 52, 1, 2, "#aeb6c2", 'class="st"'), c(135, 50, 1, 2, "#aeb6c2", 'class="st b"')]
    # chair
    s += [c(118, 58, 3, 15, "#2d333b"), c(105, 71, 17, 3, "#2d333b"), c(112, 74, 2, 12, "#2d333b")]
    # shelves, one book per language
    for y in (42, 59):
        s += [c(162, y, 42, 2, "#6b4a30"), c(162, y + 2, 42, 1, "#573725")]
    for i, (lang, col) in enumerate(d["languages"][:12]):
        row, k = divmod(i, 6)
        h = (13, 12, 13, 11, 12, 13)[(i * 5 + row) % 6]
        x, y = 163 + k * 6.5, (42, 59)[row] - h
        lum = sum(int(col[j:j + 2], 16) * f for j, f in ((1, .299), (3, .587), (5, .114)))
        s += [c(x, y, 6, h, col), c(x, y, .5, h, "#000", 'opacity=".25"')]
        fs = min(9, (h * 4 - 6) / (max(len(lang), 1) * .62))
        cx, cy = x * 4 + 13, (y + h / 2) * 4
        s.append(text(lang, cx, cy, f"{fs:.1f}", "#10141c" if lum > 150 else "#fff", MONO, 700,
                      f'text-anchor="middle" dominant-baseline="central" transform="rotate(-90 {cx:g} {cy:g})"'))
    # cat
    s += [c(162, 84, 7, 2, "#c98240"), '<g class="cat">' + c(168, 80, 15, 6, "#e8a55c") + c(170, 82, 9, 1, "#c98240") + "</g>",
          c(179, 77, 6, 6, "#e8a55c"), c(179, 76, 2, 2, "#c98240"), c(183, 76, 2, 2, "#c98240"),
          c(180, 80, 1, .5, "#5a3a1e"), c(183, 80, 1, .5, "#5a3a1e")]
    s += [f'<g class="z{k}">{pixels(FONT["Z"], 742 + k*14, 290 - k*16, 2 + k*.4, "#6e7a90")}</g>' for k in range(2)]
    style = (f".log{{animation:log {len(lines)*2.2:.0f}s linear infinite}}@keyframes log{{to{{transform:translateY(-{loop}px)}}}}"
             ".cloud{animation:cl 40s linear infinite}@keyframes cl{from{transform:translateX(20px)}to{transform:translateX(300px)}}"
             ".st{opacity:.5;animation:st 3s ease-in-out infinite}.b{animation-delay:1.5s}"
             "@keyframes st{0%{opacity:0;transform:translateY(4px)}50%{opacity:.6}100%{opacity:0;transform:translateY(-8px)}}"
             ".cat{transform-origin:0 344px;animation:cat 3.6s ease-in-out infinite}@keyframes cat{50%{transform:scaleY(1.06)}}"
             ".z0,.z1{opacity:.7;animation:z 3.6s ease-in-out infinite}.z1{animation-delay:1.2s}"
             "@keyframes z{0%,100%{opacity:.1}50%{opacity:.9}}")
    defs = ('<defs><clipPath id="r"><rect width="840" height="428" rx="14"/></clipPath>'
            '<clipPath id="scr"><rect x="320" y="118" width="212" height="116"/></clipPath>'
            '<clipPath id="win"><rect x="40" y="56" width="180" height="144"/></clipPath></defs>')
    save("room.svg", 840, 428, f"Pixel-art room of {CFG['name']}", defs + '<g clip-path="url(#r)">' + "".join(s) + "</g>", style, False)

def about(d):
    b = ptext("> about", 34, 38, 2, GREEN)
    b += text(CFG["name"], 34, 100, 30, WHITE, weight=700) + text(CFG["tagline"], 34, 133, 17, "#c9d1d9", weight=600)
    def n(k, one, many):
        return f"{k} {one if k == 1 else many}"
    b += text(" · ".join((n(d["followers"], "follower", "followers"), n(d["repositories"], "repository", "repositories"),
                          "★ " + n(d["stars"], "star", "stars"))), 34, 183, 12.5, GREY, MONO)
    b += rect(692, 54, 120, 120, "#0d1117", f'stroke="{WHITE}" stroke-width="3"')
    b += f'<image x="699" y="61" width="106" height="106" href="{d["avatar"]}" preserveAspectRatio="xMidYMid slice" style="image-rendering:pixelated"/>'
    save("about.svg", 840, 220, f"About {CFG['name']}: {CFG['tagline']}", b)

def stats(d):
    b = ""
    items = [(d["commits"], "commits"), (d["pull_requests"], "pull reqs"), (d["stars"], "stars"), (f"{d['best_streak']}D", "best streak")]
    for i, (v, label) in enumerate(items):
        b += ptext(str(v), 28 + i * 204, 16, 4, WHITE) + ptext(label, 28 + i * 204, 53, 2, GREY)
    save("stats.svg", 840, 80, ", ".join(f"{v} {l}" for v, l in items), b)

def heading():
    b = ptext("> projects", 2, 8, 3.4, GREEN)
    b += '<path d="M222 20H838" stroke="#6e7681" stroke-opacity=".45" stroke-width="2" stroke-dasharray="6 6"/>'
    save("projects.svg", 840, 40, "Projects", b, card=False)

def shade(col, f):
    return "#" + "".join(f"{int(int(col[i:i+2], 16) * f):02x}" for i in (1, 3, 5))

def project(i, p):
    name = p["repo"].split("/")[1]
    rnd = random.Random(int(hashlib.sha256(name.lower().encode()).hexdigest(), 16))
    rows = []  # mirrored 11 x 11 creature, denser near its centre
    for y in range(11):
        half = [rnd.random() < 1.15 - math.hypot((5 - x) * .95, y - 5) / 6.2 for x in range(6)]
        rows.append("".join("1" if v else "0" for v in half + half[4::-1]))
    rows[4] = rows[4][:3] + "0" + rows[4][4:7] + "0" + rows[4][8:]  # eyes
    b = rect(14, 32, 96, 96, shade(p["color"], .42), 'rx="6"') + pixels(rows, 23.5, 41.5, 7, p["color"])
    b += text(cut(name, 23), 126, 45, 14, WHITE, MONO, 700)
    for k, line in enumerate(textwrap.wrap(p["description"], 36, max_lines=3, placeholder="…")):
        b += text(line, 126, 68 + k * 18, 13, GREY)
    b += pixels(["10001", "10001", "01110", "00100", "00100", "00100"], 126, 134, 2, GREEN) + ptext(str(p["forks"]), 146, 133, 2, GREEN)
    if p["language"]:
        b += text(p["language"], 394, 146, 12, GREY, extra='text-anchor="end"')
        x = 394 - len(p["language"]) * 6.9 - 18
        b += pixels(["0110", "1111", "1111", "0110"], x, 136, 3, p["color"])
    save(f"project-{i}.svg", 411, 162, f"{name}: {p['description']}", b)

def activity(d):
    b = ptext("> activity", 34, 38, 2, GREEN)
    cols = ["#1f2630", "#0e4429", "#006d32", "#26a641", "#39d353"]
    for x, col in enumerate(d["grid"]):
        for y, v in enumerate(col):
            if v >= 0:
                b += rect(34 + x * 15.3, 82 + y * 15.3, 12.8, 12.8, cols[v], 'rx="2"')
    def days(n):
        return f"{n} day" + ("" if n == 1 else "s")
    for k, (l, v) in enumerate((("CURRENT STREAK", days(d["current_streak"])), ("BEST STREAK", days(d["best_streak"])), ("THIS YEAR", d["year"]))):
        b += text(l, 496, 87 + k * 53, 10.5, GREY, MONO, extra='letter-spacing="1"') + text(v, 496, 112 + k * 53, 23, WHITE, weight=700)
    save("activity.svg", 840, 250, f"{d['year']} contributions in the past year, best streak {days(d['best_streak'])}", b)

def main():
    path = ROOT / "data.json"
    if "--offline" in sys.argv:
        d = json.loads(path.read_text("utf-8"))
    else:
        d = fetch()
        path.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", "utf-8")
    OUT.mkdir(exist_ok=True)
    room(d); about(d); stats(d); heading(); activity(d)
    for i, p in enumerate(d["projects"], 1):
        project(i, p)

if __name__ == "__main__":
    main()
