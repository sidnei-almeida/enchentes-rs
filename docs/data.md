# Data audit

Checked on 2026-12-25. Scope: the whole of Rio Grande do Sul; Taquari and Caí are the first valleys tested.

## What a forecast can use, and how late it arrives

| Source | What it gives | Since | Delay seen |
|:--|:--|:--|:--|
| ANA telemetry | Level, flow and rain every 15 minutes; 532 active gauges on rivers of the state | Hourly quality from about 2018 | Minutes to an hour |
| CEMADEN | Rain, 454 gauges in the state; only running totals are open live | Live | About an hour |
| ONS | Inflow, outflow and level of the Antas dams, hourly | 2010 | About two hours |
| MERGE (INPE) | Hourly rain from satellite and gauges | 2009 | About four and a half hours |
| Open-Meteo previous runs | The rain that each weather model had forecast one and two days before | 2024 | None |

## What can only teach or explain

| Source | Use |
|:--|:--|
| ANA manual readings, daily, from 1940 | Lost peaks and rare floods. Checked by hand before use |
| NOAA El Niño index | How likely floods are in the season, not in the next hours |
| SGB flood outlines, every 50 cm (São Sebastião do Caí, Montenegro) with Census 2022 addresses | Homes, schools and health units reached at each level |
| Atlas Digital de Desastres | People affected by past floods. Download still to be tested |
| Census tracts, sea level at Rio Grande, GOES-19 rain rate | Vulnerability, wind and tide at the lagoon, storms in progress. Open, not tested in a model |

## Traps

- **Gauges go silent in the worst floods.** 3 hours or more without readings in 18 of 120 events above the
  flood level, against 6 of 170 that only reached alert. Longer events have more time to fail, so part of the
  difference is duration. A silent gauge on a rising river must raise the risk, never clear it.
- **The peak of May 2024 is missing from telemetry** in São Sebastião do Caí (silent from 14.25 m) and
  Encantado (from 13.55 m). Manual readings have 17.51 m and 23.14 m. Without them a model learns that the worst
  flood was smaller than it was.
- **Weather models missed that rain.** The day before, they had 19% to 20% of the 497 mm measured at four
  gauges. In July 2026 they had 58% to 72% of 140 mm.
- Zero is often "no reading". Some gauges measure from sea level, others from their own zero.
- Before 2018 many gauges have two readings a day, which look like gaps.
- The manual record of 29.29 m in Muçum (1990-04-29) is above May 2024 and is not confirmed.
- The service refuses many requests at a time. Refused is not the same as silent.

## First test

Share of the hours, before the river passed the flood level, in which the forecast said it would.
Trained on earlier years only, tested on 2022 to 2026. False alarms are not measured yet.

| Town | 6 h before | 12 h before |
|:--|:--:|:--:|
| São Sebastião do Caí | 91% | 76% |
| Encantado | 93% | 67% |
| Estrela | 58% | 53% |

Upstream levels and measured rain help most. Dams help a little in Encantado. Rain of the last 30 days, as a
stand-in for wet soil, did not help. Every version predicts less than what comes when the river rises fast.

## El Niño, from the manual readings since 1950

Months that passed the flood level: strong El Niño (index of 1.5 or more) against neutral.

| Town | Strong El Niño | Neutral |
|:--|:--:|:--:|
| São Sebastião do Caí | 10 of 41 | 54 of 447 |
| Encantado | 7 of 30 | 22 of 358 |
| Montenegro | 10 of 41 | 77 of 445 |

Few months, and the towns share the same storms, so this is a sign and not a proof.
