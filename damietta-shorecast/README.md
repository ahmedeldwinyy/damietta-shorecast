# shorecast - shore-fishing conditions model for one beach

A six-stage pipeline for one fixed spot on the Egyptian Mediterranean coast
(31.522667 N, 31.849778 E, the beach east of the Damietta mouth). It answers:
**is this a good window to fish from the shore here, and what for?**

It is not a wrapper around a weather API. The shoreline direction, the wave power,
the clarity index, the score, the windows, the species filter and the validation are
all computed and stored, and every raw response is cached with its URL, HTTP status,
fetch time and SHA-256 so the whole thing rebuilds offline and can be audited.

![Seven-day outlook at the spot](results/02_forecast_windows.png)

## Quick start

```bash
./run_all.sh              # build from the cache: build -> validate -> report -> charts -> tests
./run_all.sh --refresh    # re-download every input first
pytest -q                 # 30 tests
streamlit run dashboard/app.py
```

Outputs: `REPORT.md`, `results/*.png`, `results/validation.json`, `db/shorecast.sqlite`.

## The answer in five lines, for any point

```bash
python3 -m shorecast brief              # the fixed spot, plain language
python3 -m shorecast brief --lang ar    # the same, in Arabic
python3 -m shorecast here --lat 31.24 --lon 31.90 --name "Damietta mouth"
```

`brief` prints the verdict, the best window, the sea state, the wind, the water, the tide
and what is not modelled. `here` does the same for any coordinates: it fetches the
forecast for that point, works out the shoreline direction from OpenStreetMap, and fits
the score bands on that point's own last year of hours, so "good" means good *there*.
The first run needs a network connection; responses are cached under `data/raw/adhoc/`.

The dashboard opens with the same five lines in one block, and everything technical sits
in the tabs underneath it.

## Pipeline

| stage | module | what it does |
|---|---|---|
| 1 collect | `collect.py`, `httpcache.py` | one request per calendar year for ERA5 weather (2015→) and the marine wave archive (2022→), the 7-day forecast, the OSM coastline, and 27 FishBase species pages. Every body cached + hashed in `data/raw/manifest.json`. |
| 2 derive | `derive.py` | joins weather and marine, converts to local time, computes wind-relative-to-shore, deep-water wave power, rain accumulations, 3-hour pressure trend, dawn/dusk from real sunrise/sunset, tide range. |
| 3 score | `scoring.py` | six components 0-100 plus four hard safety gates; base weights and four guild weight sets. |
| 4 windows | `windows.py` | contiguous runs above the good-band cut, 1-hour gaps merged, ranked. |
| 5 validate | `validate.py` | safety invariant, weight sensitivity (200 draws), component redundancy, cross-source wind agreement, wind-wave coherence, score distribution, determinism. |
| 6 report | `report.py`, `charts.py` | `REPORT.md` and four charts, all generated from SQL over the database. |

## Design decisions worth knowing

- **The score is an index against this spot's own record.** Band cut points are the
  90th/70th/40th/15th percentiles of 104,856 historical hours. "Excellent" means
  better than 90% of hours here; it is not a catch probability.
- **Missing data is not zero.** A missing component is dropped and the weights are
  renormalised, so an absent marine hour does not silently become a bad score.
- **Gates beat scores.** Gusts ≥ 50 km/h (WMO Beaufort 7), Hs ≥ 1.6 m, or heavy rain
  with strong gusts score the hour 0 and label it unsafe, whatever the components say.
- **Nothing is invented.** Species facts are parsed from FishBase; a missing field stays
  `None`. Where FishBase's depth range contradicts angling practice (meagre), the
  conflict is recorded in the `species` table rather than resolved silently.
- **Every rule says what it is**: `cited`, `computed` or `heuristic`, with its source or
  its reasoning, in `config.RULES` and in the report.

## What it does not do

No catch record exists for this beach, so the model has never been tested against
outcomes. It has no bathymetry, so breaker height is not modelled. Historical tide is
unavailable at this location (the API returns null), so tide appears in the forecast
only. Wind is ERA5 at 0.25°, which cannot resolve a sea breeze on a beach.

`python -m shorecast catches add --date ... --score ... --species ... --count ...`
starts the catch log that would make real validation possible.

## Layout

```
src/shorecast/      config, httpcache, provenance, collect, derive, scoring, species,
                    windows, build, validate, report, charts, catches, cli
src/shorecast/sources/  openmeteo.py, osm.py, fishbase.py
queries/            12 SQL files used by the report
tests/              30 tests (parsers, scoring monotonicity, gates, windows, cache integrity)
dashboard/app.py    Streamlit, reads SQLite only
data/raw/           cached responses + manifest.json
```

## Sources and licences

Data: Open-Meteo (CC-BY-4.0, ERA5/Copernicus), OpenStreetMap (ODbL), FishBase
(CC-BY-NC), Frontiers in Marine Science (CC-BY). See `SOURCES.md` for what each one
supports and its caveats. FishBase's non-commercial licence matters if this is ever
published commercially.
