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
| Atlas Digital de Desastres, 1991 to 2025 | 10,091 records in the state. People out of their homes follow the river level; "affected" often repeats the whole town and is not used |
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

## What helps and what does not

`research/trial.py`: each year from 2021 to 2026 is forecast by a model that only saw the years before it. An alarm
sounds when the forecast for 6 or 12 hours ahead reaches the town's flood level. "Caught" means at least 3 hours before.

| Town | Floods caught | Usual warning | False alarms in six years |
|:--|:--:|:--:|:--:|
| Muçum | 6 of 6 | 8 h | 2 |
| Encantado | 11 of 11 | 9 h | 3 |
| Estrela and Lajeado (from 2022) | 9 of 9 | 10 h | 0 |
| São Sebastião do Caí | 17 of 18 | 10 h | 7, five of them within 1 m |
| Montenegro | 17 of 17 | 12 h | 1 |

| Source | Effect |
|:--|:--|
| River upstream | Largest gain in every town |
| Measured rain | Second largest. Error 12 h ahead falls by 13% to 29% |
| Rain forecast | Tested on 2025 and 2026 only: helps São Sebastião do Caí, almost nothing in Encantado and Estrela |
| Dams | Slightly better in Encantado; worse 12 h ahead in Muçum and Estrela |
| River speeding up | Small gain 6 h ahead in most towns. At noon of 2023-09-04 in Muçum, the 18:00 forecast went from 15.7 to 17.1 m, and to 17.9 m with the dams (19.9 m came). At 08:00 it changed nothing |
| Wet soil, season, El Niño, silent-gauge count | No real change this close to the flood |

On a bad day (`research/stress.py`): with readings one hour late, Encantado and Estrela each miss one flood. With
Muçum's gauge dead, Encantado loses about two hours of warning. With no rain readings, Muçum misses one of six.

**Known failure:** 2023-09-04 in Muçum. At 08:00 the river was at 6.23 m, below alert, and the forecast for 20:00
was 11 to 13 m. At 20:00 it was at 21.79 m and still rising when the gauge went silent; the manual reading has
26.11 m. It rose 10.7 m in six hours, the fastest rise in the hourly record. That flood killed people, so 12 hours
cannot be promised there. The 14 de Julho dam went from 715 m³/s at 07:00 to 3,323 at 10:00 and 15,114 at 22:00, and
rain at the headwaters was strong all night: both are the places to look for earlier signs.

**To fix:** the high side of the forecast sometimes falls below the middle; peaks lost by the gauges are not in the
score; the same years were used to compare the sources, so real results may be a little worse.

## El Niño, from the manual readings since 1950

Months that passed the flood level: strong El Niño (index of 1.5 or more) against neutral.

| Town | Strong El Niño | Neutral |
|:--|:--:|:--:|
| São Sebastião do Caí | 10 of 41 | 54 of 447 |
| Encantado | 7 of 30 | 22 of 358 |
| Montenegro | 10 of 41 | 77 of 445 |

Few months, and the towns share the same storms, so this is a sign and not a proof.
