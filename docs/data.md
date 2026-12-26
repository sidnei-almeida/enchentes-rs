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
| Estrela and Lajeado (from 2024) | 9 of 9 | 10 h | 0 |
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

## The flood of 2023-09-04 in Muçum

The hardest case on record. At 08:00 the river was at 6.23 m, below alert. At 20:00 it was at 21.79 m and still rising
when the gauge went silent; the manual reading has 26.11 m. It rose 10.7 m in six hours, the fastest rise in the hourly
record. That flood killed people, so it is tested on its own.

By 08:00 between 120 and 150 mm had already fallen over the whole basin above the town. The river did not show it yet;
the rain did. What the forecast made at 08:00 said about 20:00:

| Model | Learning from every other year | Learning only from the past |
|:--|:--:|:--:|
| River, dams and seven rain gauges (the first version) | 12 to 14 m | 11 to 12.5 m |
| + satellite rain over the basin, five hours late | 12 to 13 m | 12 to 12.5 m |
| + every rain gauge of the basin, live | 16 to 17 m | 14.5 to 16.5 m |
| + physical model | 17 to 18 m | 15 to 17.5 m |
| Specialist in violent rises, trained on three towns | 17.5 to 20.5 m | 15 to 16.5 m |

- **Live rain is what was missing.** `pipeline/gauge_rain.py` joins every gauge that is reporting (73 that night) into
  rain by distance to the town. It matches the satellite (24 h totals, correlation 0.95 to 0.97), partly because the
  satellite product itself is adjusted with gauges.
- **Physical model** (`pipeline/watershed.py`): ten numbers, balance of water. Trained only up to 2022, and given all the
  rain that fell, it reaches a peak of 22.8 m without having seen one like it. Alone it misses ordinary floods; it is
  useful as an input.
- **Specialist:** sees extremes better, but its high side gives 8 false alarms in six years in Muçum, against 3.
- **What is left** is the rain still to fall: 46 to 71 mm after 08:00. Weather models of that day had 22 to 39 mm.
- This one flood guided the choices, so the table is not independent proof. The averages also improved: error 12 hours
  ahead went from 2.46 to 2.06 m in Muçum and from 1.74 to 1.67 m in Encantado, learning only from the past. In Estrela
  almost nothing changed.
- **A new gauge cannot warn yet.** Estrela has readings since late 2020. Learning only from the past, its four floods of
  2022 are missed for lack of history; learning from the other years, all 16 since 2022 are caught.

## Which model

Rule chosen for the alarms: a false warning is better than a missed flood. All of these learned only from earlier
years, 2021 to 2026 (Estrela from 2022). "Caught" is at least 3 hours before, by the middle of the forecast.

| Town | Usual model + physical + rain forecast | LSTM | Transformer | LSTM + physical |
|:--|:--:|:--:|:--:|:--:|
| Muçum | 6 of 6, 8 h, 1 false | 6, 4.5 h, 0 | 4, 4 h, 0 | 6, 7 h, 1 |
| Encantado | 11 of 11, 9 h, 3 false | 11, 8 h, 3 | 10, 8 h, 3 | 11, 10 h, 3 |
| Estrela | 12 of 16, 8 h, 0 false | 14, 8.5 h, 2 | 13, 8 h, 1 | 14, 10 h, 2 |
| São Sebastião do Caí | not run | 17 of 18, 8.5 h, 3 | 16, 8 h, 3 | 17, 10 h, 2 |
| Montenegro | not run | 15 of 17, 13 h, 0 | 15, 13 h, 1 | 17, 17 h, 4 |

- The networks learn from 69 rivers at once (`research/network.py`). Giving them the physical model
  (`research/network_physical.py`, fitted on 2018 to 2020 only) lowered the error 12 hours ahead in all five towns.
- Training a little more on each town alone helped Montenegro (error from 56 to 36 cm) and made Muçum worse: it then
  missed one flood of six. Six floods are too few to learn from alone.

## Is it overfitting?

`research/unseen.py` repeats one recipe on the five towns used all along and on seven that no choice looked at (six
could be judged). Error 12 hours ahead while the river rises, as a share of the way to the flood level.

| Step | Five towns used | Towns never looked at |
|:--|:--:|:--:|
| River only | 17.5% | 16.7% |
| + live rain | 14.3% | 14.4%, better in 32 of 44 floods |
| + physical | 13.6% | 14.2%, better in 19 of 44: **not confirmed** |
| + rain forecast | 13.4% | 12.1%, better in 29 of 44 |

- **Part of it is memorised.** On the years it learned from the error is 5.9%, less than half of the 13.4% on the year
  ahead. The number to believe is always the year ahead.
- Live rain and rain forecast are real gains. With forecasts truly made one day before (2024 to 2026) the gain stays,
  a little smaller. Most of it comes from one town, Nova Palmira.
- The physical model does not help this kind of model in new towns. It did help the networks, but only on towns already
  used, so that still needs the same check.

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
