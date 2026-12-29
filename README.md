<div align="center">

<img src="docs/banner.webp" alt="Rio Grande do Sul as a relief woven from white threads, with a flooded valley outlined in amber" width="100%">

<br><br>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/logo-dark.png">
  <img src="docs/logo-light.png" alt="Flood Watch RS" width="300">
</picture>

<br>

**Flood Watch RS: river levels, flood forecasts and what the water reaches in Rio Grande do Sul, Brazil, from open data.**

[![Dashboard](https://img.shields.io/badge/dashboard-live-ff3244?style=flat-square&labelColor=0b0d0f)](https://flood-watch-rs.vercel.app)
[![Forecast](https://img.shields.io/github/actions/workflow/status/sidnei-almeida/flood-watch-rs/live.yml?branch=main&style=flat-square&label=forecast&labelColor=0b0d0f&color=ff3244)](https://github.com/sidnei-almeida/flood-watch-rs/actions/workflows/live.yml)
[![Tests](https://img.shields.io/github/actions/workflow/status/sidnei-almeida/flood-watch-rs/tests.yml?branch=main&style=flat-square&label=tests&labelColor=0b0d0f&color=ff3244)](https://github.com/sidnei-almeida/flood-watch-rs/actions/workflows/tests.yml)
[![Python](https://img.shields.io/badge/python-3.12+-ff3244?style=flat-square&labelColor=0b0d0f)](pyproject.toml)
[![Next.js](https://img.shields.io/badge/next.js-16-ff3244?style=flat-square&labelColor=0b0d0f)](web)
[![License](https://img.shields.io/badge/license-MIT-ff3244?style=flat-square&labelColor=0b0d0f)](LICENSE)

[**Open the dashboard**](https://flood-watch-rs.vercel.app) · [Screens](#screens) · [Results](#how-well-it-works) · [Limits](#limits) · [How it works](#how-it-works) · [Run it](#run-it)

</div>

---

In September 2023 the Taquari rose more than six metres in three hours at Muçum, and its gauge stopped sending before the peak. In May 2024 the whole state went under. The readings of its rivers are public, but they say where the water is, not where it is going. Flood Watch RS answers the two questions that come next: **will this river flood, and what will it reach?**

| 33 | 48 hours | 256 of 274 | 25 hours |
|:---:|:---:|:---:|:---:|
| places with a known flood level, on nine river systems, and 200 more gauges | ahead, renewed every three hours | past floods had an alarm three hours or more before | before the flood, in half of them, when the alarm came |

<a href="https://flood-watch-rs.vercel.app"><img src="docs/state.png" alt="The whole state on 28 December 2026, with four places flooding in the west: the map, who may flood next and when, and how many homes are within reach of the water" width="100%"></a>

> [!IMPORTANT]
> This is an independent study and does not replace the alerts of Defesa Civil. In danger in Brazil, call **199**. A warning here says where to look: a person checks the readings before acting. The dashboard speaks English and Portuguese, and opens in the language of the browser.

## Screens

Choosing a place filters every chart, number and list, and the choice follows from one view to the next.

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/town.png"><img src="docs/town.png" alt="Dom Pedrito during a flood: the water of now on the map, the level beside its ruler, and the next 48 hours"></a><br><b>Now.</b> The water as it stands, how far it may go in 48 hours, and what is in its way</td>
    <td width="50%" valign="top"><a href="docs/rise.png"><img src="docs/rise.png" alt="Every river of the state at its greatest flood, with the homes reached in each municipality"></a><br><b>If the river rises.</b> A simulation of one river, or of all of them together</td>
  </tr>
  <tr>
    <td width="50%" valign="top"><a href="docs/past.png"><img src="docs/past.png" alt="The flood of September 2023 in Muçum, with its timeline and what had been forecast twelve hours before"></a><br><b>Past floods.</b> 463 floods since 2013, played hour by hour beside what had been forecast</td>
    <td width="50%" valign="top"><a href="docs/proof.png"><img src="docs/proof.png" alt="Every warning of the exam: how long before each flood it came, and how often it was false"></a><br><b>Track record.</b> How early each warning came, the ones that failed, and the false ones</td>
  </tr>
</table>

## How well it works

Every year was forecast by models that had seen **only the years before it**. A flood counts as warned if the warning came three hours or more before the water passed the flood level.

| Rivers | Places | Years | Floods with an alarm | Half of them at least | False alarms per place per year |
|:--|:--:|:--:|:--:|:--:|:--:|
| **Taquari and Caí valleys** | 5 | 2021 to 2026 | **62 of 66** | 11 hours before | 0.3 |
| **Upper Caí**, Nova Palmira | 1 | 2021 to 2026 | **12 of 12** | 7 hours before | 1.5 |
| **Uruguai, Ibicuí, Quaraí, Jacuí, Sinos, Gravataí, Guaíba and lower valleys** | 26 | 2022 to 2026 | **186 of 200** | 34 hours before | 1.2 |

Before the alarm there is a level called *attention*, which comes earlier and is wrong more often: it caught 199 of the 200 floods in the last group, with 3.7 false warnings per place per year. A false warning costs a look at the river. A missed one costs much more.

![Six floods as they were forecast twelve hours before](reports/figures/04-six-floods.png)

### Beside the official forecast

The Geological Survey of Brazil (SGB) keeps its bulletins public. Each forecast in them since 2022 was compared with the one made here for the same town, the same hour and the same time ahead: 832 pairs.

| | Official bulletin | Flood Watch RS |
|:--|:--:|:--:|
| Mean error, every forecast | 27 cm | **20 cm** |
| Mean error, river rising | 54 cm | **37 cm** |
| Missed by more than one metre | 47 | **16** |
| First warning of the flood level, median | 5 hours before | **11 hours before** |

In an ordinary hour the two are nearly equal. The difference is in the hard hours. The comparison favours this project in one way: the survey works live, with gauges failing, and this was an exam done afterwards.

<details>
<summary><b>The same comparison in charts</b></summary>
<br>

![Mean error beside the official forecast](reports/figures/01-beside-the-official-forecast.png)

![First warning of each flood](reports/figures/02-first-warning.png)

</details>

<details>
<summary><b>When the gauge itself fails</b></summary>
<br>

Gauges stop in the worst floods, and a forecast that depends on them stops too. When a town's gauge goes silent, a second forecast takes over. Counting also the floods that only the official bulletins recorded, 75 in all, the project warned 63 without it and 71 with it, for almost the same number of false alarms.

It is a rougher forecast: six hours ahead its error is about twice as large. And if every gauge goes silent at once, only the satellite is left, and the alarm finds 30 of the 75.

On the screen a silent gauge is always shown as silent, never as safe.

</details>

All the numbers are in [reports/metrics](reports/metrics), and the other charts in [reports/figures](reports/figures).

## Limits

- **It is young.** The forecasts run live only since 26 December 2026. The numbers above are an exam on the past; the live ones are being kept, and will be scored.
- **The average hides weak places.** In Iraí the alarm caught 10 of 18 floods, in Dona Francisca 10 of 13 and in Porto Alegre 2 of 4. Six places had only one or two floods in these years, which proves little.
- **"May reach" is not a worst case.** With the water high, the river stayed below that level about 8 times in 10.
- **Water on the map is an estimate.** It is drawn from the relief, and so is the count of homes, except in seven towns of the Taquari and Caí valleys that have flood studies of their own. The screen says which is which, and homes are always given as *up to*, on purpose.
- **Records stop where the gauges stopped.** The highest level kept for Porto Alegre in May 2024 is the last reading before its gauge failed. The real flood went higher, above five metres.
- **After the peak it may stay too high.** In May 2024 the forecast for Muçum overshot by up to 8 metres while the water was already going down.

## How it works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/how-dark.png">
  <img src="docs/how-light.png" alt="River and rain gauges and the weather feed a scheduled job every three hours, which writes a forecast for each place. The forecast goes to a log, kept before the river answers, and to Postgres on Neon. Terrain, addresses, streets and services say what the water reaches at each level. Both meet in the Next.js dashboard." width="100%">
</picture>

- **Each river has its own.** A mountain river that rises six metres in an afternoon and a slow one that takes three days to fill up are not the same problem, and are not forecast the same way.
- **Forecasts are never rewritten.** Each one is [committed](https://github.com/sidnei-almeida/flood-watch-rs/tree/live) before the river answers, so it can be judged later.
- **New floods add themselves.** When a river passes its flood level, the flood enters the record with its own hour-by-hour film.
- **Only counts are published.** The dashboard tells how many homes the water may reach, never which ones.
- **Nothing is paid for.** GitHub Actions, Neon and Vercel, all on their free plans.

### The interface

Graphite, hairlines, and red kept for danger. The water on the map is a WebGL simulation that fills the valley from the river outwards, and rests when nobody is looking. Every chart, icon and control was drawn for this project.

## Run it

The dashboard needs Node.js 22 or later and a Postgres database with the tables of [`pipeline/store.py`](pipeline/store.py). The pipeline needs [uv](https://docs.astral.sh/uv/).

```bash
cd web && npm ci
echo "NEON_URL=postgres://..." > .env.local
npm run dev                            # http://127.0.0.1:3220

cd .. && uv sync --group risk && uv run --no-sync pytest   # the pipeline and its tests
```

<details>
<summary><b>Repository map</b></summary>
<br>

| Folder | What is in it |
|:--|:--|
| [`pipeline/`](pipeline) | Collection, cleaning, maps, the live forecast and the database |
| [`research/`](research) | The exams behind the results |
| [`reports/`](reports) | Metrics and charts |
| [`web/`](web) | The dashboard |
| [`tests/`](tests) | Tests of the pipeline |
| [`brand/`](brand) | Logo files |

</details>

## Sources and license

| Source | What it gives |
|:--|:--|
| [ANA](https://www.snirh.gov.br/hidrotelemetria) and the state network | River and rain readings |
| [Geological Survey of Brazil (SGB)](https://www.sgb.gov.br) | Flood levels, official bulletins and flood studies |
| IPH-UFRGS | Flood studies and the relief of the state |
| National weather services | Open archives of weather forecasts |
| Copernicus | Radar images and photos of past floods, and the last radar pass over each place |
| [EOxCloudless](https://cloudless.eox.at) by EOX IT Services GmbH (contains modified Copernicus Sentinel data 2025), CC BY-NC-SA 4.0 | The satellite view of the map |
| [IBGE](https://www.ibge.gov.br) | Borders, and the addresses of the 2022 census |
| [OpenStreetMap](https://www.openstreetmap.org/copyright), Microsoft and Google | Streets, services and buildings |

For Dona Francisca and Campo Bom no official flood level was found: theirs is the one that the press reports, and the dashboard says so. This project is not affiliated with any of these institutions.

The code is available under the [MIT License](LICENSE). The data belongs to its sources. Map data © OpenStreetMap contributors.

<div align="center">
<br>

Made by [Sidnei Almeida](https://sidnei-almeida.github.io)

</div>
