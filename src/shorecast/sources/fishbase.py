"""FishBase species pages -> structured facts.

Nothing here is typed by hand. Each field is parsed out of the cached HTML of the
species summary page or its country list, and every species record keeps the URL it
came from so a reader can check it. Missing fields stay None; they are never filled
with a plausible-looking number.
"""
from __future__ import annotations

import re
from html import unescape

SUMMARY_URL = "https://www.fishbase.se/summary/{slug}.html"
COUNTRY_URL = "https://www.fishbase.se/Country/CountryList.php?ID={fid}"

MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


def _text(html: str) -> str:
    t = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    t = re.sub(r"<style.*?</style>", " ", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    t = unescape(t)
    t = re.sub(r"[ \t\r\f\v]+", " ", t)
    return "\n".join(line.strip() for line in t.split("\n") if line.strip())


def _section(text: str, start: str, ends: list[str], limit: int = 1200) -> str | None:
    i = text.find(start)
    if i < 0:
        return None
    j = len(text)
    for e in ends:
        k = text.find(e, i + len(start))
        if k > i:
            j = min(j, k)
    seg = re.sub(r"\s+", " ", text[i:min(j, i + limit)]).strip()
    return seg or None


def fishbase_id(html: str) -> str | None:
    m = re.search(r"CountryList\.php\?ID=(\d+)", html)
    return m.group(1) if m else None


def parse_species(slug: str, html: str) -> dict:
    text = _text(html)
    title = re.search(r"<title>\s*([^<]+)</title>", html)
    sci = common = None
    if title:
        parts = [p.strip() for p in title.group(1).split(",")]
        sci = parts[0] or None
        common = parts[1].split(":")[0].strip() if len(parts) > 1 and parts[1].strip() else None

    env = _section(text, "Environment:", ["Distribution", "Length at first maturity"], 500)
    dist = _section(text, "Distribution", ["Length at first maturity", "Short description"], 900)
    spawn = _section(text, "Spawning", ["Eggs", "Fecundity", "Larvae"], 900)

    depth_min = depth_max = depth_typ_min = depth_typ_max = None
    temp_min = temp_max = None
    milieu = None
    if env:
        m = re.search(r"depth range\s*([\d.]+|\?)\s*-\s*([\d.]+|\?)\s*m", env)
        if m:
            depth_min = None if m.group(1) == "?" else float(m.group(1))
            depth_max = None if m.group(2) == "?" else float(m.group(2))
        m = re.search(r"usually\s*([\d.]+)\s*-\s*([\d.]+)\s*m", env)
        if m:
            depth_typ_min, depth_typ_max = float(m.group(1)), float(m.group(2))
        m = re.search(r"([\d.]+)\s*°C\s*-\s*([\d.]+)\s*°C", env)
        if m:
            temp_min, temp_max = float(m.group(1)), float(m.group(2))
        head = env.split(";")
        milieu = ", ".join(h.strip() for h in head[:4] if h.strip()) or None

    months = spawning_months(spawn or "")
    return {
        "slug": slug,
        "scientific_name": sci,
        "common_name_en": common,
        "url": SUMMARY_URL.format(slug=slug),
        "milieu": milieu,
        "depth_min_m": depth_min,
        "depth_max_m": depth_max,
        "depth_typical_min_m": depth_typ_min,
        "depth_typical_max_m": depth_typ_max,
        "temp_min_c": temp_min,
        "temp_max_c": temp_max,
        "distribution_text": dist,
        "spawning_text": (spawn or "")[:600] or None,
        "spawning_months": months,
    }


def spawning_months(spawn_text: str) -> list[str] | None:
    """Month names in the spawning paragraph, expanded when a 'from X to Y' range is present."""
    if not spawn_text:
        return None
    found = [m for m in MONTHS if re.search(rf"\b{m}\b", spawn_text, re.I)]
    if not found:
        return None
    rng = re.search(r"from\s+(" + "|".join(MONTHS) + r")\s+(?:to|through|until|-)\s+(" + "|".join(MONTHS) + r")",
                    spawn_text, re.I)
    if rng:
        a = MONTHS.index(rng.group(1).capitalize())
        b = MONTHS.index(rng.group(2).capitalize())
        if a <= b:
            return [MONTHS[i] for i in range(a, b + 1)]
        return [MONTHS[i % 12] for i in range(a, a + (b - a) % 12 + 1)]
    return sorted(set(found), key=MONTHS.index)


def parse_country_list(html: str, country: str = "Egypt") -> dict | None:
    """Find the country row: country, ISO code, status, presence, water type.

    The table is parsed as a token stream rather than by line, because the HTML line
    structure differs between pages; a row is recognised by the ISO code that follows
    the country name.
    """
    tokens = _text(html).split()
    for i, tok in enumerate(tokens):
        if tok == country and i + 4 < len(tokens) and re.fullmatch(r"[A-Z]{3}", tokens[i + 1] or ""):
            return {"country": tok, "iso": tokens[i + 1], "status": tokens[i + 2],
                    "presence": tokens[i + 3], "water": tokens[i + 4]}
    return None


def parse_common_names(html: str, language: str = "Arabic") -> list[str]:
    """Arabic common names from the FishBase common-names page, if the page lists any."""
    text = _text(html)
    names: list[str] = []
    lines = [l.strip() for l in text.split("\n")]
    for idx, line in enumerate(lines):
        if line.lower() == language.lower():
            for cand in lines[idx + 1: idx + 4]:
                if re.search(r"[\u0600-\u06FF]", cand):
                    names.append(cand)
                    break
    return names
