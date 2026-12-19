# Sources, and exactly what each one supports

| # | Source | URL | Kind | Used for | Caveat |
|---|---|---|---|---|---|
| 1 | Open-Meteo Historical Weather API (ERA5) | https://open-meteo.com/en/docs/historical-weather-api | reanalysis, 0.25° | wind speed/direction/gusts, pressure, rain, cloud, air temperature, sunrise/sunset, 2015-01-01 → today | 0.25° cannot resolve a sea breeze at a beach |
| 2 | Open-Meteo Marine API, historical | https://open-meteo.com/en/docs/marine-weather-api | wave model | Hs, wave period/direction, SST, surface current; waves from 2021-10, SST from 2023-01 at this cell | significant wave height at the cell, not breaker height; sea-level (tide) is null for historical dates |
| 3 | Open-Meteo Forecast API | https://open-meteo.com/en/docs | model blend | 7-day forecast of the same variables | skill falls with lead time |
| 4 | Open-Meteo Marine API, forecast | https://open-meteo.com/en/docs/marine-weather-api | wave model | 7-day waves, SST, sea level (tide) | API's own note: tides computed at 0.08°, "accuracy at coastal areas is limited ... not suitable for coastal navigation" |
| 5 | OpenStreetMap via Overpass | https://overpass-api.de/api/interpreter | crowd-sourced vector | coastline geometry → shoreline bearing and seaward direction; beach and breakwater presence | accurate to a few metres; enough for a wind sector, not for casting distance |
| 6 | FishBase species pages + country lists | https://www.fishbase.se/ (one URL per species, stored in `species.source_url`) | compiled literature | scientific name, common name, depth range, temperature range, distribution, spawning months, Egypt presence | depth ranges describe the species across its whole range, not this beach; country lists are incomplete for some species |
| 7 | Mehanna & Farouk 2021, *Length-weight relationships of 60 fish species from the eastern Mediterranean, Egypt (GFCM-GSA 26)*, Front. Mar. Sci. 8:625422 | https://doi.org/10.3389/fmars.2021.625422 | survey paper | second, Egypt-specific presence check for species FishBase's country list omits (e.g. *Sphyraena sphyraena*, *Mullus surmuletus*) | trawl/survey catch, not shore catch |
| 8 | Olds et al. 2017, *The ecology of fish in the surf zones of ocean beaches: a global review*, Fish and Fisheries 18:1-12 | https://doi.org/10.1111/faf.12237 | review of 152 studies | direction of the wave-height/exposure effect on surf-fish abundance and diversity; the finding that turbidity evidence is inconclusive | global and mostly temperate; none of the reviewed studies is on this coast |
| 9 | WMO Beaufort scale | (standard) | standard | wind gates: Bft 6 = 39-49 km/h, Bft 7 = 50-61 km/h | a scale of wind description, not a fishing-safety standard |
| 10 | PLOS ONE 16(11):e0257882 (walleye/muskellunge angler catch, 2003-2015) | https://doi.org/10.1371/journal.pone.0257882 | study | context for treating barometric pressure as a weak, low-weight term | freshwater lake, different species |

## Formulas

- Deep-water wave energy flux: `P [kW/m] = ρ g² Hs² T / (64π)` with ρ = 1025 kg/m³, g = 9.81 m/s²,
  i.e. `P = 0.4906 · Hs² · T`. Used for the clarity index.
- Wind relative to the shore: `onshore = cos(wind_from − seaward_bearing)`,
  `cross = sin(wind_from − seaward_bearing)`.
- Seaward bearing: right-hand normal of the OSM coastline way's direction of travel
  (OSM convention: water on the right), fitted over a 2 km window, cross-checked
  against the bearing to the marine model's sea grid cell.

## Rules that are heuristics, not citations

Casting-distance wind curve, wave-period bonus/penalty, clarity bands per guild,
temperature bands per guild, light scores, pressure scores, the 1.6 m wave gate, the
convective-rain gate, and the guild assignment of every species. Each is written out
with its reasoning in `src/shorecast/config.py` (`RULES`, `GUILD_*`) and printed in the
report's rule table with `basis = heuristic`.
