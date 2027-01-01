#!/usr/bin/env python3
"""Regenerate the year-scoped contribution snake.

Fetches the contribution calendar for `login` in `year` via the GitHub GraphQL
API (needs a token in GH_TOKEN or `gh auth token`), then writes
  github-contribution-grid-snake.svg        (light)
  github-contribution-grid-snake-dark.svg   (dark)
into the target directory.

Usage: python tools/gen_snake.py --year 2026 --out dist [--login elskyx]
"""
import argparse
import datetime
import json
import os
import subprocess
import urllib.request

PITCH = 16
CELL = 14
ORIGIN_X = 16
ORIGIN_Y = 16
COLS, ROWS = 53, 7
DURATION = 18.0  # seconds per loop
SNAKE_SEGMENTS = 5

THEMES = {
    "dark": {
        "empty": "#161b22",
        "colors": {1: "#4a1216", 2: "#7a1620", 3: "#a81a28", 4: "#c41e3a"},
        "snake": "#f2f0f3",
    },
    "light": {
        "empty": "#ebedef",
        "colors": {1: "#f2b3b9", 2: "#dd7f88", 3: "#b8303c", 4: "#c41e3a"},
        "snake": "#c41e3a",
    },
}

QUERY = """query($login:String!,$from:DateTime!,$to:DateTime!){
  user(login:$login){
    contributionsCollection(from:$from,to:$to){
      contributionCalendar{totalContributions weeks{contributionDays{contributionCount date}}}
    }
  }
}"""


def fetch_calendar(login, year):
    token = os.environ.get("GH_TOKEN") or subprocess.run(
        ["gh", "auth", "token"], capture_output=True, text=True
    ).stdout.strip()
    if not token:
        raise SystemExit("no GitHub token: set GH_TOKEN or run `gh auth login`")
    payload = json.dumps({
        "query": QUERY,
        "variables": {
            "login": login,
            "from": "%d-01-01T00:00:00Z" % year,
            "to": "%d-12-31T23:59:59Z" % year,
        },
    }).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "User-Agent": "elskyx-snake",
        },
    )
    data = json.loads(urllib.request.urlopen(req, timeout=60).read())
    if "errors" in data:
        raise SystemExit("graphql error: %s" % data["errors"])
    return data["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def build_grid(cal, year):
    days = [d for w in cal["weeks"] for d in w["contributionDays"]]
    start_weekday = (datetime.date(year, 1, 1).weekday() + 1) % 7  # Sunday = 0
    grid = [[0] * ROWS for _ in range(COLS)]
    for i, d in enumerate(days):
        c = (i + start_weekday) // 7
        r = (i + start_weekday) % 7
        if c < COLS:
            grid[c][r] = d["contributionCount"]
    return grid


def level(n):
    if n <= 0:
        return 0
    if n <= 10:
        return 1
    if n <= 20:
        return 2
    if n <= 35:
        return 3
    return 4


def cx(c):
    return ORIGIN_X + c * PITCH + (PITCH - CELL) / 2


def cy(r):
    return ORIGIN_Y + r * PITCH + (PITCH - CELL) / 2


def path_cells():
    path = []
    for r in range(ROWS):
        rng = range(COLS) if r % 2 == 0 else range(COLS - 1, -1, -1)
        for c in rng:
            path.append((c, r))
    return path


def build_svg(grid, theme, year):
    t = THEMES[theme]
    path = path_cells()
    n = len(path)
    pct = lambda i: i / (n - 1) * 100.0

    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 880 144" width="880" height="144" '
        'role="img" aria-label="%d GitHub contribution snake">' % year
    ]
    out.append("<style>")
    for i, (c, r) in enumerate(path):
        if grid[c][r] <= 0:
            continue
        col = t["colors"][level(grid[c][r])]
        p, p2 = pct(i), min(pct(i) + 0.5, 99.9)
        out.append(
            "@keyframes e%d{0%%,%.2f%%{fill:%s}%.2f%%,100%%{fill:%s}}"
            % (i, p, col, p2, t["empty"])
        )
    for s in range(SNAKE_SEGMENTS):
        kf = "".join(
            "%.2f%%{transform:translate(%.1fpx,%.1fpx)}"
            % (pct(i), cx(path[max(i - s, 0)][0]), cy(path[max(i - s, 0)][1]))
            for i in range(n)
        )
        out.append(
            "@keyframes sn%d{0%%{transform:translate(%.1fpx,%.1fpx)}%s}"
            % (s, cx(path[0][0]), cy(path[0][1]), kf)
        )
    out.append(".cell{shape-rendering:geometricPrecision;fill:%s}" % t["empty"])
    out.append(
        ".eat,.sn{animation-duration:%ss;animation-timing-function:linear;"
        "animation-iteration-count:infinite}" % DURATION
    )
    out.append("</style>")

    for c in range(COLS):
        for r in range(ROWS):
            out.append(
                '<rect class="cell" x="%.1f" y="%.1f" width="%d" height="%d" rx="3"/>'
                % (cx(c), cy(r), CELL, CELL)
            )
    for i, (c, r) in enumerate(path):
        if grid[c][r] <= 0:
            continue
        out.append(
            '<rect class="cell eat" x="%.1f" y="%.1f" width="%d" height="%d" rx="3" '
            'style="fill:%s;animation-name:e%d"/>'
            % (cx(c), cy(r), CELL, CELL, t["colors"][level(grid[c][r])], i)
        )
    out.append("<g>")
    for s in range(SNAKE_SEGMENTS - 1, -1, -1):
        size = CELL if s == 0 else CELL - 2 - s
        off = (CELL - size) / 2
        op = 1 if s == 0 else max(0.25, 0.85 - s * 0.12)
        out.append(
            '<rect class="sn" x="%.1f" y="%.1f" width="%d" height="%d" rx="%d" '
            'opacity="%.2f" style="fill:%s;animation-name:sn%d"/>'
            % (off, off, size, size, size // 2, op, t["snake"], s)
        )
    out.append("</g></svg>")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--login", default="elskyx")
    ap.add_argument("--year", type=int, default=datetime.date.today().year)
    ap.add_argument("--out", default="dist")
    args = ap.parse_args()

    cal = fetch_calendar(args.login, args.year)
    grid = build_grid(cal, args.year)
    os.makedirs(args.out, exist_ok=True)
    for theme, name in (
        ("light", "github-contribution-grid-snake.svg"),
        ("dark", "github-contribution-grid-snake-dark.svg"),
    ):
        p = os.path.join(args.out, name)
        with open(p, "w", encoding="utf-8") as f:
            f.write(build_svg(grid, theme, args.year))
        print(p)
    print("total contributions:", cal["totalContributions"])


if __name__ == "__main__":
    main()
