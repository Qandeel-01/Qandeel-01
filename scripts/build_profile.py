#!/usr/bin/env python3
"""Generate the monochrome, spatial-themed SVG cards for Qandeel-01's GitHub README.

Palette: black + grayscale, with ONE accent colour (ACCENT). Change ACCENT to re-theme everything.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import random
import re
import urllib.error
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

USERNAME = "Qandeel-01"
ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
CACHE_PATH = ROOT_DIR / "scripts" / "snapshot.json"

ACCENT = "#FACC15"  # the single contrast colour

THEME = {
    "bg": "#0A0A0A",
    "surface": "#111111",
    "surface_alt": "#161616",
    "border": "#262626",
    "border_subtle": "#1C1C1C",
    "dots": "#1E1E1E",
    "text": "#F5F5F5",
    "text_soft": "#D4D4D4",
    "text_muted": "#A3A3A3",
    "text_dim": "#6B6B6B",
    "faint": "#3A3A3A",
    "accent": ACCENT,
    "on_accent": "#0A0A0A",
    "heat": ["#161616", "#333333", "#5E5E5E", "#A3A3A3", ACCENT],
}

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
FONT_MONO = "ui-monospace, 'SFMono-Regular', 'SF Mono', Menlo, Consolas, monospace"

# Languages are ranked, not hued: brightest = largest share.
LANG_SHADES = ["#F5F5F5", "#A3A3A3", "#5E5E5E"]

OS_PRS = [
    ("leafmap", "PR #1343"),
    ("segment-geospatial", "PR #546"),
    ("earthaccess", "PR #1398"),
]

PROJECTS = [
    ("SIGMA", True, "Geodetic WiFi indoor localization via multipath & error ellipses"),
    ("BLACK-SKY-SENTINEL", False, "Real-time satellite risk intelligence & orbital web dashboard"),
    ("BUILDING FOOTPRINT ML", False, "Semantic segmentation on GeoTIFF imagery (TensorFlow / GDAL)"),
    ("ML CROP YIELD", False, "Agricultural sensor feature engineering & classification pipeline"),
    ("ATHIRE", False, "Full-stack job portal with REST API & JWT auth (React / Node)"),
    ("PY-RUNNER", False, "Lightweight 2D Python game engine with scene & sprite loop"),
]

TECH_ROWS = [
    ["Python", "JavaScript", "TypeScript", "HTML", "CSS", "Jupyter"],
    ["GDAL", "QGIS", "Earth Engine", "leafmap", "segment-geospatial", "earthaccess", "GeoTIFF"],
    ["TensorFlow", "PyTorch", "SAM", "NeRF", "React", "Node.js", "Docker", "Git"],
]

HOME = (30.37, 69.35)  # lat, lon pin on the locator globe

MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTH_FULL = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
]


def esc(value: object) -> str:
    return escape(str(value), {'"': "&quot;", "'": "&apos;"})


def http_get(url: str, headers: dict[str, str] | None = None) -> str:
    req_headers = {"User-Agent": "qandeel-profile-builder"}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=25) as resp:
        return resp.read().decode("utf-8")


def http_graphql(query: str, variables: dict[str, object], token: str) -> dict:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "qandeel-profile-builder",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL error: {data['errors']}")
    return data["data"]


def fetch_contributions_graphql(username: str, token: str) -> tuple[list[dict], int]:
    query = """
    query($login: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
                contributionLevel
              }
            }
          }
        }
      }
    }
    """
    level_map = {
        "NONE": 0,
        "FIRST_QUARTILE": 1,
        "SECOND_QUARTILE": 2,
        "THIRD_QUARTILE": 3,
        "FOURTH_QUARTILE": 4,
    }
    data = http_graphql(query, {"login": username}, token)
    cal = data["user"]["contributionsCollection"]["contributionCalendar"]
    days: list[dict] = []
    for week in cal["weeks"]:
        for day in week["contributionDays"]:
            days.append(
                {
                    "date": day["date"],
                    "count": int(day["contributionCount"]),
                    "level": level_map.get(day["contributionLevel"], 0),
                }
            )
    return days, int(cal["totalContributions"])


def fetch_contributions_html(username: str) -> tuple[list[dict], int]:
    html = http_get(
        f"https://github.com/users/{username}/contributions",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    tip_by_id: dict[str, str] = {}
    for cid, text in re.findall(r'<tool-tip[^>]*for="([^"]+)"[^>]*>([^<]+)</tool-tip>', html):
        tip_by_id[cid] = text.strip()

    days: list[dict] = []
    for tag in re.findall(r"<td\b[^>]*data-date=\"[^\"]+\"[^>]*>", html):
        date_m = re.search(r'data-date="([^"]+)"', tag)
        id_m = re.search(r'id="([^"]+)"', tag)
        lvl_m = re.search(r'data-level="(\d+)"', tag)
        if not (date_m and id_m):
            continue
        tip = tip_by_id.get(id_m.group(1), "")
        cnt_m = re.search(r"(\d[\d,]*)\s+contribution", tip)
        count = int(cnt_m.group(1).replace(",", "")) if cnt_m else 0
        level = int(lvl_m.group(1)) if lvl_m else 0
        days.append({"date": date_m.group(1), "count": count, "level": level})

    days.sort(key=lambda d: d["date"])
    total_m = re.search(r"(\d[\d,]*)\s+contributions?\s+in the last year", html)
    year_total = int(total_m.group(1).replace(",", "")) if total_m else sum(d["count"] for d in days)
    return days, year_total


def fetch_repo_stats(username: str, token: str | None) -> dict:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    user = json.loads(http_get(f"https://api.github.com/users/{username}", headers=headers))
    repos = json.loads(
        http_get(f"https://api.github.com/users/{username}/repos?per_page=100&type=owner", headers=headers)
    )

    lang_sizes: dict[str, int] = {}
    stars = 0
    for repo in repos:
        if repo.get("fork"):
            continue
        stars += int(repo.get("stargazers_count", 0))
        lang = repo.get("language")
        if lang:
            lang_sizes[lang] = lang_sizes.get(lang, 0) + max(int(repo.get("size", 1)), 1)

    total_size = sum(lang_sizes.values()) or 1
    top_langs = [
        {"name": name, "pct": round(size * 100 / total_size, 1)}
        for name, size in sorted(lang_sizes.items(), key=lambda x: -x[1])[:3]
    ]

    return {
        "public_repos": int(user.get("public_repos", len(repos))),
        "followers": int(user.get("followers", 0)),
        "stars": stars,
        "top_langs": top_langs,
    }


def collect_data(username: str, offline: bool) -> dict:
    if offline and CACHE_PATH.exists():
        return json.loads(CACHE_PATH.read_text(encoding="utf-8"))

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    try:
        days, year_total = [], 0
        if token:
            try:
                days, year_total = fetch_contributions_graphql(username, token)
            except (urllib.error.URLError, RuntimeError, KeyError, TypeError) as exc:
                print(f"[warn] GraphQL fetch failed ({exc}); falling back to HTML calendar.")
        if not days:
            days, year_total = fetch_contributions_html(username)
        repo_stats = fetch_repo_stats(username, token)
        payload = {
            "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
            "username": username,
            "year_total": year_total,
            "days": days,
            "repo_stats": repo_stats,
        }
        CACHE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return payload
    except (urllib.error.URLError, TimeoutError, RuntimeError) as exc:
        if CACHE_PATH.exists():
            print(f"[warn] Live fetch failed ({exc}); using cached snapshot.")
            return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        raise


def compute_metrics(payload: dict) -> dict:
    days = payload["days"]
    month_totals: dict[str, int] = {}
    for d in days:
        ym = d["date"][:7]
        month_totals[ym] = month_totals.get(ym, 0) + d["count"]

    best_ym, best_month_count = max(month_totals.items(), key=lambda x: x[1])
    y_str, m_str = best_ym.split("-")
    best_month_label = f"{MONTH_FULL[int(m_str) - 1]} {y_str}"

    best_day = max(days, key=lambda d: d["count"])
    bd = dt.date.fromisoformat(best_day["date"])
    best_day_label = f"{bd.day} {MONTH_ABBR[bd.month - 1]} {bd.year}"

    # Group into Sunday-aligned weeks for the last 26 weeks (~6 months)
    parsed = [(dt.date.fromisoformat(d["date"]), d["count"], d["level"]) for d in days]
    # Find the Sunday of the first week in a 26-week trailing window
    last_date = parsed[-1][0]
    last_sunday = last_date - dt.timedelta(days=(last_date.weekday() + 1) % 7)
    start_sunday = last_sunday - dt.timedelta(weeks=25)

    lookup = {d: (c, l) for d, c, l in parsed}
    weeks: list[list[dict]] = []
    six_month_total = 0
    active_6m = 0
    total_cells_6m = 0

    for w in range(26):
        col: list[dict] = []
        for r in range(7):
            cur = start_sunday + dt.timedelta(days=w * 7 + r)
            if cur > last_date:
                col.append({"date": cur.isoformat(), "count": None, "level": 0})
            else:
                cnt, lvl = lookup.get(cur, (0, 0))
                six_month_total += cnt
                total_cells_6m += 1
                if cnt > 0:
                    active_6m += 1
                col.append({"date": cur.isoformat(), "count": cnt, "level": lvl})
        weeks.append(col)

    # Current streak and longest streak in the trailing year
    streak = 0
    idx = len(parsed) - 1
    if idx >= 0 and parsed[idx][1] == 0:
        idx -= 1
    while idx >= 0 and parsed[idx][1] > 0:
        streak += 1
        idx -= 1

    longest_streak = 0
    run = 0
    for _, cnt, _ in parsed:
        if cnt > 0:
            run += 1
            longest_streak = max(longest_streak, run)
        else:
            run = 0

    gen_dt = dt.date.fromisoformat(payload["generated_at"])
    gen_label = f"{gen_dt.day} {MONTH_ABBR[gen_dt.month - 1]} {gen_dt.year}"

    return {
        "year_total": payload["year_total"],
        "best_month_count": best_month_count,
        "best_month_label": best_month_label,
        "best_day_count": best_day["count"],
        "best_day_label": best_day_label,
        "six_month_total": six_month_total,
        "active_6m": active_6m,
        "total_cells_6m": total_cells_6m,
        "streak": streak,
        "longest_streak": longest_streak,
        "weeks": weeks,
        "gen_label": gen_label,
        "repo_stats": payload["repo_stats"],
        "recent": [(d["date"], d["count"]) for d in days[-42:]],
    }


# ---------------------------------------------------------------------------
# Drawing helpers
# ---------------------------------------------------------------------------

def iso_pt(
    u: float,
    v: float,
    z: float,
    cx: float,
    cy: float,
    ux: float = 14.5,
    uy: float = 5.2,
    vx: float = 18.0,
    vy: float = 7.2,
) -> tuple[float, float]:
    """Project (u, v, z) into 2D isometric coordinates."""
    return (cx + u * ux - v * vx, cy + u * uy + v * vy - z)


def fmt_pts(pts: list[tuple[float, float]]) -> str:
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)


def gray(t: float, lo: int = 0x22, hi: int = 0xD4) -> str:
    t = min(max(t, 0.0), 1.0)
    g = int(round(lo + (hi - lo) * t))
    return f"#{g:02X}{g:02X}{g:02X}"


def svg_open(width: int, height: int, title: str) -> str:
    return (
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" fill="none" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{esc(title)}">'
    )


def card_shell(width: int, height: int, title: str, pattern_id: str) -> list[str]:
    return [
        svg_open(width, height, title),
        "  <defs>",
        f'    <pattern id="{pattern_id}" width="22" height="22" patternUnits="userSpaceOnUse">',
        f'      <circle cx="2" cy="2" r="0.75" fill="{THEME["dots"]}"/>',
        "    </pattern>",
        "  </defs>",
        f'  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="14" '
        f'fill="{THEME["bg"]}" stroke="{THEME["border"]}" stroke-width="1.5"/>',
        f'  <rect x="1.5" y="1.5" width="{width - 3}" height="{height - 3}" rx="13" '
        f'fill="url(#{pattern_id})" opacity="0.8"/>',
    ]


def reticle(x: float, y: float, size: float = 4.5, color: str = "#3A3A3A") -> str:
    return (
        f'<g stroke="{color}" stroke-width="1">'
        f'<line x1="{x - size:.1f}" y1="{y:.1f}" x2="{x + size:.1f}" y2="{y:.1f}"/>'
        f'<line x1="{x:.1f}" y1="{y - size:.1f}" x2="{x:.1f}" y2="{y + size:.1f}"/>'
        "</g>"
    )


def corner_reticles(w: int, h: int) -> list[str]:
    return ["  " + reticle(rx, ry) for rx, ry in [(16, 16), (w - 16, 16), (16, h - 16), (w - 16, h - 16)]]


def card_title(text: str, meta: str, w: int) -> list[str]:
    return [
        f'  <text x="30" y="38" font-family="{FONT_MONO}" font-size="15" font-weight="700" '
        f'letter-spacing="0.4" fill="{THEME["text"]}">{text}</text>',
        f'  <text x="{w - 30}" y="37" text-anchor="end" font-family="{FONT_MONO}" font-size="10" '
        f'letter-spacing="1.2" fill="{THEME["text_dim"]}">{esc(meta)}</text>',
    ]


def chip_width(label: str) -> int:
    return int(len(label) * 7.25 + 34)


def chip(x: float, y: float, label: str, highlight: bool = False, h: int = 28) -> list[str]:
    w = chip_width(label)
    sq = THEME["accent"] if highlight else "#5E5E5E"
    return [
        f'  <rect x="{x:.1f}" y="{y:.1f}" width="{w}" height="{h}" rx="5" fill="{THEME["surface"]}" '
        f'stroke="{THEME["border"]}" stroke-width="1"/>',
        f'  <rect x="{x + 12:.1f}" y="{y + h / 2 - 3:.1f}" width="6" height="6" fill="{sq}"/>',
        f'  <text x="{x + 25:.1f}" y="{y + h / 2 + 3.6:.1f}" font-family="{FONT_MONO}" font-size="10.5" '
        f'font-weight="700" letter-spacing="1.2" fill="{THEME["text"]}">{esc(label.upper())}</text>',
    ]


# ---------------------------------------------------------------------------
# Hero: monochrome ridgeline terrain with a winding accent river
# ---------------------------------------------------------------------------

def build_hero_svg() -> str:
    w, h = 900, 320
    out = card_shell(w, h, "Welcome to Qandeel's GitHub — Geoinformatics & Geospatial AI", "dots-hero")
    out += [
        "  <defs>",
        f'    <clipPath id="hero-clip"><rect x="1.5" y="1.5" width="{w - 3}" height="{h - 3}" rx="13"/></clipPath>',
        '    <linearGradient id="hero-haze" x1="0" y1="0" x2="0" y2="1">',
        f'      <stop offset="0" stop-color="{THEME["bg"]}" stop-opacity="0"/>',
        '      <stop offset="1" stop-color="#1A1A1A" stop-opacity="0.9"/>',
        "    </linearGradient>",
        "  </defs>",
        '  <g clip-path="url(#hero-clip)">',
    ]

    horizon = 168.0
    rng = random.Random(42)
    for _ in range(46):
        sx, sy = rng.uniform(20, w - 20), rng.uniform(14, horizon - 18)
        r = rng.choice([0.6, 0.6, 0.8, 1.1])
        out.append(f'    <circle cx="{sx:.1f}" cy="{sy:.1f}" r="{r}" fill="{gray(rng.uniform(0.1, 0.45))}"/>')

    # Haze band just above the horizon
    out.append(f'    <rect x="0" y="{horizon - 50}" width="{w}" height="52" fill="url(#hero-haze)"/>')

    # Orbit arc + animated satellite
    orbit = f"M 40 {horizon - 4} Q 450 -40 860 {horizon - 4}"
    out += [
        f'    <path d="{orbit}" stroke="#2A2A2A" stroke-width="1" stroke-dasharray="3 5"/>',
        f'    <circle r="2.6" fill="{THEME["accent"]}">',
        f'      <animateMotion dur="26s" repeatCount="indefinite" path="{orbit}"/>',
        "    </circle>",
    ]

    rows = 38

    def river_x(t: float) -> float:
        return 450 + 150 * math.sin(t * 7.2 + 0.4) * (0.25 + 0.75 * t)

    def base_y(t: float) -> float:
        return horizon + (h - horizon + 70) * (t ** 1.75)

    def ridge_h(x: float, i: int, t: float) -> float:
        amp = 3 + 52 * t ** 1.15
        s = (
            0.55 * math.sin(x * 0.0105 + i * 0.37)
            + 0.30 * math.sin(x * 0.026 - i * 0.61 + 1.3)
            + 0.15 * math.sin(x * 0.061 + i * 1.17)
        )
        val = amp * (0.5 + 0.5 * s)
        width = 12 + 70 * t
        carve = math.exp(-(((x - river_x(t)) / width) ** 2))
        return val * (1 - 0.94 * carve)

    river_pts: list[tuple[float, float, float]] = []
    for i in range(rows):
        t = i / (rows - 1)
        by = base_y(t)
        pts = [(x, by - ridge_h(x, i, t)) for x in range(-10, w + 15, 5)]
        poly = pts + [(w + 10, h + 80), (-10, h + 80)]
        out.append(
            f'    <polygon points="{fmt_pts(poly)}" fill="{THEME["bg"]}" stroke="{gray(t ** 1.25, 0x1C, 0xC4)}" '
            f'stroke-width="{0.7 + 0.7 * t:.2f}" stroke-linejoin="round"/>'
        )
        rx = river_x(t)
        ry = by - ridge_h(rx, i, t)
        river_pts.append((rx, ry, t))
        if i >= 1:
            (x0, y0, _), (x1, y1, t1) = river_pts[-2], river_pts[-1]
            rw = 0.9 + 6.5 * t1 ** 1.4
            out.append(
                f'    <line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{THEME["accent"]}" '
                f'stroke-width="{rw * 2.6:.1f}" stroke-linecap="round" opacity="0.10"/>'
            )
            out.append(
                f'    <line x1="{x0:.1f}" y1="{y0:.1f}" x2="{x1:.1f}" y2="{y1:.1f}" stroke="{THEME["accent"]}" '
                f'stroke-width="{rw:.1f}" stroke-linecap="round"/>'
            )
    out.append("  </g>")

    out += corner_reticles(w, h)
    out += [
        f'  <text x="34" y="34" font-family="{FONT_MONO}" font-size="10" letter-spacing="1.4" '
        f'fill="{THEME["text_dim"]}">QANDEEL-01 / README.md</text>',
        f'  <text x="{w - 34}" y="34" text-anchor="end" font-family="{FONT_MONO}" font-size="10" letter-spacing="1.4" '
        f'fill="{THEME["text_dim"]}">EPSG:4326 · {HOME[0]:.2f}° N {HOME[1]:.2f}° E</text>',
        f'  <text x="{w / 2}" y="94" text-anchor="middle" font-family="{FONT_MONO}" font-size="28" '
        f'font-weight="700" fill="{THEME["text"]}">Welcome to Qandeel&apos;s GitHub</text>',
        f'  <text x="{w / 2}" y="122" text-anchor="middle" font-family="{FONT_MONO}" font-size="16" '
        f'font-weight="700" fill="{THEME["accent"]}">&lt;/&gt;</text>',
        f'  <text x="{w / 2}" y="146" text-anchor="middle" font-family="{FONT_MONO}" font-size="10.5" '
        f'letter-spacing="2.4" fill="{THEME["text_muted"]}">GEOINFORMATICS · GEOSPATIAL AI · FULL-STACK</text>',
        "</svg>",
    ]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Link chips + tech stack
# ---------------------------------------------------------------------------

def build_link_chip(label: str, highlight: bool = False) -> str:
    w, h = chip_width(label) + 1, 28
    return "\n".join([svg_open(w, h, label)] + chip(0.5, 0.5, label, highlight, h - 1) + ["</svg>"])


def build_tech_svg() -> str:
    w = 900
    row_h, gap_x, gap_y = 28, 8, 10
    h = len(TECH_ROWS) * (row_h + gap_y) - gap_y + 4
    out = [svg_open(w, h, "Technologies: " + ", ".join(t for row in TECH_ROWS for t in row))]
    y = 2.0
    for row in TECH_ROWS:
        total = sum(chip_width(t) for t in row) + gap_x * (len(row) - 1)
        x = (w - total) / 2
        for label in row:
            out += chip(x, y, label)
            x += chip_width(label) + gap_x
        y += row_h + gap_y
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Locator globe (orthographic projection, animated pin + orbit)
# ---------------------------------------------------------------------------

def ortho(lat: float, lon: float, lat0: float, lon0: float, r: float, cx: float, cy: float):
    phi, lam = math.radians(lat), math.radians(lon)
    phi0, lam0 = math.radians(lat0), math.radians(lon0)
    cosc = math.sin(phi0) * math.sin(phi) + math.cos(phi0) * math.cos(phi) * math.cos(lam - lam0)
    x = r * math.cos(phi) * math.sin(lam - lam0)
    y = r * (math.cos(phi0) * math.sin(phi) - math.sin(phi0) * math.cos(phi) * math.cos(lam - lam0))
    return cx + x, cy - y, cosc >= 0


def visible_runs(samples: list[tuple[float, float, bool]]) -> list[list[tuple[float, float]]]:
    runs, cur = [], []
    for x, y, vis in samples:
        if vis:
            cur.append((x, y))
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return [r for r in runs if len(r) > 1]


def build_locator_svg() -> str:
    w, h = 300, 300
    cx, cy, r = 150.0, 146.0, 104.0
    lat0, lon0 = 18.0, 58.0
    out = card_shell(w, h, f"Locator globe — {HOME[0]}° N, {HOME[1]}° E", "dots-globe")
    out += corner_reticles(w, h)
    out.append(
        f'  <circle cx="{cx}" cy="{cy}" r="{r}" fill="#0E0E0E" stroke="#3A3A3A" stroke-width="1.2"/>'
    )
    for lon in range(-180, 180, 20):
        samples = [ortho(la, lon, lat0, lon0, r, cx, cy) for la in range(-90, 91, 3)]
        for run in visible_runs(samples):
            out.append(f'  <polyline points="{fmt_pts(run)}" stroke="#262626" stroke-width="0.8"/>')
    for lat in range(-80, 81, 20):
        samples = [ortho(lat, lo, lat0, lon0, r, cx, cy) for lo in range(-180, 181, 3)]
        col = "#4A4A4A" if lat == 0 else "#262626"
        for run in visible_runs(samples):
            out.append(f'  <polyline points="{fmt_pts(run)}" stroke="{col}" stroke-width="0.8"/>')

    # Orbit ring around the globe with a moving satellite
    orbit = f"M {cx - r - 22} {cy + 8} A {r + 22} 30 -14 1 1 {cx + r + 22} {cy - 8} A {r + 22} 30 -14 1 1 {cx - r - 22} {cy + 8} Z"
    out += [
        f'  <path d="{orbit}" stroke="#3A3A3A" stroke-width="0.9" stroke-dasharray="2 4"/>',
        f'  <circle r="2.4" fill="{THEME["text"]}"><animateMotion dur="14s" repeatCount="indefinite" path="{orbit}"/></circle>',
    ]

    px, py, _ = ortho(HOME[0], HOME[1], lat0, lon0, r, cx, cy)
    out += [
        f'  <line x1="{px:.1f}" y1="{cy - r:.1f}" x2="{px:.1f}" y2="{cy + r:.1f}" stroke="#3A3A3A" stroke-dasharray="2 3"/>',
        f'  <line x1="{cx - r:.1f}" y1="{py:.1f}" x2="{cx + r:.1f}" y2="{py:.1f}" stroke="#3A3A3A" stroke-dasharray="2 3"/>',
        f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="none" stroke="{THEME["accent"]}" stroke-width="1.4">',
        '    <animate attributeName="r" values="4;18" dur="2.4s" repeatCount="indefinite"/>',
        '    <animate attributeName="opacity" values="0.9;0" dur="2.4s" repeatCount="indefinite"/>',
        "  </circle>",
        f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="3.6" fill="{THEME["accent"]}"/>',
        f'  <text x="{w / 2}" y="{h - 26}" text-anchor="middle" font-family="{FONT_MONO}" font-size="10" '
        f'letter-spacing="1.2" fill="{THEME["text_muted"]}">{HOME[0]:.2f}° N · {HOME[1]:.2f}° E</text>',
        f'  <text x="26" y="30" font-family="{FONT_MONO}" font-size="9" letter-spacing="1.2" '
        f'fill="{THEME["text_dim"]}">ORTHO · WGS84</text>',
        "</svg>",
    ]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Stats
# ---------------------------------------------------------------------------

def build_stats_svg(metrics: dict) -> str:
    w, h = 900, 262
    rs = metrics["repo_stats"]
    out = card_shell(w, h, "On GitHub — Live Stats", "dots-stats")
    out += card_title("On GitHub", f"SYNCED NIGHTLY · {metrics['gen_label'].upper()}", w)

    # Panel A: stat list
    ax, ay, aw, ah = 30, 58, 300, 138
    out.append(f'  <rect x="{ax}" y="{ay}" width="{aw}" height="{ah}" rx="10" fill="{THEME["surface"]}" stroke="{THEME["border"]}"/>')
    rows = [
        ("Contributions (1y)", f'{metrics["year_total"]:,}'),
        ("Public repos", str(rs["public_repos"])),
        ("Stars earned", str(rs["stars"])),
        ("Open-source PRs", str(len(OS_PRS))),
        ("Followers", str(rs["followers"])),
    ]
    ry = ay + 28
    for label, val in rows:
        out += [
            f'  <rect x="{ax + 18}" y="{ry - 7}" width="6" height="6" fill="#5E5E5E"/>',
            f'  <text x="{ax + 32}" y="{ry}" font-family="{FONT_MONO}" font-size="11" fill="{THEME["text_muted"]}">{esc(label)}</text>',
            f'  <text x="{ax + aw - 18}" y="{ry}" text-anchor="end" font-family="{FONT_MONO}" font-size="12" '
            f'font-weight="700" fill="{THEME["text"]}">{esc(val)}</text>',
        ]
        ry += 24

    # Panel B: streak ring
    bx, bw = 346, 208
    out.append(f'  <rect x="{bx}" y="{ay}" width="{bw}" height="{ah}" rx="10" fill="{THEME["surface"]}" stroke="{THEME["border"]}"/>')
    rcx, rcy, rr = bx + bw / 2, ay + 58, 34
    streak = metrics["streak"]
    longest = max(metrics["longest_streak"], 1)
    frac = min(streak / longest, 1.0) if streak else 0.0
    circ = 2 * math.pi * rr
    out += [
        f'  <circle cx="{rcx}" cy="{rcy}" r="{rr}" stroke="{THEME["border"]}" stroke-width="5"/>',
        f'  <circle cx="{rcx}" cy="{rcy}" r="{rr}" stroke="{THEME["accent"]}" stroke-width="5" stroke-linecap="round" '
        f'stroke-dasharray="{circ * frac:.1f} {circ:.1f}" transform="rotate(-90 {rcx} {rcy})"/>',
        "  " + reticle(rcx, rcy - rr - 9, 3.5, "#5E5E5E"),
        f'  <text x="{rcx}" y="{rcy + 9}" text-anchor="middle" font-family="{FONT_SANS}" font-size="26" '
        f'font-weight="800" fill="{THEME["text"]}">{streak}</text>',
        f'  <text x="{rcx}" y="{ay + ah - 18}" text-anchor="middle" font-family="{FONT_MONO}" font-size="10" '
        f'letter-spacing="1.4" fill="{THEME["text_muted"]}">CURRENT STREAK · DAYS</text>',
    ]

    # Panel C: records
    cx0, cw = 570, 300
    tiles = [
        (f'{metrics["longest_streak"]}', "longest streak (days)", "last 12 months", True),
        (f'{metrics["best_month_count"]:,}', "best month", metrics["best_month_label"], False),
        (f'{metrics["best_day_count"]:,}', "best single day", metrics["best_day_label"], False),
    ]
    out.append(f'  <rect x="{cx0}" y="{ay}" width="{cw}" height="{ah}" rx="10" fill="{THEME["surface"]}" stroke="{THEME["border"]}"/>')
    ty = ay + 34
    for num, l1, l2, hi in tiles:
        out += [
            f'  <text x="{cx0 + 20}" y="{ty + 4}" font-family="{FONT_SANS}" font-size="24" font-weight="800" '
            f'fill="{THEME["accent"] if hi else THEME["text"]}">{esc(num)}</text>',
            f'  <text x="{cx0 + 96}" y="{ty - 4}" font-family="{FONT_MONO}" font-size="10.5" fill="{THEME["text_soft"]}">{esc(l1)}</text>',
            f'  <text x="{cx0 + 96}" y="{ty + 10}" font-family="{FONT_MONO}" font-size="9.5" fill="{THEME["text_dim"]}">{esc(l2)}</text>',
        ]
        ty += 40

    # Bottom: language composition (grayscale ranks)
    out.append(f'  <line x1="30" y1="214" x2="870" y2="214" stroke="{THEME["border_subtle"]}"/>')
    out.append(
        f'  <text x="30" y="241" font-family="{FONT_MONO}" font-size="10" letter-spacing="1.4" '
        f'fill="{THEME["text_dim"]}">LANGUAGE COMPOSITION · BY REPO SIZE</text>'
    )
    top_langs = [l for l in rs["top_langs"] if l["pct"] >= 1.0][:3]
    lang_sum = sum(l["pct"] for l in top_langs) or 1.0
    bar_x, bar_y, bar_w, bar_h = 330, 230, 240, 8
    out += [
        f'  <defs><clipPath id="lang-bar-clip"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="4"/></clipPath></defs>',
        f'  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="4" fill="{THEME["surface"]}"/>',
        '  <g clip-path="url(#lang-bar-clip)">',
    ]
    cur = float(bar_x)
    for i, lang in enumerate(top_langs):
        seg = (bar_x + bar_w - cur) if i == len(top_langs) - 1 else bar_w * lang["pct"] / lang_sum
        out.append(f'    <rect x="{cur:.1f}" y="{bar_y}" width="{max(seg, 0):.1f}" height="{bar_h}" fill="{LANG_SHADES[i]}"/>')
        cur += seg
    out.append("  </g>")
    lx = 600.0
    for i, lang in enumerate(top_langs):
        name = "Jupyter" if lang["name"] == "Jupyter Notebook" else lang["name"]
        out += [
            f'  <rect x="{lx:.1f}" y="230" width="8" height="8" fill="{LANG_SHADES[i]}"/>',
            f'  <text x="{lx + 13:.1f}" y="238" font-family="{FONT_MONO}" font-size="9.5" fill="{THEME["text_muted"]}">{esc(name)} {lang["pct"]:.0f}%</text>',
        ]
        lx += 92
    out.append("</svg>")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Elevation profile (daily contribution line graph as a terrain transect)
# ---------------------------------------------------------------------------

def build_profile_svg(metrics: dict) -> str:
    w, h = 900, 300
    recent = metrics["recent"]
    out = card_shell(w, h, "Contribution elevation profile — last 6 weeks", "dots-profile")
    out += corner_reticles(w, h)
    out += card_title("Elevation Profile · last 6 weeks", "TRANSECT A–A′ · Z = CONTRIBUTIONS / DAY", w)
    out.append(
        '  <defs><pattern id="hatch" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">'
        '<line x1="0" y1="0" x2="0" y2="6" stroke="#2A2A2A" stroke-width="1.4"/></pattern></defs>'
    )

    x0, x1, y_top, y_bot = 70.0, 862.0, 74.0, 236.0
    counts = [c for _, c in recent]
    vmax = max(max(counts, default=0), 4)
    step = vmax / 4
    for k in range(5):
        val = step * k
        y = y_bot - (y_bot - y_top) * k / 4
        out.append(f'  <line x1="{x0}" y1="{y:.1f}" x2="{x1}" y2="{y:.1f}" stroke="{THEME["border_subtle"]}"/>')
        out.append(
            f'  <text x="{x0 - 10}" y="{y + 3:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="9" '
            f'fill="{THEME["text_dim"]}">{val:.0f}</text>'
        )

    n = max(len(recent) - 1, 1)
    pts = [(x0 + (x1 - x0) * i / n, y_bot - (y_bot - y_top) * c / vmax) for i, (_, c) in enumerate(recent)]
    if pts:
        area = [(pts[0][0], y_bot)] + pts + [(pts[-1][0], y_bot)]
        out.append(f'  <polygon points="{fmt_pts(area)}" fill="url(#hatch)"/>')
        out.append(
            f'  <polyline points="{fmt_pts(pts)}" stroke="{THEME["text"]}" stroke-width="1.6" stroke-linejoin="round"/>'
        )
        for (x, y), (_, c) in zip(pts, recent):
            if c > 0:
                out.append(f'  <circle cx="{x:.1f}" cy="{y:.1f}" r="2.4" fill="{THEME["bg"]}" stroke="{THEME["text"]}" stroke-width="1.2"/>')

        peak_i = max(range(len(recent)), key=lambda i: recent[i][1])
        if recent[peak_i][1] > 0:
            px, py = pts[peak_i]
            pd = dt.date.fromisoformat(recent[peak_i][0])
            tag = f"PEAK {recent[peak_i][1]} · {pd.day} {MONTH_ABBR[pd.month - 1].upper()}"
            anchor = "end" if px > 700 else "start"
            dx = -8 if anchor == "end" else 8
            out += [
                f'  <line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{y_top - 8:.1f}" stroke="{THEME["accent"]}" stroke-dasharray="2 2"/>',
                f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="4" fill="{THEME["accent"]}"/>',
                f'  <text x="{px + dx:.1f}" y="{y_top - 4:.1f}" text-anchor="{anchor}" font-family="{FONT_MONO}" '
                f'font-size="9.5" font-weight="700" fill="{THEME["accent"]}">{esc(tag)}</text>',
            ]

    for i, (d_str, _) in enumerate(recent):
        if i % 7 == 0 or i == len(recent) - 1:
            d = dt.date.fromisoformat(d_str)
            x = x0 + (x1 - x0) * i / n
            out += [
                f'  <line x1="{x:.1f}" y1="{y_bot}" x2="{x:.1f}" y2="{y_bot + 5}" stroke="#3A3A3A"/>',
                f'  <text x="{x:.1f}" y="{y_bot + 18}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" '
                f'fill="{THEME["text_dim"]}">{MONTH_ABBR[d.month - 1]} {d.day:02d}</text>',
            ]
    out += [
        f'  <text x="{x0}" y="{h - 22}" font-family="{FONT_MONO}" font-size="11" font-weight="700" fill="{THEME["text_soft"]}">A</text>',
        f'  <text x="{x1}" y="{h - 22}" text-anchor="end" font-family="{FONT_MONO}" font-size="11" font-weight="700" fill="{THEME["text_soft"]}">A′</text>',
        f'  <text x="{(x0 + x1) / 2}" y="{h - 22}" text-anchor="middle" font-family="{FONT_MONO}" font-size="9.5" '
        f'letter-spacing="1.2" fill="{THEME["text_dim"]}">{sum(counts)} CONTRIBUTIONS ALONG TRANSECT</text>',
        "</svg>",
    ]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Terrain (isometric DEM of the last 26 weeks)
# ---------------------------------------------------------------------------

def build_terrain_svg(metrics: dict) -> str:
    w, h = 900, 354
    out = card_shell(w, h, "Contribution Terrain — 3D Isometric DEM", "dots-terrain")
    out += corner_reticles(w, h)
    out += card_title("Contribution Terrain · DEM", "26W × 7D WIREFRAME · Z = COMMITS", w)

    weeks = metrics["weeks"]
    cols, rows = len(weeks), 7
    counts = [[(weeks[c][r]["count"] or 0) for r in range(rows)] for c in range(cols)]
    max_cnt = max(max(col) for col in counts) or 1

    def elev(cnt: int) -> float:
        return 0.0 if cnt <= 0 else 6.0 + 54.0 * math.sqrt(cnt / max_cnt)

    cx, cy = 326.0, 224.0
    ux, uy, vx, vy = 14.5, 5.2, 18.0, 7.2
    pts = [
        [iso_pt(c - (cols - 1) / 2.0, r - (rows - 1) / 2.0, elev(counts[c][r]), cx, cy, ux, uy, vx, vy) for r in range(rows)]
        for c in range(cols)
    ]

    half_c, half_r = (cols - 1) / 2.0, (rows - 1) / 2.0
    shadow = [
        iso_pt(-half_c, -half_r, -14, cx, cy, ux, uy, vx, vy),
        iso_pt(half_c, -half_r, -14, cx, cy, ux, uy, vx, vy),
        iso_pt(half_c, half_r, -14, cx, cy, ux, uy, vx, vy),
        iso_pt(-half_c, half_r, -14, cx, cy, ux, uy, vx, vy),
    ]
    out.append(f'  <polygon points="{fmt_pts(shadow)}" fill="#070707" stroke="#222222" stroke-dasharray="3 3"/>')

    quads = sorted((c + r, c, r) for c in range(cols - 1) for r in range(rows - 1))
    for _, c, r in quads:
        quad = [pts[c][r], pts[c + 1][r], pts[c + 1][r + 1], pts[c][r + 1]]
        local = max(counts[c][r], counts[c + 1][r], counts[c + 1][r + 1], counts[c][r + 1])
        if local == 0:
            stroke, fill, sw = "#222222", "#0C0C0C", "0.7"
        elif local >= max_cnt * 0.65:
            stroke, fill, sw = THEME["accent"], "#17150A", "1.15"
        elif local >= max_cnt * 0.25:
            stroke, fill, sw = "#D4D4D4", "#141414", "0.95"
        else:
            stroke, fill, sw = "#6B6B6B", "#101010", "0.8"
        out.append(
            f'  <polygon points="{fmt_pts(quad)}" fill="{fill}" fill-opacity="0.9" stroke="{stroke}" '
            f'stroke-width="{sw}" stroke-linejoin="round"/>'
        )

    flat = sorted(
        ((weeks[c][r]["count"] or 0, c, r, weeks[c][r]["date"]) for c in range(cols) for r in range(rows) if (weeks[c][r]["count"] or 0) > 0),
        reverse=True,
    )
    peaks: list[tuple[int, int, int, str]] = []
    for item in flat:
        if all(abs(item[1] - p[1]) >= 2 for p in peaks):
            peaks.append(item)
        if len(peaks) == 5:
            break

    for idx, (cnt, c, r, d_str) in enumerate(peaks):
        px, py = pts[c][r]
        col = THEME["accent"] if idx == 0 else THEME["text_soft"]
        top_y = 66.0 + (idx % 2) * 16.0
        out += [
            f'  <line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{top_y:.1f}" stroke="{col}" stroke-width="1" '
            f'stroke-dasharray="{"0" if idx == 0 else "2 2"}" opacity="0.85"/>',
            f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="2.2" fill="{col}"/>',
            f'  <circle cx="{px:.1f}" cy="{top_y:.1f}" r="2.8" fill="{col}"/>',
        ]
        if idx < 3:
            d = dt.date.fromisoformat(d_str)
            out.append(
                f'  <text x="{px + 6:.1f}" y="{top_y + 3:.1f}" font-family="{FONT_MONO}" font-size="8.5" '
                f'fill="{col}">{cnt}c · {d.day} {MONTH_ABBR[d.month - 1]}</text>'
            )

    al = iso_pt(-half_c, half_r + 0.6, -14, cx, cy, ux, uy, vx, vy)
    ar = iso_pt(half_c, half_r + 0.6, -14, cx, cy, ux, uy, vx, vy)
    out += [
        f'  <text x="{al[0]:.1f}" y="{al[1] + 10:.1f}" font-family="{FONT_MONO}" font-size="8.5" fill="{THEME["text_dim"]}">W-26</text>',
        f'  <text x="{ar[0]:.1f}" y="{ar[1] + 10:.1f}" text-anchor="end" font-family="{FONT_MONO}" font-size="8.5" fill="{THEME["text_dim"]}">NOW · DAY 0-6</text>',
    ]

    px0, py0, pw, ph = 628, 62, 242, 266
    out += [
        f'  <rect x="{px0}" y="{py0}" width="{pw}" height="{ph}" rx="10" fill="{THEME["surface"]}" stroke="{THEME["border"]}"/>',
        f'  <rect x="{px0 + 17}" y="{py0 + 21}" width="7" height="7" fill="{THEME["accent"]}"/>',
        f'  <text x="{px0 + 32}" y="{py0 + 29}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" '
        f'letter-spacing="1.2" fill="{THEME["text"]}">TERRAIN TELEMETRY</text>',
        f'  <line x1="{px0 + 16}" y1="{py0 + 44}" x2="{px0 + pw - 16}" y2="{py0 + 44}" stroke="{THEME["border_subtle"]}"/>',
    ]
    streak_label = "CURRENT STREAK" if metrics["streak"] > 0 else "LONGEST STREAK"
    streak_val = metrics["streak"] if metrics["streak"] > 0 else metrics["longest_streak"]
    stats_rows = [
        ("PEAK ELEVATION", f"{max_cnt} commits", THEME["accent"]),
        ("6M VOLUME", f'{metrics["six_month_total"]:,} commits', THEME["text"]),
        ("ACTIVE CELLS", f'{metrics["active_6m"]} / {metrics["total_cells_6m"]} d', THEME["text"]),
        (streak_label, f"{streak_val} days", THEME["text"]),
    ]
    ry = py0 + 72
    for label, val, col in stats_rows:
        out += [
            f'  <text x="{px0 + 18}" y="{ry}" font-family="{FONT_MONO}" font-size="9.5" fill="{THEME["text_dim"]}">{label}</text>',
            f'  <text x="{px0 + pw - 18}" y="{ry}" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" '
            f'font-weight="700" fill="{col}">{esc(val)}</text>',
        ]
        ry += 32
    out += [
        f'  <line x1="{px0 + 16}" y1="{py0 + 196}" x2="{px0 + pw - 16}" y2="{py0 + 196}" stroke="{THEME["border_subtle"]}"/>',
        f'  <text x="{px0 + 18}" y="{py0 + 216}" font-family="{FONT_MONO}" font-size="9" fill="{THEME["text_dim"]}">ELEVATION RAMP</text>',
    ]
    rx_cur = px0 + 18
    for name, col in [("DATUM", "#222222"), ("LOW", "#6B6B6B"), ("MID", "#D4D4D4"), ("PEAK", THEME["accent"])]:
        out += [
            f'  <rect x="{rx_cur}" y="{py0 + 226}" width="10" height="10" rx="2" fill="{col}"/>',
            f'  <text x="{rx_cur + 14}" y="{py0 + 234}" font-family="{FONT_MONO}" font-size="8.5" fill="{THEME["text_muted"]}">{name}</text>',
        ]
        rx_cur += 52
    out += [
        f'  <text x="{px0 + 18}" y="{py0 + 254}" font-family="{FONT_MONO}" font-size="8.5" fill="{THEME["text_dim"]}">PROJ: ISO-30° · SQRT Z-SCALE</text>',
        "</svg>",
    ]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Heatmap raster
# ---------------------------------------------------------------------------

def build_heatmap_svg(metrics: dict) -> str:
    w, h = 900, 294
    out = card_shell(w, h, "6-Month Contribution Heatmap", "dots-heat")
    out += card_title(
        f'<tspan fill="{THEME["accent"]}">{metrics["six_month_total"]:,}</tspan> contributions · last 6 months',
        "RASTER · CELL = COMMITS / DAY",
        w,
    )
    weeks = metrics["weeks"]
    x0, y0 = 76, 74
    step_x, step_y = 30, 26
    cell_w, cell_h = 24, 21

    for r, name in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        out.append(
            f'  <text x="64" y="{y0 + r * step_y + 14}" text-anchor="end" font-family="{FONT_MONO}" '
            f'font-size="9.5" fill="{THEME["text_dim"]}">{name}</text>'
        )
    last_month = None
    for c, col in enumerate(weeks):
        first = dt.date.fromisoformat(col[0]["date"])
        if first.month != last_month and c < len(weeks) - 1:
            out.append(
                f'  <text x="{x0 + c * step_x}" y="62" font-family="{FONT_MONO}" font-size="10" '
                f'fill="{THEME["text_muted"]}">{MONTH_ABBR[first.month - 1]}</text>'
            )
            last_month = first.month

    for c, col in enumerate(weeks):
        for r, cell in enumerate(col):
            cnt = cell["count"]
            if cnt is None:
                continue
            lvl = cell["level"]
            if cnt > 0 and lvl == 0:
                lvl = 1
            lvl = min(max(lvl, 0), 4)
            bg = THEME["heat"][lvl]
            x, y = x0 + c * step_x, y0 + r * step_y
            stroke = "#222222" if lvl == 0 else bg
            out.append(f'  <rect x="{x}" y="{y}" width="{cell_w}" height="{cell_h}" rx="3" fill="{bg}" stroke="{stroke}" stroke-width="0.8"/>')
            if cnt > 0:
                tcol = THEME["on_accent"] if lvl >= 3 else THEME["text"]
                size = "9" if cnt < 100 else "7.5"
                out.append(
                    f'  <text x="{x + cell_w / 2:.1f}" y="{y + 14}" text-anchor="middle" font-family="{FONT_MONO}" '
                    f'font-size="{size}" font-weight="700" fill="{tcol}">{cnt}</text>'
                )

    out += [
        f'  <text x="76" y="274" font-family="{FONT_MONO}" font-size="10" fill="{THEME["text_dim"]}">contributions per day</text>',
        f'  <text x="716" y="274" text-anchor="end" font-family="{FONT_MONO}" font-size="10" fill="{THEME["text_dim"]}">less</text>',
    ]
    for i, col in enumerate(THEME["heat"]):
        out.append(f'  <rect x="{726 + i * 18}" y="264" width="12" height="12" rx="2" fill="{col}"/>')
    out += [
        f'  <text x="822" y="274" font-family="{FONT_MONO}" font-size="10" fill="{THEME["text_dim"]}">more</text>',
        "</svg>",
    ]
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Dossier: architecture stack + shipped systems
# ---------------------------------------------------------------------------

def build_dossier_svg() -> str:
    w, h = 900, 404
    out = card_shell(w, h, "Spatial Stack & Shipped Systems", "dots-dossier")
    out += corner_reticles(w, h)
    out += card_title("Spatial Stack &amp; Shipped Systems", "ARCHITECTURE LAYERS · FIG. 02", w)

    cx_s, cy_s = 132.0, 294.0
    dz = 52.0
    ux, uy, vx, vy = 44.0, 15.0, 44.0, 15.0
    layers = [
        ("L1 · FULL-STACK", "Python · React · Node · TS", "#5E5E5E"),
        ("L2 · GEODESY & GIS", "SIGMA · WiFi CSI · leafmap · QGIS", "#8A8A8A"),
        ("L3 · EO & VISION", "GDAL · GeoTIFF · TensorFlow · SAM", "#D4D4D4"),
        ("L4 · NEURAL & 3D", "NeRF · Scene Change · PyTorch", THEME["accent"]),
    ]
    for cu, cv in [(-1, -1), (1, 1)]:
        b = iso_pt(cu, cv, 0, cx_s, cy_s, ux, uy, vx, vy)
        t = iso_pt(cu, cv, 3 * dz, cx_s, cy_s, ux, uy, vx, vy)
        out.append(f'  <line x1="{b[0]:.1f}" y1="{b[1]:.1f}" x2="{t[0]:.1f}" y2="{t[1]:.1f}" stroke="#262626" stroke-dasharray="2 3"/>')
    for i, (name, desc, col) in enumerate(layers):
        z = i * dz
        corners = [iso_pt(a, b, z, cx_s, cy_s, ux, uy, vx, vy) for a, b in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
        out.append(f'  <polygon points="{fmt_pts(corners)}" fill="{THEME["surface"]}" fill-opacity="0.92" stroke="{col}" stroke-width="1.2"/>')
        anchor = iso_pt(1, 0, z, cx_s, cy_s, ux, uy, vx, vy)
        tx, ty = 214.0, anchor[1]
        out += [
            f'  <line x1="{anchor[0]:.1f}" y1="{ty:.1f}" x2="{tx - 6:.1f}" y2="{ty:.1f}" stroke="#3A3A3A"/>',
            f'  <circle cx="{anchor[0]:.1f}" cy="{ty:.1f}" r="2.3" fill="{col}"/>',
            f'  <text x="{tx}" y="{ty - 2:.1f}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" fill="{col}">{esc(name)}</text>',
            f'  <text x="{tx}" y="{ty + 12:.1f}" font-family="{FONT_MONO}" font-size="9.5" fill="{THEME["text_muted"]}">{esc(desc)}</text>',
        ]

    out.append(f'  <line x1="406" y1="62" x2="406" y2="344" stroke="{THEME["border_subtle"]}"/>')
    out.append(
        f'  <text x="428" y="76" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" letter-spacing="1.2" '
        f'fill="{THEME["text_dim"]}">SHIPPED SYSTEMS</text>'
    )
    py = 96
    for name, hi, desc in PROJECTS:
        out += [
            f'  <rect x="430" y="{py - 3}" width="6" height="6" fill="{THEME["accent"] if hi else "#5E5E5E"}"/>',
            f'  <text x="444" y="{py + 3.5}" font-family="{FONT_MONO}" font-size="11" font-weight="700" fill="{THEME["text"]}">{esc(name)}</text>',
            f'  <text x="444" y="{py + 18}" font-family="{FONT_SANS}" font-size="11.5" fill="{THEME["text_muted"]}">{esc(desc)}</text>',
        ]
        py += 36

    out.append(
        f'  <text x="428" y="318" font-family="{FONT_MONO}" font-size="10" letter-spacing="1.2" fill="{THEME["text_dim"]}">OPEN SOURCE PRs</text>'
    )
    ox = 428
    for repo, pr in OS_PRS:
        label = f"{repo} · {pr}"
        pw = int(len(label) * 5.7 + 14)
        out += [
            f'  <rect x="{ox}" y="326" width="{pw}" height="22" rx="5" fill="{THEME["surface"]}" stroke="{THEME["border"]}"/>',
            f'  <text x="{ox + pw / 2:.1f}" y="340.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" fill="{THEME["text_soft"]}">{esc(label)}</text>',
        ]
        ox += pw + 7

    out += [
        f'  <line x1="30" y1="362" x2="870" y2="362" stroke="{THEME["border_subtle"]}"/>',
        f'  <circle cx="38" cy="382" r="4" fill="{THEME["accent"]}"><animate attributeName="opacity" values="1;0.25;1" dur="2s" repeatCount="indefinite"/></circle>',
        f'  <text x="50" y="385" font-family="{FONT_MONO}" font-size="10.5" fill="{THEME["text_muted"]}">'
        f'STATUS: <tspan fill="{THEME["text"]}" font-weight="700">BUILDING</tspan> · '
        f'Open to Geospatial AI &amp; Research Collaborations · qandeelf.2003@gmail.com</text>',
        f'  <text x="870" y="385" text-anchor="end" font-family="{FONT_MONO}" font-size="10" fill="{THEME["text_dim"]}">2024 → present</text>',
        "</svg>",
    ]
    return "\n".join(out)


# ---------------------------------------------------------------------------

LINKS = {
    "btn-site.svg": ("Website", True),
    "btn-linkedin.svg": ("LinkedIn", False),
    "btn-x.svg": ("X", False),
    "btn-email.svg": ("Email", False),
    "btn-github.svg": ("GitHub", False),
}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build spatial GitHub profile SVGs.")
    parser.add_argument("--offline", action="store_true", help="Use cached snapshot.json if present.")
    args = parser.parse_args()

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    payload = collect_data(USERNAME, offline=args.offline)
    metrics = compute_metrics(payload)

    outputs = {
        "hero.svg": build_hero_svg(),
        "locator.svg": build_locator_svg(),
        "tech.svg": build_tech_svg(),
        "github-stats.svg": build_stats_svg(metrics),
        "profile.svg": build_profile_svg(metrics),
        "terrain.svg": build_terrain_svg(metrics),
        "heatmap.svg": build_heatmap_svg(metrics),
        "spatial-dossier.svg": build_dossier_svg(),
    }
    for name, (label, hi) in LINKS.items():
        outputs[name] = build_link_chip(label, hi)

    for name, content in outputs.items():
        (ASSETS_DIR / name).write_text(content, encoding="utf-8", newline="\n")
        print(f"wrote assets/{name}")


if __name__ == "__main__":
    main()
