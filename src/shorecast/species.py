"""The species list: which species, and how each one is classified.

Two different kinds of statement live here and they are kept apart on purpose:

  * facts      - scientific name, depth range, temperature range, distribution,
                 spawning season, Egypt presence: parsed from FishBase (see sources/fishbase.py)
  * judgement  - the guild assignment and the "targetable from this beach" flag:
                 the author's classification, labelled as such in the report

A species only appears in the recommendations if FishBase's own depth range reaches the
shallow water a shore cast can cover. Species that fail that test are listed with the
reason, not quietly dropped.
"""
from __future__ import annotations

from dataclasses import dataclass, field

# slug -> (guild, note, conflict)
SPECIES = [
    # surf zone / open sand beach
    ("Umbrina-cirrosa", "surf", "demersal, shallow coastal sand and surf", None),
    ("Pomatomus-saltatrix", "surf", "pelagic but a classic surf-zone predator", None),
    ("Solea-solea", "surf", "flatfish on shallow sand", None),
    ("Solea-aegyptiaca", "surf", "Egyptian sole; the only species here whose FishBase range starts in the shallows and whose Egypt record is explicit", None),
    ("Lithognathus-mormyrus", "surf", "named in the surf-zone literature as a surf-bream genus", None),
    ("Dicentrarchus-punctatus", "surf", "spotted seabass, shallow coastal", None),
    # structure: rock, jetty, seagrass edge
    ("Sparus-aurata", "structure", "seabream around structure and seagrass", None),
    ("Diplodus-sargus", "structure", "white seabream, rocky and seagrass", None),
    ("Diplodus-vulgaris", "structure", "two-banded seabream, rocky", None),
    ("Oblada-melanura", "structure", "saddled bream, rocky", None),
    ("Sarpa-salpa", "structure", "salema, seagrass grazer", None),
    ("Dentex-dentex", "structure", "dentex, rocky", None),
    ("Mullus-surmuletus", "structure", "red mullet, sandy-muddy near structure", None),
    ("Pagrus-pagrus", "structure", "red porgy, rocky", None),
    ("Boops-boops", "structure", "bogue, mid-water near structure", None),
    ("Epinephelus-aeneus", "structure", "white grouper, rocky", "FishBase depth range starts at 20 m: not a surf-zone fish at this spot"),
    # pelagic inshore
    ("Trachurus-mediterraneus", "pelagic", "horse mackerel, inshore pelagic", None),
    ("Lichia-amia", "pelagic", "leerfish, inshore predator", None),
    ("Sphyraena-sphyraena", "pelagic", "barracuda, inshore predator", None),
    ("Sardinella-aurita", "pelagic", "round sardinella, inshore pelagic", None),
    ("Engraulis-encrasicolus", "pelagic", "anchovy, inshore pelagic", None),
    # estuary / river mouth
    ("Mugil-cephalus", "estuary", "flathead mullet, enters the mouth and lagoons", None),
    ("Chelon-ramada", "estuary", "thinlip mullet, estuarine", None),
    ("Anguilla-anguilla", "estuary", "European eel, estuarine and nocturnal", None),
    ("Dicentrarchus-labrax", "estuary", "European seabass, estuary-associated", "FishBase depth range 10-100 m; adults are not a surf-zone target, juveniles in the mouth are"),
    # offshore: listed to show what the filter excluded
    ("Pagellus-erythrinus", "structure", "pandora, deeper water", "FishBase depth range starts at 20 m"),
    ("Argyrosomus-regius", "surf", "meagre", "FishBase gives 15-300 m, but angling practice treats meagre as a beach species; unresolved, so excluded from the shore list"),
]

SHORE_REACHABLE_MAX_DEPTH_M = 5.0  # a long shore cast covers roughly the first few metres of water


@dataclass
class Species:
    slug: str
    guild: str
    note: str
    conflict: str | None = None
    facts: dict = field(default_factory=dict)
    egypt: dict | None = None
    arabic_names: list[str] = field(default_factory=list)

    @property
    def scientific_name(self) -> str:
        return self.facts.get("scientific_name") or self.slug.replace("-", " ")

    @property
    def shore_reachable(self) -> bool:
        dmin = self.facts.get("depth_min_m")
        return dmin is not None and dmin <= SHORE_REACHABLE_MAX_DEPTH_M

    @property
    def shore_verdict(self) -> str:
        if self.facts.get("depth_min_m") is None:
            return "unknown: FishBase page has no depth range"
        if self.shore_reachable:
            return f"shore-castable: FishBase depth range starts at {self.facts['depth_min_m']:.0f} m"
        return f"not shore-castable: FishBase depth range starts at {self.facts['depth_min_m']:.0f} m"

    def as_row(self) -> dict:
        f = self.facts
        return {
            "slug": self.slug,
            "scientific_name": self.scientific_name,
            "arabic": ", ".join(self.arabic_names) if self.arabic_names else None,
            "guild": self.guild,
            "depth_min_m": f.get("depth_min_m"),
            "depth_max_m": f.get("depth_max_m"),
            "temp_min_c": f.get("temp_min_c"),
            "temp_max_c": f.get("temp_max_c"),
            "spawning_months": ", ".join(f.get("spawning_months") or []) or None,
            "egypt_status": (self.egypt or {}).get("status"),
            "egypt_present": bool(self.egypt),
            "shore_reachable": self.shore_reachable,
            "shore_verdict": self.shore_verdict,
            "conflict": self.conflict,
            "note": self.note,
            "source_url": f.get("url"),
        }


def build_species(facts_by_slug: dict, egypt_by_slug: dict, arabic_by_slug: dict) -> list[Species]:
    out = []
    for slug, guild, note, conflict in SPECIES:
        if slug not in facts_by_slug:
            raise KeyError(f"no FishBase facts cached for {slug}")
        s = Species(slug=slug, guild=guild, note=note, conflict=conflict,
                    facts=facts_by_slug[slug], egypt=egypt_by_slug.get(slug),
                    arabic_names=arabic_by_slug.get(slug, []))
        out.append(s)
    return out


def targetable(species: list[Species], guild: str) -> list[Species]:
    """Species a shore cast can actually reach, for one guild."""
    return [s for s in species if s.guild == guild and s.shore_reachable]
