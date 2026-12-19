# Shore-fishing conditions model: Ahmed's beach east of the Damietta mouth

_Generated 2026-12-19 00:26 UTC from 104,856 hours of archived conditions (2015-01-01 to 2026-12-18) and a 168-hour forecast._

## What this is, in one paragraph

A pipeline that answers one question for one beach: **is this a good window to fish from the shore here, and what for**. It pulls real archived and forecast conditions for the exact coordinates, scores every hour against a written-down rule set, finds the windows worth going for, and says which group of species the water suits. Nothing in it is a wrapper around a single API call: the scoring rules, the shore direction, the species table and the validation are all computed and stored, and every raw response is cached with its URL and SHA-256 so the whole thing rebuilds offline.

## Read this before the numbers

| | |
|---|---|
| **Measured** | Nothing at the spot. There is no buoy, no tide gauge and no catch record here. |
| **Modelled** | Wave height, wave period, sea-surface temperature, tide, wind, pressure and rain: all numerical model output, on grid cells between 2.6 km (waves) and about 28 km (ERA5 wind) from the beach (see the source table). |
| **Computed** | The shoreline direction, the wave power, the clarity index, the score, the windows and the validation statistics. |
| **Unknown** | The depth profile and bottom type at the spot, so the breaker height is not modelled; historical tide; whether fish are there on any given night. |

The score is an **index against this spot's own record**, not a probability and not a catch rate. Bands are the 90th, 70th, 40th and 15th percentiles of 104,856 historical hours: 'excellent' means better than 90% of hours here, not 'you will catch fish'.

## The spot and which way the sea lies

Coordinates **31.522667, 31.849778** (the user's own, stated Nov 2026). OpenStreetMap puts the waterline 15.9 m from this point, so it is a beach position, not an inland one.

- Shoreline runs along bearing **102.0°** (measured from the OSM coastline way over a 2000 m window, in way order).
- Seaward direction **12.0°** (right-hand normal of the coastline's direction of travel, the OSM convention that water lies to the right).
- Cross-check: the marine model's sea grid cell lies on bearing 48.5°, 36.6° from the computed normal, so the two agree on the seaward side.
- Beach mapped in OSM: yes; nearest breakwater or groyne: 1191.0 m.

Why this matters: a wind from 12° is onshore here and a wind from 192° is offshore. Guessing that direction would flip every wind- and wave-related score, so it is computed rather than assumed.

## Data sources

| source | kind | resolution | HTTP | sha256 (first 16) |
|---|---|---|---|---|
| Open-Meteo Historical Weather API (ERA5 reanalysis) | reanalysis | 0.25 deg (~28 km) grid | 200 | c62bd25bf7c4ec45 |
| Open-Meteo Marine API, historical mode (wave model) | model | response grid cell 31.5417N 31.8750E; the API's wave models are 5-9 km | 200 | 91da76e3331942fb |
| Open-Meteo Forecast API | model | seamless best-match blend of high-resolution models | 200 | a108b441ad881970 |
| Open-Meteo Marine API, forecast mode | model | response grid cell 31.5417N 31.8750E | 200 | f5410748d92163af |
| OpenStreetMap coastline via the Overpass API | curated | vector coastline, ODbL | 200 | 817756b49d42dc9a |
| FishBase species pages and country lists | curated | species level | 200 | ec451f74cd74f397 |
| Mehanna & Farouk 2021, Length-weight relationships of 60 fish species from the eastern Mediterranean, Egypt (GFCM-GSA 26) | curated | species level, Egyptian Mediterranean (GSA 26) | 200 | cfbf0fd62c9eb681 |
| Olds et al. 2017, The ecology of fish in the surf zones of ocean beaches: a global review, Fish and Fisheries 18:1-12 | curated | review of 152 studies | - | - |

Full provenance, including the exact URL, fetch time and byte count for every cached response, is in `data/raw/manifest.json` and in the `sources` table of `db/shorecast.sqlite`.

Caveats worth reading twice:

- **Open-Meteo Historical Weather API (ERA5 reanalysis)**: A 0.25 deg cell cannot resolve a sea breeze at a beach. Wind here is a regional value, not what a rod feels on the sand.
- **Open-Meteo Marine API**: Wave height is the model's significant wave height at the cell, not the breaker height on this beach. Breaking height needs the local bathymetry, which this project does not have.
- **Open-Meteo Forecast API**: Forecast skill falls with lead time; a day-7 window is an outlook, not a promise.
- **Open-Meteo Marine API**: The API's own note: tides and currents are computed at 0.08 deg (~8 km) and 'accuracy at coastal areas is limited ... not suitable for coastal navigation'.
- **OpenStreetMap coastline via the Overpass API**: OSM is crowd-sourced. The coastline here is accurate to a few metres, which is enough for a wind sector and not enough for a casting distance.
- **FishBase species pages and country lists**: Depth ranges describe the species across its whole range, not this beach. Country lists are known to be incomplete for some species.
- **Mehanna & Farouk 2021**: Trawl and survey catch, not shore catch.
- **Olds et al. 2017**: Global and mostly temperate; none of the reviewed studies is on this coast.

## The model

Six components, each 0-100, combined with the weights below. Missing data drops a component and renormalises the weights instead of scoring it zero. Four hard safety gates override everything: a gated hour scores 0.

| component | weight | what it is |
|---|---|---|
| castability | 0.20 | see rule table |
| sea_state | 0.30 | see rule table |
| clarity | 0.15 | see rule table |
| thermal | 0.20 | see rule table |
| light | 0.10 | see rule table |
| pressure | 0.05 | see rule table |

| gate | threshold | basis |
|---|---|---|
| gust_kmh | 50.0 | cited: WMO Beaufort scale: Bft 7 (near gale) begins at 50 km/h |
| wave_height_m | 1.6 | heuristic: shore-break on an open sand beach; WMO sea state 4 (moderate) starts at 1.25 m and this gate sits above it |
| convective_mm | 4.0 | heuristic: 4 mm in an hour with 40 km/h gusts implies an active convective cell; lightning risk on an open beach |
| convective_gust_kmh | 40.0 | heuristic: same as above |

### Every rule, with its basis

`cited` = from a publication; `computed` = arithmetic from data or a standard formula; `heuristic` = the author's judgement for shore fishing, with the reasoning given. No rule is presented as a measured fact.

**wind_castability** (castability, *heuristic*)  
100 for sustained wind <= 4 m/s, falling linearly to 0 at 12 m/s; multiplied down by up to 25% for a strong cross-shore component  
> Casting distance and line control degrade with wind; 4 m/s is comfortable, 12 m/s is not fishable with light shore tackle.

**clarity_fit** (clarity, *heuristic*)  
Score peaks inside the guild clarity band and falls linearly outside it  
> Classic shore-fishing practice: some colour in the water helps in the surf, clear water suits structure fishing. The published evidence is explicitly inconclusive - Olds et al. 2017 report 'no consensus' on turbidity effects in surf zones.

**clarity_index** (clarity, *computed*)  
Clarity = 100 * (1 - (0.5*wave_power_norm + 0.3*wind_norm + 0.2*rain48h_norm)); wave power is deep-water flux 0.4906*Hs^2*T kW/m  
> Deep-water wave energy flux P = rho*g^2*Hs^2*T/(64*pi) with rho=1025 kg/m3, g=9.81 m/s2, i.e. P[kW/m] = 0.4906*Hs^2*T. Mixing weights are heuristic.

**light** (light, *heuristic*)  
100 inside a dawn or dusk window (sunrise -30/+120 min, sunset -120/+30 min), 55 at night, 40 in the middle of the day  
> Low light concentrates feeding activity for most inshore predators. Olds et al. 2017 note 36 surf-zone studies on temporal variation including time of day, but the direction of the effect is species-specific.

**pressure_trend** (pressure, *heuristic*)  
80 when pressure fell >= 1.5 hPa in 3 h, 50 when stable, 40 when it rose >= 1.5 hPa in 3 h  
> Angling folklore with weak published support. A 13-year angler dataset (PLOS ONE 16(11):e0257882) tested barometric-pressure trend as a candidate predictor of catch; this model keeps the term at 5% weight and reports its contribution so it can be judged on the evidence.

**wave_band** (sea_state, *cited*)  
Full marks inside the guild wave band; the score falls with distance outside it, reaching 0 at 0 m or at 2x the upper bound  
> Olds et al. 2017, Fish and Fisheries 18:1-12 (doi:10.1111/faf.12237): surf-fish abundance and size are negatively correlated with wave height, period and speed, while diversity is greatest at intermediate exposure.

**wave_period** (sea_state, *heuristic*)  
+5 for a period >= 7 s when Hs >= 0.6 m; -10 for a period < 4 s  
> A long period means organised swell and more workable water; a sub-4 s period is a short wind sea that drags light tackle.

**thermal** (thermal, *heuristic*)  
Full marks inside the guild SST band; linear fall to 0 at band_min - 6 C and band_max + 6 C  
> Eastern-Mediterranean coastal fish are eurythermal; feeding slows at the seasonal extremes. Bands sit inside the site's own measured SST range.

**tide** (tide, *computed*)  
Not scored in the hindcast (no historical tide data at this location). In the forecast, tide range over the trailing 12 h is reported and scored only if it exceeds 0.15 m  
> Open-Meteo marine docs: tides and currents are computed at 0.08 deg (~8 km) resolution and 'accuracy at coastal areas is limited ... not suitable for coastal navigation'.

### Bands

| band | score at or above | share of historical hours |
|---|---|---|
| fair | 59.4 | 30.0% |
| poor | 53.5 | 25.0% |
| good | 71.3 | 20.0% |
| bad | < 53.5 | 15.0% |
| excellent | 81.6 | 10.0% |

Over 104,856 hours, **30.0%** sit in the good or excellent bands.

## Validation

There is no catch record for this beach, so **nothing here measures predictive skill**. What is tested is internal consistency, robustness of the ranking to the weights, redundancy between components, agreement between two independent wind models, and the behaviour of the score over 12 years of real data.

| check | result | passes | what it proves | what it does not prove |
|---|---|---|---|---|
| safety_invariant | 0 | yes | the gate is applied before the label, over 12 years of real data | that the gate thresholds are the right ones for this beach |
| weight_sensitivity | spearman_median=0.9565, spearman_min=0.9457, top1pct_jaccard_median=0.739, top1pct_jaccard_min=0.519 | yes | the ranking is not an artefact of the exact weights | that the weights are right, only that the ranking is stable around them |
| component_redundancy | max_abs_r=0.43, pair=sea_state vs clarity | yes | the components carry different information | that any of them predicts fish |
| wind_wave_consistency | 0.503 | yes | the marine and weather series are physically coherent, so a join bug is unlikely | wave-model accuracy |
| score_distribution | p1=0.0, p5=50.0, p15=53.5, p40=59.4 | yes | the bands are meaningful for this spot | that a band maps to a catch rate |
| determinism | fb95667b76c797c2 | yes | the pipeline is deterministic | that the model is correct |

> There is no catch record for this beach, so none of the checks above measures predictive skill. They measure consistency, robustness and physical coherence. A catch log is the only way to test the model, and `python -m shorecast catches add` exists for that.

## What the record says about this coast

Monthly sea state and water temperature, from the archive:

| month | mean Hs (m) | min Hs | max Hs | mean SST (°C) | mean wind (m/s) | hours |
|---|---|---|---|---|---|---|
| Jan | 0.63 | 0.16 | 2.08 | 17.6 | 3.1 | 3718 |
| Feb | 0.65 | 0.1 | 2.6 | 16.6 | 3.3 | 3384 |
| Mar | 0.64 | 0.1 | 2.04 | 18 | 3.5 | 3720 |
| Apr | 0.53 | 0.14 | 1.46 | 20 | 3.4 | 3596 |
| May | 0.52 | 0.04 | 2 | 22.5 | 3.4 | 3720 |
| Jun | 0.45 | 0.16 | 1.22 | 26.2 | 3 | 3600 |
| Jul | 0.51 | 0.14 | 1.36 | 28.9 | 2.9 | 3720 |
| Aug | 0.47 | 0.16 | 1.38 | 29.6 | 2.8 | 3720 |
| Sep | 0.48 | 0.12 | 1.1 | 28.8 | 2.8 | 3600 |
| Oct | 0.49 | 0.08 | 1.3 | 25.9 | 2.8 | 3724 |
| Nov | 0.52 | 0.1 | 2.28 | 23.2 | 2.7 | 3600 |
| Dec | 0.58 | 0.14 | 1.8 | 19.9 | 3 | 3386 |

Monthly share of hours worth fishing, and of gated hours:

| month | % good or excellent | % gated (unsafe) | mean score |
|---|---|---|---|
| Jan | 32.3 | 5.4 | 63.3 |
| Feb | 29.8 | 4.7 | 62.6 |
| Mar | 33.4 | 4.7 | 63.6 |
| Apr | 32.8 | 2.3 | 64.8 |
| May | 29 | 2.1 | 63.6 |
| Jun | 27.9 | 0.4 | 64.1 |
| Jul | 29.5 | 0.1 | 63.7 |
| Aug | 23.3 | 0.1 | 62.8 |
| Sep | 28.5 | 0 | 64.3 |
| Oct | 31.9 | 0.2 | 65.8 |
| Nov | 30.3 | 1.2 | 64.8 |
| Dec | 31.4 | 2.7 | 64.4 |

Wind by sector relative to the shore:

| sector | hours | mean wind (m/s) | mean Hs (m) |
|---|---|---|---|
| onshore-quarter | 41006 | 3.2 | 0.54 |
| alongshore | 25757 | 3 | 0.62 |
| onshore (off the sea) | 20877 | 3.1 | 0.45 |
| offshore-quarter | 13626 | 3.1 | 0.55 |
| offshore (off the land) | 3470 | 2.8 | 0.43 |

## The next seven days

7 windows reach the good band (score >= 71.3). Ranked by mean score:

| start (local) | end (local) | hours | mean score | max score | mean Hs (m) | max gust (km/h) | mean SST (°C) | dominant wind |
|---|---|---|---|---|---|---|---|---|
| 2026-12-18 02:00 | 2026-12-19 08:00 | 31 | 81.9 | 89.5 | 0.68 | 23.8 | 17.5 | SW |
| 2026-12-24 07:00 | 2026-12-24 08:00 | 2 | 75.1 | 75.4 | 0.36 | 14.4 | 17.4 | ESE |
| 2026-12-20 23:00 | 2026-12-21 08:00 | 10 | 73.6 | 76.5 | 0.43 | 11.5 | 17.5 | ENE |
| 2026-12-21 21:00 | 2026-12-22 08:00 | 12 | 73.2 | 74.7 | 0.44 | 13.3 | 17.5 | E |
| 2026-12-24 11:00 | 2026-12-24 22:00 | 12 | 72.9 | 75.6 | 0.35 | 22.7 | 17.7 | SSE |
| 2026-12-22 17:00 | 2026-12-22 18:00 | 2 | 72.3 | 72.6 | 0.38 | 15.8 | 17.6 | E |
| 2026-12-19 13:00 | 2026-12-19 14:00 | 2 | 71.8 | 72 | 0.36 | 25.2 | 17.7 | E |

**Best window: 2026-12-18 02:00 to 2026-12-19 08:00 local, 31 hours, mean score 81.9.** Sea state inside it: mean Hs 0.68 m, gusts up to 23.8 km/h, water 17.5 °C, wind mostly from SW.

Which group of species each window suits best (mean guild score inside the window):

| start (local) | hours | mean score | guild scores (JSON) |
|---|---|---|---|
| 2026-12-18 02:00 | 31 | 81.9 | {"estuary": 84.7, "pelagic": 85.3, "structure": 89.1, "surf": 84.1} |
| 2026-12-24 07:00 | 2 | 75.1 | {"estuary": 85.6, "pelagic": 92.4, "structure": 92.5, "surf": 75.6} |
| 2026-12-20 23:00 | 10 | 73.6 | {"estuary": 78.1, "pelagic": 82.9, "structure": 87.3, "surf": 74.9} |
| 2026-12-21 21:00 | 12 | 73.2 | {"estuary": 77.9, "pelagic": 81.9, "structure": 86.4, "surf": 74.4} |
| 2026-12-24 11:00 | 12 | 72.9 | {"estuary": 83.1, "pelagic": 85.4, "structure": 89.8, "surf": 74.0} |
| 2026-12-22 17:00 | 2 | 72.3 | {"estuary": 80.8, "pelagic": 89.9, "structure": 90.5, "surf": 72.6} |
| 2026-12-19 13:00 | 2 | 71.8 | {"estuary": 81.6, "pelagic": 81.3, "structure": 86.2, "surf": 72.6} |

The guild scores are a ranking aid, not a separate forecast: the same hours are re-weighted for each group.

## Species

Facts (name, depth range, temperature range, distribution, spawning months, Egypt presence) are parsed from FishBase; the guild assignment and the shore-castable flag are the author's classification and are labelled as such.

Species a shore cast can actually reach here (FishBase depth range reaches 5 m or shallower): **20**.

| scientific name | common name | guild | depth from (m) | depth to (m) | spawning months (FishBase) | Egypt (FishBase) | Egypt (survey) | verdict |
|---|---|---|---|---|---|---|---|---|
| Anguilla anguilla | European eel | estuary | 0 | 700 | - | 1 | 0 | shore-castable: FishBase depth range starts at 0 m |
| Mugil cephalus | Flathead grey mullet | estuary | 0 | 120 | - | 1 | 1 | shore-castable: FishBase depth range starts at 0 m |
| Engraulis encrasicolus | European anchovy | pelagic | 0 | 400 | - | 1 | 1 | shore-castable: FishBase depth range starts at 0 m |
| Lichia amia | Leerfish | pelagic | 0 | 50 | - | 1 | 0 | shore-castable: FishBase depth range starts at 0 m |
| Sardinella aurita | Round sardinella | pelagic | 0 | 350 | - | 1 | 1 | shore-castable: FishBase depth range starts at 0 m |
| Sphyraena sphyraena | European barracuda | pelagic | 0 | 100 | - | 0 | 1 | shore-castable: FishBase depth range starts at 0 m |
| Trachurus mediterraneus | Mediterranean horse mackerel | pelagic | 0 | 500 | - | 1 | 0 | shore-castable: FishBase depth range starts at 0 m |
| Boops boops | Bogue | structure | 0 | 350 | - | 1 | 1 | shore-castable: FishBase depth range starts at 0 m |
| Dentex dentex | Common dentex | structure | 0 | 200 | - | 1 | 1 | shore-castable: FishBase depth range starts at 0 m |
| Diplodus sargus | White seabream | structure | 0 | 50 | - | 1 | 0 | shore-castable: FishBase depth range starts at 0 m |
| Diplodus vulgaris | Common two-banded seabream | structure | 0 | 160 | - | 1 | 0 | shore-castable: FishBase depth range starts at 0 m |
| Mullus surmuletus | Surmullet | structure | 5 | 409 | May, June, July | 0 | 1 | shore-castable: FishBase depth range starts at 5 m |
| Pagrus pagrus | Red porgy | structure | 0 | 250 | - | 1 | 1 | shore-castable: FishBase depth range starts at 0 m |
| Sarpa salpa | Salema | structure | 5 | 70 | - | 1 | 0 | shore-castable: FishBase depth range starts at 5 m |
| Sparus aurata | Gilthead seabream | structure | 1 | 150 | - | 1 | 1 | shore-castable: FishBase depth range starts at 1 m |
| Lithognathus mormyrus | Sand steenbras | surf | 0 | 150 | - | 1 | 1 | shore-castable: FishBase depth range starts at 0 m |
| Pomatomus saltatrix | Bluefish | surf | 0 | 200 | - | 1 | 0 | shore-castable: FishBase depth range starts at 0 m |
| Solea aegyptiaca | Egyptian sole | surf | 1 | 100 | - | 1 | 1 | shore-castable: FishBase depth range starts at 1 m |
| Solea solea | Common sole | surf | 0 | 150 | - | 1 | 1 | shore-castable: FishBase depth range starts at 0 m |
| Umbrina cirrosa | Shi drum | surf | 0 | 100 | - | 1 | 1 | shore-castable: FishBase depth range starts at 0 m |

Excluded, with the reason: **7**.

| scientific name | common name | guild | depth from (m) | depth to (m) | verdict | conflict |
|---|---|---|---|---|---|---|
| Dicentrarchus punctatus | Spotted seabass | surf | 30 | - | not shore-castable: FishBase depth range starts at 30 m | - |
| Epinephelus aeneus | White grouper | structure | 20 | 200 | not shore-castable: FishBase depth range starts at 20 m | FishBase depth range starts at 20 m: not a surf-zone fish at this spot |
| Pagellus erythrinus | Common pandora | structure | 20 | 320 | not shore-castable: FishBase depth range starts at 20 m | FishBase depth range starts at 20 m |
| Argyrosomus regius | Meagre | surf | 15 | 300 | not shore-castable: FishBase depth range starts at 15 m | FishBase gives 15-300 m, but angling practice treats meagre as a beach species; unresolved, so excluded from the shore list |
| Chelon ramada | Thinlip grey mullet | estuary | 10 | 20 | not shore-castable: FishBase depth range starts at 10 m | - |
| Dicentrarchus labrax | European seabass | estuary | 10 | 100 | not shore-castable: FishBase depth range starts at 10 m | FishBase depth range 10-100 m; adults are not a surf-zone target, juveniles in the mouth are |
| Oblada melanurus | Saddled seabream | structure | - | 30 | unknown: FishBase page has no depth range | - |

A species only appears in the 'reachable' list if a source puts it in shallow water. Where a source conflicts with angling practice, the conflict is written down rather than resolved silently (see the meagre row).

## What is missing, and what would fix it

1. **No catch data.** The model has never been checked against a real trip. `python -m shorecast catches add ...` records trips; after ~30 trips the score bands can be compared with catch rates. Until then the score is a conditions index, nothing more.
2. **No bathymetry or bottom type.** The breaker height on the beach, the cast distance needed to reach a gutter, and whether the bottom is sand or rock are all unknown. The wave height here is the model's significant wave height at a cell 2.6 km offshore.
3. **No historical tide.** The marine archive returns null sea level for past dates at this location, so tide is reported for the forecast only. The API's own note says coastal tide accuracy is limited. Mediterranean tides here are small: the forecast range is a few tens of centimetres.
4. **Wind is regional.** ERA5 at 0.25° cannot resolve a sea breeze on a beach. A local anemometer, or a high-resolution model run, would change the castability term more than anything else in the model.
5. **Species seasons are spawning seasons.** FishBase gives spawning months, not catch months. They are shown as context, not used as a scoring input.

## Reproduce it

```bash
./run_all.sh              # rebuild everything from the cache
./run_all.sh --refresh    # re-download first, then rebuild
pytest -q                 # test suite
streamlit run dashboard/app.py
```

Build fingerprint: `fb95667b76c797c2df09d1d7c8849c3a` over the historical score column.

## Sources

- Open-Meteo Historical Weather API (ERA5 reanalysis) - https://open-meteo.com/en/docs/historical-weather-api
- Open-Meteo Marine API, historical mode (wave model) - https://open-meteo.com/en/docs/marine-weather-api
- Open-Meteo Forecast API - https://open-meteo.com/en/docs
- Open-Meteo Marine API, forecast mode - https://open-meteo.com/en/docs/marine-weather-api
- OpenStreetMap coastline via the Overpass API - https://overpass-api.de/api/interpreter
- FishBase species pages and country lists - https://www.fishbase.se/
- Mehanna & Farouk 2021, Length-weight relationships of 60 fish species from the eastern Mediterranean, Egypt (GFCM-GSA 26) - https://www.frontiersin.org/journals/marine-science/articles/10.3389/fmars.2021.625422/full
- Olds et al. 2017, The ecology of fish in the surf zones of ocean beaches: a global review, Fish and Fisheries 18:1-12 - https://doi.org/10.1111/faf.12237
- FishBase species pages, one URL per species, stored in the `species.source_url` column.
