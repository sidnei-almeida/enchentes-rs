# Data audit

Checked on 2026-12-25, with more sources and a review of the method on 2026-12-26. Scope: the whole of Rio Grande do Sul; Taquari and Caí are the first valleys tested.

## What a forecast can use, and how late it arrives

| Source | What it gives | Since | Delay seen |
|:--|:--|:--|:--|
| ANA telemetry | Level, flow and rain every 15 minutes; 532 active gauges on rivers of the state | Hourly quality from about 2018 | Minutes to an hour |
| CEMADEN | Rain, 454 gauges in the state; only running totals are open live | Live | About an hour |
| ONS | Inflow, outflow and level of the Antas dams, hourly | 2010 | About two hours |
| MERGE (INPE) | Hourly rain from satellite and gauges | 2009 | About four and a half hours |
| Open-Meteo previous runs | The rain that each weather model had forecast one and two days before | 2018 (Japanese model), 2024 (European, American, German) | None |

## What can only teach or explain

| Source | Use |
|:--|:--|
| ANA manual readings, daily, from 1940 | Lost peaks and rare floods. Checked by hand before use |
| NOAA El Niño index | How likely floods are in the season, not in the next hours |
| SGB flood outlines, every 50 cm (São Sebastião do Caí, Montenegro) with Census 2022 addresses | Homes, schools and health units reached at each level |
| Atlas Digital de Desastres, 1991 to 2025 | 10,091 records in the state. People out of their homes follow the river level; "affected" often repeats the whole town and is not used |
| Census tracts, sea level at Rio Grande, GOES-19 rain rate | Vulnerability, wind and tide at the lagoon, storms in progress. Open, not tested in a model |

## Sources tried or searched on 2026-12-26

Tested on stormy hours only, learning from the years before each test (2024 to 2026). The score is the error of the
rain of the next 6 and 12 hours over the basin, against what the model already knew.

| Source | Result | Verdict |
|:--|:--|:--|
| Rain falling around the basin, by side and distance, from our own gauges | 9% to 10% less error at 6 h, 5% to 6% at 12 h | **In the model** (`pipeline/next_rain.py`) |
| Same, seen by satellite at once (what GOES-19 could give) | 10% to 13% at 6 h, 5% to 8% at 12 h | Little beyond the gauges. Not now |
| Moisture in the air | 2% to 4% | Too small, and the river gained nothing |
| Heat of the days before | 1% | The rain forecast already carries it |
| Pressure and its fall, wind from the north | 0% | No |
| American model, run 6 hours old instead of a day (436 moments) | 0% | No |
| INPE model, 7 km (300 stormy mornings) | Error 11.7 mm in 24 h, against 10.7 of the forecast already used | No |
| 135 state gauges that began to report in 2026 | Already in: every gauge alive counts for the rain. No history of level yet | Watch |
| State radars (Porto Alegre, Alegrete; Soledade and Pelotas planned) | Run by a private company, no open data found | Ask the state |
| Google Flood Hub | Free, by request; covers Brazil | To compare with, not to learn from |
| Bulletins of SGB (Taquari, Caí) | Official forecast of level, in PDF; the site did not answer on the day | **The exam that matters: us against the official forecast** |

**Is missing data the problem?** Up to 12 hours ahead, no. Given the rain that really fell, the error of the physical
model 12 hours ahead would only go from 121 to 113 cm. A day before the peak it is: 217 cm with the likely rain, 154 with
the true one, 410 with none. What limits the rest is how the water runs and how few floods there are to learn from.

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

## Mistakes looked for in the method

A review on 2026-12-26 went through the usual mistakes of this kind of work, each one checked with numbers.

| Suspect | Found | What was done |
|:--|:--|:--|
| Information from the future | **Yes.** Before February 2024 the rain "forecast" was an archive that joins the first hours of every run, including runs made after the hour of the test. On the same days it agrees 0.69 with the rain of 24 h, a true day-before forecast 0.52. The leak test did not see it because it took the archive as known | Every year now uses forecasts made a day before (`day_before` in `pipeline/next_rain.py`). The five towns did not lose: they gained |
| Silent gauge read as a calm river | **Yes.** With the main gauge upstream switched off, trees fed by the first physical model caught 54 of 66 floods instead of 62 | A silent gauge is estimated from the others, and the trees learn with gauges switched off. The full model now catches 62 of 66 with or without that gauge |
| Rivers that change | **Yes.** For the same flood in Muçum, Encantado has read 0.6 to 1.1 m less since 2024, with no sudden jump. The low level of Nova Palmira rose 1.3 m, not its floods | Known. The forecast is of the rise, which suffers less |
| 66 floods are not 66 proofs | **Yes.** They come from 22 storms; in 18 of them every town was warned | Say so when quoting the score |
| Middle of the forecast biased | **In Muçum.** When it announces danger it says more than comes (on average 0.7 m at 6 h, 1.2 m at 12 h, measured before the fix) | Accepted: a false warning costs less than a missed flood |
| Recipe chosen on the exam itself | No sign. Choosing each year among the four kinds with the years before only: 60 of 60 floods since 2023, the same error (75 cm) | Only a new flood is a clean proof. The forecasts must be recorded from now on |
| Warning time inflated by an alarm that comes and goes | No. Counting only the alarm that stays on until the flood, the median is the same | - |
| Random hold-out inside the trees, hours chosen to learn from | No effect on the score | Left as it was |
| Readings that arrived late but look punctual in the archive | **Cannot be known from the archive** | Record what arrives, live |

## Which model

**Everything before 2026-12-26 is optimistic.** A review found leaks and bad gauges, the data was rebuilt and the
models of before were deleted. The tables above this line were made with the old data and were not run again; this
section and the memory test below are new. Each year is forecast from the years before it only.

The five towns, 2021 to 2026 (Estrela from 2022). The alarm sounds when the middle of the forecast reaches the
official flood level; "caught" is at least 3 hours before; the hours are the median warning.

| Town | First physical model | **New model** | Three networks |
|:--|:--:|:--:|:--:|
| Muçum | 6 of 6, 9 h, 2 false | **6, 11.5 h, 2** | 5, 7 h, 0 |
| Encantado | 10 of 10, 8.5 h, 1 false | **10, 14 h, 1** | 10, 7 h, 1 |
| Estrela | 12 of 16, 8 h, 0 false | **12, 10 h, 0** | 12, 5.5 h, 0 |
| São Sebastião do Caí | 17 of 17, 11 h, 6 false | **17, 11 h, 6** | 17, 10 h, 3 |
| Montenegro | 17 of 17, 12 h, 0 false | **17, 12 h, 0** | 17, 11 h, 0 |

- 62 of 66 floods and 9 false alarms in 29 town-years, one every three years per town; 8 of the 9 came within 1 m of
  the flood level.
- The four floods missed are Estrela's of 2022, its first year of test. Since 2023 it caught 12 of 12.
- Error 12 hours ahead near a flood: 118 cm before, 91 cm now, better in all five towns. Only Muçum was looked at while
  the model was drawn.
- `research/town_leaks.py` built the inputs again as of three dates, for the five towns: no
  difference in any, now with the forecast archive out of the way. The same for the networks (43 inputs, up to 33 rivers).
- The column of the networks was made with the archive described in "Mistakes looked for" and is being done again.

### Three levels

`research/ladder.py`. Each level includes the ones above it. "Watch" is not a forecast of flood, and must be told that way.

| Level | When | Floods caught | Median warning | 12 h or more | False per town a year |
|:--|:--|:--:|:--:|:--:|:--:|
| Watch | If the storm forecast nearby fell here, the river would pass the flood level | 62 of 66 | 16 h | 82% | 1.10 |
| Attention | The high side of the forecast passes it | 62 of 66 | 12 h | 67% | 0.83 |
| Alarm | The middle of the forecast passes it | 62 of 66 | 11 h | 44% | 0.31 |

### Why the peaks came too low, and what changed

Taken apart flood by flood in Muçum (18 rises above 12 m), the error had three causes.

| Cause | Evidence | What was done |
|:--|:--|:--|
| Water travelled at a fixed speed | With the rain that really fell, 12 hours before, the model said 5.5 m on 2026-09-21; 18.7 m came | `pipeline/river.py`: the water runs faster in a bigger flood |
| The model did not hear the river | On 2022-05-30 the river was at 6.9 m and it thought 4.5 m | The channel is scaled to the reading, by the official flow curve of ANA |
| The rain to come | At 08:00 of 2023-09-04 the forecast of the day before had 29 mm for 12 hours; 76 fell | Scenarios: likely rain, and the rain of one storm in seven |

- **The speed came out as in the textbook.** In Muçum the fits gave a speed that grows with the flow to the power 0.34 to
  0.50; the formula of Manning says 0.40, and nobody told the model. On the lower Caí the water does not run faster.
- With the true rain the error of the peak 12 hours before, in Muçum, went from 3.9 to 1.6 m, and the bias from -3.5 m to
  almost zero. In all floods of the five towns, with the rain that could be known, 6 hours before the flood level it went
  from 2.5 to 1.3 m, and 12 hours before from 3.3 to 2.3 m.
- At 08:00 of 2023-09-04, learning only up to 2022, it now says 19.3 to 22.0 m for 20:00 in Muçum (14.4 to 16.3 before;
  21.8 m came).
- **Storms are forecast, but in the wrong place.** For 2024-04-30 and 05-01 three weather models, a day before, had 80 to
  128 mm some 100 km to the southwest and about 4 mm where 140 fell. When more than 50 mm fell in 12 hours, the forecast
  over the basin had 18 mm on average and the wettest point of the region 52. That point is now an input.
- Models that trust the forecast were late on 2024-04-30 (Estrela 3 hours instead of 12), so the one that never hears it
  still votes, and the alarm follows whoever sees more danger.
- **What is left beyond 12 hours is the rain.** Up to 12 hours it is the river itself (see "Is missing data the problem?").

For the other rivers (made with the archive that knew too much in 2021 to 2023, and being trained again), 21 recipes of network were compared at the same number of false alarms (`research/search.py`,
then `research/judge.py`). Floods caught at 0.5 false alarm per river per year:

| Model | Same rivers, years the choice did not see (177) | Of these, 2025 and 2026 (134) | Towns never looked at (81) |
|:--|:--:|:--:|:--:|
| River already high (no model) | 37 | 26 | 25 |
| Recipe of before | 90 | 68 | 61 |
| Best recipe of the search (convolutions) | 94 | 70 | 66 |
| Three networks together | **110** | **87** | **67** |

- **The search helped less than it seemed.** In quick training the best recipe caught about three times the floods
  of the one of before; with full training, in years it had not seen, the two are nearly the same.
- **Averaging the three is the real gain:** better than the recipe of before in 97% of random redraws of rivers and years.
  The three were put together after seeing this exam, so a new year still has to confirm it.
- Setting the alarm line with past years only, a promise of 0.5 false alarm becomes 0.88. The line needs slack.
- Weak places: Nova Palmira (5 of 12 floods) and Barra do Fão (0 of 1).

## Beside the official forecast

The survey (SGB) keeps every bulletin of the Taquari and Caí in its repository, zipped by month: 508 since May 2022, with 991 forecasts of a town (4 h ahead in Muçum and Encantado, 6 h in Estrela, 10 h in the Caí). `pipeline/official.py` reads them, `research/official.py` compares, `reports/metrics/official-*.csv` keeps the numbers.

The reading is sound: the level of the moment written in the bulletin is ours within 5 cm in 92 to 99% of them, and only at the same hour; and the error that the survey published for 2022 (21.5, 10.4, 16.5, 15.5 and 8.5 cm) comes out of our reading as 21.3, 11.5, 14.5, 18.1 and 10.5 cm.

Same town, same hour of the readings, same hours ahead, 832 forecasts in 42 storms:

| | Official | Ours | If the river stayed |
|---|---|---|---|
| Mean error | 26.8 cm | 19.6 cm | 88.5 cm |
| Median error | 13 cm | 11 cm | 63 cm |
| Mean error, river rising 50 cm or more | 54.3 cm | 36.7 cm | 174.8 cm |
| Missed by more than 1 m | 47 | 16 | |
| Below the flood level, and it came in those hours (68) | 54 seen, 11 false | 60 seen, 4 false | |

- Drawing whole storms again, ours is better by 4 to 11 cm. By town it holds in four of the five; in Estrela it is better in 93% of the draws, which is not enough to say so. In 2022 it is a tie.
- Without the ten worst of each side it is 23.3 against 17.6 cm. When the official error is under 1 m the two are nearly equal (18.7 and 16.9).
- The mean of the two (19.4 cm) is no better than ours alone.
- First warning that the flood level would be passed, in the 60 floods with a bulletin: 5 h before in the bulletins (50 floods), 11 h in our alarm (57 floods). The survey was first twice in Estrela in 2022, twice in São Sebastião do Caí (2024-05-11, 2026-07-29) and twice in Montenegro (2023-07-09, 2026-07-29).
- What favours us: the survey works live, publishes only when the river is already high, and takes a median of 98 minutes from the readings to the bulletin. Ours is an exam done afterwards.

The bulletins also hold readings of hours in which our series is silent: 122 measured by a gauge or by an observer. (An earlier version of this page said 195 and quoted Muçum at 2332 cm. It was wrong: where the gauge was silent the reader took the flood level written in the next column, and that 2332 is marked in the bulletin as an estimate. Estimates are left out now.)

The 4 and 10 hour models were never used to choose anything: they are the recipe chosen at 6 and 12 hours. Running again changed the 6 and 12 hour forecasts by more than 1 cm in up to 3% of the hours (21 cm at most, in Estrela), because a thousandth of a centimetre in an input can send a tree the other way; no count of floods changed.

## When the gauge of the town goes silent

It happens in the floods. Without the reading the model had nothing to say, and nine floods of the test years were not even counted, because only the bulletins of the survey have them. `research/blind.py` is a model for that hour: the other gauges, the rain and the physical model go on, and of the town it knows the last level seen and how long ago. It learns on hours whose gauge was well, as if it had been silent for a time drawn by lot. The readings of the bulletins never enter the training.

First exam, gauge switched off on purpose, alarm level, the same 66 floods:

| Gauge silent for | Error now, high water | 6 h ahead, rising | 12 h ahead, rising | Floods 3 h or more before | False a town a year |
|---|---|---|---|---|---|
| speaks | - | 44 cm | 72 cm | 62 | 0.31 |
| 3 h | 39 cm | 82 cm | 94 cm | 56 | 0.31 |
| 12 h | 48 cm | 90 cm | 99 cm | 55 | 0.21 |
| 24 h | 56 cm | 91 cm | 100 cm | 55 | 0.14 |
| for good | 71 cm | 95 cm | 101 cm | 53 | 0.28 |

Second exam, the real silences, judged by the 122 readings of the bulletins: half of the estimates of the level at that moment within 43 cm, mean error 85 cm; 6 hours before, 34 and 72 cm.

With the river completed by the bulletins the test years have 75 floods (`research/whole.py`). The model that needs the gauge warns 63 of them; the two together warn 71, with 0.34 false alarms a town a year instead of 0.31. The nine floods that only the bulletins have were all warned, 9 to 22 hours before. Ten warnings fell in hours that nobody measured and cannot be judged; they are counted apart, not as right.

Weak places: Estrela without its gauge (8 to 10 of 16), and the top of the great floods is said too low.

**A gauge that went mad.** Costa do Rio Cadeia read 494, 118, 1092 and 999 cm within hours in July 2024, after the flood of May, and the Caí model believed it. Found because the blind model gave alarms in a calm week. `mad` in `pipeline/clean.py` silences a gauge that swings a metre up and down three times in two days, unless it always does, which is a dam at work. In the gauges the towns read it silences 45 hours in eight years.

## Is it overfitting?

The networks memorise a lot. Error 12 hours ahead on rises, as a share of the size of the river, on the same hours of
2021 to 2025: 27% (recipe of before) and 31% (best of the search) when the network had not seen the year, 12% and 4%
after learning it. No score here uses years it learned from, but the gap says there is room for more data or less memory.

The rest of this section is from the old data.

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
