#!/usr/bin/env python3
"""Generate spatial-themed SVG profile cards for Qandeel-01's GitHub README."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

USERNAME = "Qandeel-01"
ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
CACHE_PATH = ROOT_DIR / "scripts" / "snapshot.json"

THEME = {
    "bg": "#0B0D12",
    "surface": "#121620",
    "surface_alt": "#161B26",
    "border": "#232938",
    "border_subtle": "#1A202C",
    "text": "#F8FAFC",
    "text_muted": "#94A3B8",
    "text_dim": "#64748B",
    "yellow": "#FACC15",
    "yellow_dark": "#0B0D12",
    "crimson": "#F43F5E",
    "cyan": "#38BDF8",
    "violet": "#A855F7",
    "emerald": "#22C55E",
    "heat": ["#151922", "#3D3210", "#765E13", "#BE9713", "#FACC15"],
}

FONT_SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif"
FONT_MONO = "ui-monospace, 'SFMono-Regular', 'SF Mono', Menlo, Consolas, monospace"

LANG_COLORS = {
    "Python": "#38BDF8",
    "JavaScript": "#FACC15",
    "Jupyter Notebook": "#F97316",
    "TypeScript": "#60A5FA",
    "HTML": "#F43F5E",
    "CSS": "#A855F7",
}

OS_PRS = [
    ("leafmap", "PR #1343"),
    ("segment-geospatial", "PR #546"),
    ("earthaccess", "PR #1398"),
]

PROJECTS = [
    ("SIGMA", THEME["yellow"], "Geodetic WiFi indoor localization via multipath & error ellipses"),
    ("BLACK-SKY-SENTINEL", THEME["crimson"], "Real-time satellite risk intelligence & orbital web dashboard"),
    ("BUILDING FOOTPRINT ML", THEME["cyan"], "Semantic segmentation on GeoTIFF imagery (TensorFlow / GDAL)"),
    ("ML CROP YIELD", "#94A3B8", "Agricultural sensor feature engineering & classification pipeline"),
    ("ATHIRE", "#94A3B8", "Full-stack job portal with REST API & JWT auth (React / Node)"),
    ("PY-RUNNER", "#94A3B8", "Lightweight 2D Python game engine with scene & sprite loop"),
]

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
        if token:
            days, year_total = fetch_contributions_graphql(username, token)
        else:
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
    }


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


def card_shell(width: int, height: int, title: str, pattern_id: str) -> list[str]:
    return [
        f'<svg viewBox="0 0 {width} {height}" width="{width}" height="{height}" fill="none" '
        f'xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{esc(title)}">',
        "  <defs>",
        f'    <pattern id="{pattern_id}" width="22" height="22" patternUnits="userSpaceOnUse">',
        '      <circle cx="2" cy="2" r="0.75" fill="#1C2230"/>',
        "    </pattern>",
        "  </defs>",
        f'  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{height - 1.5}" rx="16" '
        f'fill="{THEME["bg"]}" stroke="{THEME["border"]}" stroke-width="1.5"/>',
        f'  <rect x="1.5" y="1.5" width="{width - 3}" height="{height - 3}" rx="15" '
        f'fill="url(#{pattern_id})" opacity="0.75"/>',
    ]


def reticle(x: float, y: float, size: float = 4.5, color: str = "#334155") -> str:
    return (
        f'<g stroke="{color}" stroke-width="1">'
        f'<line x1="{x - size:.1f}" y1="{y:.1f}" x2="{x + size:.1f}" y2="{y:.1f}"/>'
        f'<line x1="{x:.1f}" y1="{y - size:.1f}" x2="{x:.1f}" y2="{y + size:.1f}"/>'
        "</g>"
    )


def build_hero_svg() -> str:
    w, h = 900, 290
    lines = card_shell(w, h, "Qandeel Fatima — Geoinformatics & Geospatial AI Engineer", "dots-hero")

    # Corner reticles
    for rx, ry in [(16, 16), (w - 16, 16), (16, h - 16), (w - 16, h - 16)]:
        lines.append("  " + reticle(rx, ry))

    # Top coordinate telemetry
    lines.append(
        f'  <text x="36" y="30" font-family="{FONT_MONO}" font-size="10" letter-spacing="1.6" '
        f'fill="{THEME["text_dim"]}">CRS: EPSG:4326 · WGS84 · 30.37° N · PAKISTAN</text>'
    )

    # Tilted yellow corner site badge
    lines.extend(
        [
            '  <g transform="translate(778, 36) rotate(-3)">',
            f'    <rect x="-92" y="-15" width="184" height="30" rx="8" fill="{THEME["yellow"]}"/>',
            f'    <text x="0" y="4" text-anchor="middle" font-family="{FONT_MONO}" font-size="11" '
            f'font-weight="700" fill="{THEME["yellow_dark"]}">qandeel-fatima.vercel.app</text>',
            "  </g>",
        ]
    )

    # Spatial emblem (isometric cube + geodetic reticle)
    lines.extend(
        [
            f'  <rect x="36" y="54" width="54" height="54" rx="12" fill="{THEME["surface"]}" '
            f'stroke="{THEME["border"]}" stroke-width="1.2"/>',
            '  <g transform="translate(63, 81)">',
            '    <polygon points="0,-16 14,-8 14,8 0,16 -14,8 -14,-8" stroke="#E2E8F0" stroke-width="1.6" fill="none"/>',
            '    <polyline points="-14,-8 0,0 14,-8" stroke="#94A3B8" stroke-width="1.2" fill="none"/>',
            '    <line x1="0" y1="0" x2="0" y2="16" stroke="#94A3B8" stroke-width="1.2"/>',
            f'    <circle cx="0" cy="0" r="3.2" fill="{THEME["yellow"]}"/>',
            "  </g>",
        ]
    )

    # Headline: Hi, I'm [Qandeel]
    lines.extend(
        [
            f'  <text x="104" y="94" font-family="{FONT_SANS}" font-size="38" font-weight="800" '
            f'letter-spacing="-0.8" fill="{THEME["text"]}">Hi, I&apos;m</text>',
            f'  <rect x="234" y="54" width="178" height="52" rx="10" fill="{THEME["yellow"]}"/>',
            f'  <text x="323" y="93" text-anchor="middle" font-family="{FONT_SANS}" font-size="36" font-weight="800" '
            f'letter-spacing="-0.8" fill="{THEME["yellow_dark"]}">Qandeel</text>',
        ]
    )

    # Tagline
    lines.extend(
        [
            f'  <text x="36" y="138" font-family="{FONT_SANS}" font-size="14.5" font-weight="500" '
            f'fill="#CBD5E1">Geoinformatics &amp; Geospatial AI Engineer · Full-Stack Developer.</text>',
            f'  <text x="36" y="160" font-family="{FONT_SANS}" font-size="13" '
            f'fill="{THEME["text_muted"]}">Building SIGMA, NeRF 3D change detection &amp; Earth Observation pipelines.</text>',
        ]
    )

    # Pill tags
    pills = [
        ("geoinformatics", True, 114),
        ("geodesy · SIGMA", False, 124),
        ("remote sensing · EO", False, 140),
        ("opengeos · OSS", False, 112),
    ]
    px = 36
    py = 186
    for label, highlighted, pw in pills:
        stroke = THEME["yellow"] if highlighted else THEME["border"]
        fill = "#19170B" if highlighted else THEME["surface"]
        tcolor = THEME["yellow"] if highlighted else "#CBD5E1"
        lines.extend(
            [
                f'  <rect x="{px}" y="{py}" width="{pw}" height="26" rx="13" fill="{fill}" stroke="{stroke}" stroke-width="1.1"/>',
                f'  <text x="{px + pw / 2:.1f}" y="{py + 16.5}" text-anchor="middle" font-family="{FONT_MONO}" '
                f'font-size="10.5" fill="{tcolor}">{esc(label)}</text>',
            ]
        )
        px += pw + 9

    # Cartographic scale bar bottom-left
    lines.extend(
        [
            '  <g transform="translate(36, 248)">',
            f'    <rect x="0" y="0" width="28" height="4" fill="{THEME["yellow"]}"/>',
            '    <rect x="28" y="0" width="28" height="4" fill="#334155"/>',
            '    <rect x="56" y="0" width="28" height="4" fill="#E2E8F0"/>',
            '    <rect x="84" y="0" width="28" height="4" fill="#334155"/>',
            f'    <text x="0" y="15" font-family="{FONT_MONO}" font-size="9" fill="{THEME["text_dim"]}">0</text>',
            f'    <text x="56" y="15" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" fill="{THEME["text_dim"]}">50</text>',
            f'    <text x="112" y="15" text-anchor="end" font-family="{FONT_MONO}" font-size="9" fill="{THEME["text_dim"]}">100 km</text>',
            f'    <text x="128" y="6" font-family="{FONT_MONO}" font-size="9.5" letter-spacing="1" fill="{THEME["text_dim"]}">SCALE 1:250,000 · QANDEEL-01</text>',
            "  </g>",
        ]
    )

    # Right side: Exploded Isometric 5-Layer GIS Stack (inspired by Image 1)
    cx_stack, cy_base = 730.0, 232.0
    dz = 32.0
    ux, uy, vx, vy = 58.0, 20.0, 58.0, 20.0

    layer_specs = [
        ("CONTOURS", "#475569", "#0E121B"),
        ("HYDROGRAPHY", THEME["crimson"], "#140D13"),
        ("NETWORK", "#64748B", "#10141E"),
        ("BUILDINGS", "#94A3B8", "#111622"),
        ("AOI / VECTOR", "#E2E8F0", "#131926"),
    ]

    # Vertical corner frame rails (subtle)
    for cu, cv in [(-1, -1), (1, -1), (1, 1), (-1, 1)]:
        bx, by = iso_pt(cu, cv, 0, cx_stack, cy_base, ux, uy, vx, vy)
        tx, ty = iso_pt(cu, cv, 4 * dz, cx_stack, cy_base, ux, uy, vx, vy)
        lines.append(
            f'  <line x1="{bx:.1f}" y1="{by:.1f}" x2="{tx:.1f}" y2="{ty:.1f}" '
            f'stroke="#1E2533" stroke-width="0.9" stroke-dasharray="2 3"/>'
        )

    for idx, (lname, edge_col, fill_col) in enumerate(layer_specs):
        z = idx * dz
        corners = [
            iso_pt(-1, -1, z, cx_stack, cy_base, ux, uy, vx, vy),
            iso_pt(1, -1, z, cx_stack, cy_base, ux, uy, vx, vy),
            iso_pt(1, 1, z, cx_stack, cy_base, ux, uy, vx, vy),
            iso_pt(-1, 1, z, cx_stack, cy_base, ux, uy, vx, vy),
        ]
        lines.append(
            f'  <polygon points="{fmt_pts(corners)}" fill="{fill_col}" fill-opacity="0.86" '
            f'stroke="{edge_col}" stroke-width="1"/>'
        )

        # Layer-specific spatial cartography inside each isometric plate
        if idx == 0:  # Contours + geodetic rings
            for scale in (0.72, 0.48, 0.26):
                ring = [
                    iso_pt(-scale, -scale * 0.6, z, cx_stack, cy_base, ux, uy, vx, vy),
                    iso_pt(scale * 0.6, -scale, z, cx_stack, cy_base, ux, uy, vx, vy),
                    iso_pt(scale, scale * 0.4, z, cx_stack, cy_base, ux, uy, vx, vy),
                    iso_pt(-scale * 0.3, scale * 0.8, z, cx_stack, cy_base, ux, uy, vx, vy),
                ]
                lines.append(
                    f'  <polygon points="{fmt_pts(ring)}" fill="none" stroke="#64748B" stroke-width="0.8"/>'
                )
            tx, ty = iso_pt(0.25, 0.1, z, cx_stack, cy_base, ux, uy, vx, vy)
            lines.append(f'  <ellipse cx="{tx:.1f}" cy="{ty:.1f}" rx="12" ry="5" stroke="{THEME["yellow"]}" stroke-width="1" fill="none"/>')
            lines.append(f'  <ellipse cx="{tx:.1f}" cy="{ty:.1f}" rx="5" ry="2.2" stroke="{THEME["yellow"]}" stroke-width="1" fill="none"/>')
        elif idx == 1:  # Hydrography (crimson branching streams)
            branches = [
                [(-0.75, -0.3), (-0.25, -0.1), (0.2, 0.25), (0.75, 0.55)],
                [(-0.45, 0.55), (-0.05, 0.2), (0.2, 0.25)],
                [(0.15, -0.65), (0.1, -0.15), (0.2, 0.25)],
                [(0.45, -0.35), (0.48, 0.15), (0.75, 0.55)],
            ]
            for br in branches:
                pts = [iso_pt(u, v, z, cx_stack, cy_base, ux, uy, vx, vy) for u, v in br]
                lines.append(
                    f'  <polyline points="{fmt_pts(pts)}" fill="none" stroke="{THEME["crimson"]}" stroke-width="1.2" opacity="0.9"/>'
                )
        elif idx == 2:  # Network mesh
            net_edges = [
                ((-0.8, -0.2), (0.8, 0.15)),
                ((-0.5, 0.65), (0.55, -0.6)),
                ((-0.2, -0.7), (0.35, 0.7)),
                ((-0.65, 0.1), (0.1, -0.35)),
            ]
            for (u1, v1), (u2, v2) in net_edges:
                p1 = iso_pt(u1, v1, z, cx_stack, cy_base, ux, uy, vx, vy)
                p2 = iso_pt(u2, v2, z, cx_stack, cy_base, ux, uy, vx, vy)
                lines.append(f'  <line x1="{p1[0]:.1f}" y1="{p1[1]:.1f}" x2="{p2[0]:.1f}" y2="{p2[1]:.1f}" stroke="#CBD5E1" stroke-width="0.9" opacity="0.7"/>')
        elif idx == 3:  # Urban building footprints
            for bu, bv, bs in [(-0.4, -0.2, 0.18), (0.05, -0.1, 0.22), (0.35, 0.2, 0.16), (-0.1, 0.35, 0.19), (0.45, -0.35, 0.14)]:
                poly = [
                    iso_pt(bu, bv, z, cx_stack, cy_base, ux, uy, vx, vy),
                    iso_pt(bu + bs, bv, z, cx_stack, cy_base, ux, uy, vx, vy),
                    iso_pt(bu + bs, bv + bs, z, cx_stack, cy_base, ux, uy, vx, vy),
                    iso_pt(bu, bv + bs, z, cx_stack, cy_base, ux, uy, vx, vy),
                ]
                lines.append(f'  <polygon points="{fmt_pts(poly)}" fill="#E2E8F0" fill-opacity="0.35" stroke="#E2E8F0" stroke-width="0.7"/>')
        elif idx == 4:  # Top AOI polygon + highlighted boundary
            aoi = [
                iso_pt(-0.55, -0.4, z, cx_stack, cy_base, ux, uy, vx, vy),
                iso_pt(0.4, -0.55, z, cx_stack, cy_base, ux, uy, vx, vy),
                iso_pt(0.65, 0.25, z, cx_stack, cy_base, ux, uy, vx, vy),
                iso_pt(-0.2, 0.55, z, cx_stack, cy_base, ux, uy, vx, vy),
            ]
            lines.append(f'  <polygon points="{fmt_pts(aoi)}" fill="#FACC15" fill-opacity="0.14" stroke="{THEME["yellow"]}" stroke-width="1.3"/>')

        # Left label beside each layer
        lx, ly = iso_pt(-1.08, 0.3, z, cx_stack, cy_base, ux, uy, vx, vy)
        lines.append(
            f'  <text x="{lx - 4:.1f}" y="{ly + 2:.1f}" text-anchor="end" font-family="{FONT_MONO}" '
            f'font-size="8" letter-spacing="0.8" fill="{THEME["text_muted"]}">{lname}</text>'
        )

    # Vertical datum alignment pins piercing all 5 layers
    for pu, pv, pcol in [(0.25, 0.1, THEME["yellow"]), (-0.25, -0.15, THEME["crimson"]), (0.45, 0.25, THEME["cyan"])]:
        bot = iso_pt(pu, pv, 0, cx_stack, cy_base, ux, uy, vx, vy)
        top = iso_pt(pu, pv, 4 * dz + 16, cx_stack, cy_base, ux, uy, vx, vy)
        lines.append(
            f'  <line x1="{bot[0]:.1f}" y1="{bot[1]:.1f}" x2="{top[0]:.1f}" y2="{top[1]:.1f}" '
            f'stroke="{pcol}" stroke-width="1" stroke-dasharray="2 2" opacity="0.85"/>'
        )
        lines.append(f'  <circle cx="{top[0]:.1f}" cy="{top[1]:.1f}" r="2.6" fill="{pcol}"/>')

    lines.append("</svg>")
    return "\n".join(lines)


def build_pill_button(filename: str, label: str, width: int, primary: bool = False) -> str:
    h = 36
    fill = THEME["yellow"] if primary else THEME["surface"]
    stroke = THEME["yellow"] if primary else THEME["border"]
    tcol = THEME["yellow_dark"] if primary else THEME["text"]
    weight = "700" if primary else "600"
    svg = [
        f'<svg viewBox="0 0 {width} {h}" width="{width}" height="{h}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{esc(label)}">',
        f'  <rect x="0.75" y="0.75" width="{width - 1.5}" height="{h - 1.5}" rx="10" fill="{fill}" stroke="{stroke}" stroke-width="1.2"/>',
        f'  <text x="{width / 2:.1f}" y="22.5" text-anchor="middle" font-family="{FONT_SANS}" font-size="13" font-weight="{weight}" fill="{tcol}">{esc(label)}</text>',
        "</svg>",
    ]
    return "\n".join(svg)


def build_stats_svg(metrics: dict) -> str:
    w, h = 900, 260
    lines = card_shell(w, h, "On GitHub — Live Stats", "dots-stats")
    lines.extend(
        [
            f'  <text x="30" y="38" font-family="{FONT_SANS}" font-size="18" font-weight="700" fill="{THEME["text"]}">On GitHub</text>',
            f'  <text x="870" y="37" text-anchor="end" font-family="{FONT_MONO}" font-size="11" '
            f'fill="{THEME["text_dim"]}">reprojected every night · {esc(metrics["gen_label"])}</text>',
        ]
    )

    tiles = [
        (30, True, f'{metrics["year_total"]:,}', "contributions in", "the last year"),
        (317, False, f'{metrics["best_month_count"]:,}', "most productive month,", metrics["best_month_label"]),
        (604, False, f'{metrics["best_day_count"]:,}', "record for a single day,", metrics["best_day_label"]),
    ]

    for tx, is_yellow, num, line1, line2 in tiles:
        bg = THEME["yellow"] if is_yellow else THEME["surface"]
        stroke = THEME["yellow"] if is_yellow else THEME["border"]
        num_col = THEME["yellow_dark"] if is_yellow else THEME["text"]
        lbl_col = "#1E293B" if is_yellow else THEME["text_muted"]
        lines.extend(
            [
                f'  <rect x="{tx}" y="58" width="266" height="122" rx="12" fill="{bg}" stroke="{stroke}" stroke-width="1.2"/>',
                f'  <text x="{tx + 22}" y="114" font-family="{FONT_SANS}" font-size="42" font-weight="800" '
                f'letter-spacing="-1" fill="{num_col}">{esc(num)}</text>',
                f'  <text x="{tx + 22}" y="142" font-family="{FONT_MONO}" font-size="11" fill="{lbl_col}">{esc(line1)}</text>',
                f'  <text x="{tx + 22}" y="159" font-family="{FONT_MONO}" font-size="11" fill="{lbl_col}">{esc(line2)}</text>',
            ]
        )

    # Bottom live telemetry bar (repos, stars, PRs, language composition)
    rs = metrics["repo_stats"]
    lines.append(f'  <line x1="30" y1="198" x2="870" y2="198" stroke="{THEME["border_subtle"]}" stroke-width="1"/>')
    lines.append(
        f'  <text x="30" y="227" font-family="{FONT_MONO}" font-size="11" fill="{THEME["text_muted"]}">'
        f'REPOS <tspan fill="{THEME["yellow"]}" font-weight="700">{rs["public_repos"]}</tspan>  ·  '
        f'STARS <tspan fill="{THEME["text"]}" font-weight="700">{rs["stars"]}</tspan>  ·  '
        f'OSS PRs <tspan fill="{THEME["text"]}" font-weight="700">4</tspan>  ·  '
        f'FOLLOWERS <tspan fill="{THEME["text"]}" font-weight="700">{rs["followers"]}</tspan>'
        "</text>"
    )

    # Stacked language distribution bar on right
    bar_x, bar_y, bar_w, bar_h = 540, 214, 330, 8
    top_langs = [l for l in rs["top_langs"] if l["pct"] >= 1.0][:3]
    lang_sum = sum(l["pct"] for l in top_langs) or 1.0
    lines.extend(
        [
            "  <defs>",
            f'    <clipPath id="lang-bar-clip"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="4"/></clipPath>',
            "  </defs>",
            f'  <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="4" fill="{THEME["surface"]}"/>',
            '  <g clip-path="url(#lang-bar-clip)">',
        ]
    )
    cur_x = float(bar_x)
    for idx, lang in enumerate(top_langs):
        seg_w = (bar_x + bar_w - cur_x) if idx == len(top_langs) - 1 else round(bar_w * (lang["pct"] / lang_sum), 1)
        col = LANG_COLORS.get(lang["name"], "#94A3B8")
        lines.append(
            f'    <rect x="{cur_x:.1f}" y="{bar_y}" width="{max(seg_w, 0.0):.1f}" height="{bar_h}" fill="{col}"/>'
        )
        cur_x += seg_w
    lines.append("  </g>")

    legend_x = 540.0
    for lang in top_langs:
        col = LANG_COLORS.get(lang["name"], "#94A3B8")
        short_name = "Jupyter" if lang["name"] == "Jupyter Notebook" else lang["name"]
        lines.append(f'  <circle cx="{legend_x + 3:.1f}" cy="239" r="3" fill="{col}"/>')
        lines.append(
            f'  <text x="{legend_x + 10:.1f}" y="242" font-family="{FONT_MONO}" font-size="9.5" '
            f'fill="{THEME["text_dim"]}">{esc(short_name)} {lang["pct"]:.0f}%</text>'
        )
        legend_x += 112.0

    lines.append("</svg>")
    return "\n".join(lines)


def build_terrain_svg(metrics: dict) -> str:
    """Isometric 3D wireframe DEM generated from real 26w x 7d GitHub commits."""
    w, h = 900, 354
    lines = card_shell(w, h, "Contribution Terrain — 3D Isometric DEM", "dots-terrain")
    for rx, ry in [(16, 16), (w - 16, 16), (16, h - 16), (w - 16, h - 16)]:
        lines.append("  " + reticle(rx, ry))

    lines.extend(
        [
            f'  <text x="30" y="38" font-family="{FONT_SANS}" font-size="18" font-weight="700" fill="{THEME["text"]}">Contribution Terrain · DEM</text>',
            f'  <text x="870" y="37" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" '
            f'fill="{THEME["text_dim"]}">26W × 7D WIREFRAME ELEVATION · Z = COMMITS</text>',
        ]
    )

    weeks = metrics["weeks"]
    cols = len(weeks)  # 26
    rows = 7
    counts = [[(weeks[c][r]["count"] or 0) for r in range(rows)] for c in range(cols)]
    max_cnt = max(max(col) for col in counts) or 1

    # Elevation scale using sqrt compression so moderate days remain visible beside spikes
    def elev(cnt: int) -> float:
        if cnt <= 0:
            return 0.0
        return 6.0 + 54.0 * math.sqrt(cnt / max_cnt)

    cx, cy = 326.0, 224.0
    ux, uy, vx, vy = 14.5, 5.2, 18.0, 7.2

    pts: list[list[tuple[float, float]]] = []
    for c in range(cols):
        col_pts = []
        for r in range(rows):
            u = c - (cols - 1) / 2.0
            v = r - (rows - 1) / 2.0
            col_pts.append(iso_pt(u, v, elev(counts[c][r]), cx, cy, ux, uy, vx, vy))
        pts.append(col_pts)

    # Subtle datum shadow footprint beneath terrain
    shadow_corners = [
        iso_pt(-(cols - 1) / 2.0, -(rows - 1) / 2.0, -14, cx, cy, ux, uy, vx, vy),
        iso_pt((cols - 1) / 2.0, -(rows - 1) / 2.0, -14, cx, cy, ux, uy, vx, vy),
        iso_pt((cols - 1) / 2.0, (rows - 1) / 2.0, -14, cx, cy, ux, uy, vx, vy),
        iso_pt(-(cols - 1) / 2.0, (rows - 1) / 2.0, -14, cx, cy, ux, uy, vx, vy),
    ]
    lines.append(
        f'  <polygon points="{fmt_pts(shadow_corners)}" fill="#07090D" stroke="#1B2230" '
        f'stroke-width="1" stroke-dasharray="3 3"/>'
    )

    # Painter's algorithm: draw quads back-to-front (increasing c + r)
    quads: list[tuple[int, int, int]] = []
    for c in range(cols - 1):
        for r in range(rows - 1):
            quads.append((c + r, c, r))
    quads.sort()

    for _, c, r in quads:
        p00 = pts[c][r]
        p10 = pts[c + 1][r]
        p11 = pts[c + 1][r + 1]
        p01 = pts[c][r + 1]
        local_max = max(counts[c][r], counts[c + 1][r], counts[c + 1][r + 1], counts[c][r + 1])

        if local_max == 0:
            stroke = "#1E2534"
            fill = "#0D1017"
            sw = "0.7"
        elif local_max >= max_cnt * 0.65:
            stroke = THEME["yellow"]
            fill = "#1B180B"
            sw = "1.15"
        elif local_max >= max_cnt * 0.25:
            stroke = "#CBD5E1"
            fill = "#121722"
            sw = "0.95"
        else:
            stroke = "#64748B"
            fill = "#0F131C"
            sw = "0.8"

        lines.append(
            f'  <polygon points="{fmt_pts([p00, p10, p11, p01])}" fill="{fill}" '
            f'fill-opacity="0.88" stroke="{stroke}" stroke-width="{sw}" stroke-linejoin="round"/>'
        )

    # Vertical telemetry beams + glowing orbs on top 5 peaks (Image 2 signature!)
    flat_days = []
    for c in range(cols):
        for r in range(rows):
            cnt = weeks[c][r]["count"] or 0
            if cnt > 0:
                flat_days.append((cnt, c, r, weeks[c][r]["date"]))
    flat_days.sort(reverse=True)

    beam_colors = [THEME["yellow"], THEME["crimson"], THEME["cyan"], THEME["violet"], THEME["emerald"]]
    # Keep peaks visually separated by at least 2 weeks when possible
    chosen_peaks: list[tuple[int, int, int, str]] = []
    for item in flat_days:
        if all(abs(item[1] - p[1]) >= 2 for p in chosen_peaks):
            chosen_peaks.append(item)
        if len(chosen_peaks) == 5:
            break
    if not chosen_peaks and flat_days:
        chosen_peaks = flat_days[:3]

    for idx, (cnt, c, r, d_str) in enumerate(chosen_peaks):
        px, py = pts[c][r]
        bcol = beam_colors[idx % len(beam_colors)]
        top_y = 66.0 + (idx % 2) * 16.0
        lines.append(
            f'  <line x1="{px:.1f}" y1="{py:.1f}" x2="{px:.1f}" y2="{top_y:.1f}" '
            f'stroke="{bcol}" stroke-width="1.2" opacity="0.85"/>'
        )
        lines.append(f'  <circle cx="{px:.1f}" cy="{py:.1f}" r="2.2" fill="{bcol}"/>')
        lines.append(f'  <circle cx="{px:.1f}" cy="{top_y:.1f}" r="4.5" fill="{bcol}" opacity="0.25"/>')
        lines.append(f'  <circle cx="{px:.1f}" cy="{top_y:.1f}" r="2.8" fill="{bcol}"/>')
        if idx < 3:
            dt_obj = dt.date.fromisoformat(d_str)
            tag = f"{cnt}c · {dt_obj.day} {MONTH_ABBR[dt_obj.month - 1]}"
            lines.append(
                f'  <text x="{px + 6:.1f}" y="{top_y + 3:.1f}" font-family="{FONT_MONO}" '
                f'font-size="8.5" fill="{bcol}">{esc(tag)}</text>'
            )

    # Axis labels on terrain edges
    ax_left = iso_pt(-(cols - 1) / 2.0, (rows - 1) / 2.0 + 0.6, -14, cx, cy, ux, uy, vx, vy)
    ax_right = iso_pt((cols - 1) / 2.0, (rows - 1) / 2.0 + 0.6, -14, cx, cy, ux, uy, vx, vy)
    lines.append(
        f'  <text x="{ax_left[0]:.1f}" y="{ax_left[1] + 10:.1f}" font-family="{FONT_MONO}" '
        f'font-size="8.5" fill="{THEME["text_dim"]}">W-26</text>'
    )
    lines.append(
        f'  <text x="{ax_right[0]:.1f}" y="{ax_right[1] + 10:.1f}" text-anchor="end" font-family="{FONT_MONO}" '
        f'font-size="8.5" fill="{THEME["text_dim"]}">NOW · DAY 0-6</text>'
    )

    # Right telemetry panel
    px0, py0, pw, ph = 628, 62, 242, 266
    lines.append(
        f'  <rect x="{px0}" y="{py0}" width="{pw}" height="{ph}" rx="12" '
        f'fill="{THEME["surface"]}" stroke="{THEME["border"]}" stroke-width="1.1"/>'
    )
    lines.append(
        f'  <circle cx="{px0 + 20}" cy="{py0 + 25}" r="3.5" fill="{THEME["emerald"]}"/>'
    )
    lines.append(
        f'  <text x="{px0 + 32}" y="{py0 + 29}" font-family="{FONT_MONO}" font-size="10.5" '
        f'font-weight="700" letter-spacing="1.2" fill="{THEME["text"]}">TERRAIN TELEMETRY</text>'
    )
    lines.append(f'  <line x1="{px0 + 16}" y1="{py0 + 44}" x2="{px0 + pw - 16}" y2="{py0 + 44}" stroke="{THEME["border_subtle"]}"/>')

    streak_label = "CURRENT STREAK" if metrics["streak"] > 0 else "LONGEST STREAK"
    streak_val = metrics["streak"] if metrics["streak"] > 0 else metrics["longest_streak"]
    stats_rows = [
        ("PEAK ELEVATION", f"{max_cnt} commits", THEME["yellow"]),
        ("6M VOLUME", f'{metrics["six_month_total"]:,} commits', THEME["text"]),
        ("ACTIVE CELLS", f'{metrics["active_6m"]} / {metrics["total_cells_6m"]} d', THEME["cyan"]),
        (streak_label, f"{streak_val} days", THEME["crimson"]),
    ]
    ry = py0 + 72
    for label, val, col in stats_rows:
        lines.append(f'  <text x="{px0 + 18}" y="{ry}" font-family="{FONT_MONO}" font-size="9.5" fill="{THEME["text_dim"]}">{label}</text>')
        lines.append(f'  <text x="{px0 + pw - 18}" y="{ry}" text-anchor="end" font-family="{FONT_MONO}" font-size="11.5" font-weight="700" fill="{col}">{esc(val)}</text>')
        ry += 32

    lines.append(f'  <line x1="{px0 + 16}" y1="{py0 + 196}" x2="{px0 + pw - 16}" y2="{py0 + 196}" stroke="{THEME["border_subtle"]}"/>')
    lines.append(f'  <text x="{px0 + 18}" y="{py0 + 216}" font-family="{FONT_MONO}" font-size="9" fill="{THEME["text_dim"]}">ELEVATION RAMP</text>')

    ramp_items = [("DATUM", "#1E2534"), ("LOW", "#64748B"), ("MID", "#CBD5E1"), ("PEAK", THEME["yellow"])]
    rx_cur = px0 + 18
    for rname, rcol in ramp_items:
        lines.append(f'  <rect x="{rx_cur}" y="{py0 + 226}" width="10" height="10" rx="2" fill="{rcol}"/>')
        lines.append(f'  <text x="{rx_cur + 14}" y="{py0 + 234}" font-family="{FONT_MONO}" font-size="8.5" fill="{THEME["text_muted"]}">{rname}</text>')
        rx_cur += 52

    lines.append(
        f'  <text x="{px0 + 18}" y="{py0 + 254}" font-family="{FONT_MONO}" font-size="8.5" '
        f'fill="{THEME["text_dim"]}">PROJ: ISO-30° · SQRT Z-SCALE</text>'
    )
    lines.append("</svg>")
    return "\n".join(lines)


def build_heatmap_svg(metrics: dict) -> str:
    w, h = 900, 294
    lines = card_shell(w, h, "6-Month Contribution Heatmap", "dots-heat")

    lines.append(
        f'  <text x="30" y="38" font-family="{FONT_SANS}" font-size="18" font-weight="700" fill="{THEME["text"]}">'
        f'<tspan fill="{THEME["yellow"]}">{metrics["six_month_total"]:,}</tspan> contributions in the last 6 months</text>'
    )
    lines.append(
        f'  <text x="870" y="37" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" '
        f'fill="{THEME["text_dim"]}">RASTER MATRIX · CELL = COMMITS / DAY</text>'
    )

    weeks = metrics["weeks"]
    x0, y0 = 76, 74
    step_x, step_y = 30, 26
    cell_w, cell_h = 24, 21

    # Day-of-week labels
    for r, dname in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        lines.append(
            f'  <text x="64" y="{y0 + r * step_y + 14}" text-anchor="end" font-family="{FONT_MONO}" '
            f'font-size="9.5" fill="{THEME["text_dim"]}">{dname}</text>'
        )

    # Month labels when a column starts a new month
    last_month = None
    for c, col in enumerate(weeks):
        first_date = dt.date.fromisoformat(col[0]["date"])
        if first_date.month != last_month and c < len(weeks) - 1:
            lines.append(
                f'  <text x="{x0 + c * step_x}" y="62" font-family="{FONT_MONO}" font-size="10" '
                f'fill="{THEME["text_muted"]}">{MONTH_ABBR[first_date.month - 1]}</text>'
            )
            last_month = first_date.month

    for c, col in enumerate(weeks):
        for r, cell in enumerate(col):
            cnt = cell["count"]
            if cnt is None:
                continue
            lvl = cell["level"]
            if cnt > 0 and lvl == 0:
                lvl = 1
            bg = THEME["heat"][min(max(lvl, 0), 4)]
            cx = x0 + c * step_x
            cy = y0 + r * step_y
            stroke = "#2A2410" if lvl == 1 else ("#1C2230" if lvl == 0 else bg)
            lines.append(
                f'  <rect x="{cx}" y="{cy}" width="{cell_w}" height="{cell_h}" rx="4" '
                f'fill="{bg}" stroke="{stroke}" stroke-width="0.8"/>'
            )
            if cnt > 0:
                tcol = THEME["yellow_dark"] if lvl >= 3 else "#FDE68A"
                fsize = "9" if cnt < 100 else "7.5"
                lines.append(
                    f'  <text x="{cx + cell_w / 2:.1f}" y="{cy + 14}" text-anchor="middle" '
                    f'font-family="{FONT_MONO}" font-size="{fsize}" font-weight="700" fill="{tcol}">{cnt}</text>'
                )

    lines.append(
        f'  <text x="76" y="274" font-family="{FONT_MONO}" font-size="10" fill="{THEME["text_dim"]}">contributions per day</text>'
    )
    lines.append(
        f'  <text x="716" y="274" text-anchor="end" font-family="{FONT_MONO}" font-size="10" fill="{THEME["text_dim"]}">Less</text>'
    )
    for i, col in enumerate(THEME["heat"]):
        lines.append(f'  <rect x="{726 + i * 18}" y="264" width="12" height="12" rx="3" fill="{col}"/>')
    lines.append(
        f'  <text x="822" y="274" font-family="{FONT_MONO}" font-size="10" fill="{THEME["text_dim"]}">more</text>'
    )
    lines.append("</svg>")
    return "\n".join(lines)


def build_dossier_svg() -> str:
    w, h = 900, 404
    lines = card_shell(w, h, "Spatial Stack & Shipped Systems", "dots-dossier")
    for rx, ry in [(16, 16), (w - 16, 16), (16, h - 16), (w - 16, h - 16)]:
        lines.append("  " + reticle(rx, ry))

    lines.extend(
        [
            f'  <text x="30" y="38" font-family="{FONT_SANS}" font-size="18" font-weight="700" fill="{THEME["text"]}">Spatial Stack &amp; Shipped Systems</text>',
            f'  <text x="870" y="37" text-anchor="end" font-family="{FONT_MONO}" font-size="10.5" fill="{THEME["text_dim"]}">ARCHITECTURE LAYERS · FIG. 02</text>',
        ]
    )

    # Left: Exploded 4-layer architecture stack
    cx_s, cy_s = 132.0, 294.0
    dz = 52.0
    ux, uy, vx, vy = 44.0, 15.0, 44.0, 15.0
    arch_layers = [
        ("L1 · FULL-STACK", "Python · React · Node · TS", "#64748B"),
        ("L2 · GEODESY & GIS", "SIGMA · WiFi CSI · leafmap · QGIS", THEME["cyan"]),
        ("L3 · EO & VISION", "GDAL · GeoTIFF · TensorFlow · SAM", THEME["crimson"]),
        ("L4 · NEURAL & 3D", "NeRF · Scene Change · PyTorch", THEME["yellow"]),
    ]

    for cu, cv in [(-1, -1), (1, 1)]:
        b = iso_pt(cu, cv, 0, cx_s, cy_s, ux, uy, vx, vy)
        t = iso_pt(cu, cv, 3 * dz, cx_s, cy_s, ux, uy, vx, vy)
        lines.append(f'  <line x1="{b[0]:.1f}" y1="{b[1]:.1f}" x2="{t[0]:.1f}" y2="{t[1]:.1f}" stroke="#1F2636" stroke-dasharray="2 3"/>')

    for i, (lname, ldesc, lcol) in enumerate(arch_layers):
        z = i * dz
        corners = [
            iso_pt(-1, -1, z, cx_s, cy_s, ux, uy, vx, vy),
            iso_pt(1, -1, z, cx_s, cy_s, ux, uy, vx, vy),
            iso_pt(1, 1, z, cx_s, cy_s, ux, uy, vx, vy),
            iso_pt(-1, 1, z, cx_s, cy_s, ux, uy, vx, vy),
        ]
        lines.append(
            f'  <polygon points="{fmt_pts(corners)}" fill="{THEME["surface"]}" fill-opacity="0.92" stroke="{lcol}" stroke-width="1.2"/>'
        )
        anchor = iso_pt(1, 0, z, cx_s, cy_s, ux, uy, vx, vy)
        tx = 214.0
        ty = anchor[1]
        lines.append(f'  <line x1="{anchor[0]:.1f}" y1="{ty:.1f}" x2="{tx - 6:.1f}" y2="{ty:.1f}" stroke="#334155" stroke-width="1"/>')
        lines.append(f'  <circle cx="{anchor[0]:.1f}" cy="{ty:.1f}" r="2.3" fill="{lcol}"/>')
        lines.append(f'  <text x="{tx}" y="{ty - 2:.1f}" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" fill="{lcol}">{esc(lname)}</text>')
        lines.append(f'  <text x="{tx}" y="{ty + 12:.1f}" font-family="{FONT_MONO}" font-size="9.5" fill="{THEME["text_muted"]}">{esc(ldesc)}</text>')

    # Divider
    lines.append(f'  <line x1="406" y1="62" x2="406" y2="344" stroke="{THEME["border_subtle"]}" stroke-width="1"/>')

    # Right: Shipped systems + OSS PRs
    lines.append(f'  <text x="428" y="76" font-family="{FONT_MONO}" font-size="10.5" font-weight="700" letter-spacing="1.2" fill="{THEME["text_dim"]}">SHIPPED SYSTEMS</text>')
    py = 96
    for pname, dot_col, pdesc in PROJECTS:
        lines.append(f'  <circle cx="433" cy="{py}" r="3.2" fill="{dot_col}"/>')
        lines.append(f'  <text x="444" y="{py + 3.5}" font-family="{FONT_MONO}" font-size="11" font-weight="700" fill="{THEME["text"]}">{esc(pname)}</text>')
        lines.append(f'  <text x="444" y="{py + 18}" font-family="{FONT_SANS}" font-size="11.5" fill="{THEME["text_muted"]}">{esc(pdesc)}</text>')
        py += 36

    lines.append(f'  <text x="428" y="318" font-family="{FONT_MONO}" font-size="10" letter-spacing="1.2" fill="{THEME["text_dim"]}">OPEN SOURCE PRs</text>')
    ox = 428
    for repo, pr in OS_PRS:
        label = f"{repo} · {pr}"
        pw = int(len(label) * 5.7 + 14)
        lines.append(f'  <rect x="{ox}" y="326" width="{pw}" height="22" rx="6" fill="{THEME["surface"]}" stroke="{THEME["border"]}"/>')
        lines.append(f'  <text x="{ox + pw / 2:.1f}" y="340.5" text-anchor="middle" font-family="{FONT_MONO}" font-size="9" fill="#CBD5E1">{esc(label)}</text>')
        ox += pw + 7

    # Bottom status bar
    lines.append(f'  <line x1="30" y1="362" x2="870" y2="362" stroke="{THEME["border_subtle"]}"/>')
    lines.append(f'  <circle cx="38" cy="382" r="4" fill="{THEME["emerald"]}"/>')
    lines.append(
        f'  <text x="50" y="385" font-family="{FONT_MONO}" font-size="10.5" fill="{THEME["text_muted"]}">'
        f'STATUS: <tspan fill="{THEME["text"]}" font-weight="700">BUILDING</tspan> · '
        f'Open to Geospatial AI &amp; Research Collaborations · qandeelf.2003@gmail.com</text>'
    )
    lines.append(
        f'  <text x="870" y="385" text-anchor="end" font-family="{FONT_MONO}" font-size="10" fill="{THEME["text_dim"]}">2024 → present</text>'
    )
    lines.append("</svg>")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build spatial GitHub profile SVGs.")
    parser.add_argument("--offline", action="store_true", help="Use cached snapshot.json if present.")
    args = parser.parse_args()

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    payload = collect_data(USERNAME, offline=args.offline)
    metrics = compute_metrics(payload)

    outputs = {
        "hero.svg": build_hero_svg(),
        "github-stats.svg": build_stats_svg(metrics),
        "terrain.svg": build_terrain_svg(metrics),
        "heatmap.svg": build_heatmap_svg(metrics),
        "spatial-dossier.svg": build_dossier_svg(),
        "btn-site.svg": build_pill_button("btn-site.svg", "qandeel-fatima.vercel.app", 198, primary=True),
        "btn-linkedin.svg": build_pill_button("btn-linkedin.svg", "LinkedIn", 98),
        "btn-x.svg": build_pill_button("btn-x.svg", "X  @saturndxst", 142),
        "btn-email.svg": build_pill_button("btn-email.svg", "Email", 84),
        "btn-github.svg": build_pill_button("btn-github.svg", "GitHub  @Qandeel-01", 164),
    }

    for name, content in outputs.items():
        (ASSETS_DIR / name).write_text(content, encoding="utf-8", newline="\n")
        print(f"wrote assets/{name}")


if __name__ == "__main__":
    main()
