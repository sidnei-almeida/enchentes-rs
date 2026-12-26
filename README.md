# Enchentes RS

River level forecasts and flood warnings for Rio Grande do Sul, Brazil, from open data: 33 places with a known flood level on nine river systems, and the live level of about 200 more gauges.

This is an independent study. It does not replace the alerts of Defesa Civil. It is an aid for whoever watches the river: a warning says where to look, and a person checks the readings before acting.

![Six floods as they were forecast twelve hours before](reports/figures/04-six-floods.png)

## Results

### The Taquari and Caí valleys

Muçum, Encantado, Estrela, São Sebastião do Caí and Montenegro, 2021 to 2026. Every year is forecast only with what was learned from the years before it.

| Level of warning | Floods warned 3 hours or more before | Half of them with at least | False warnings per town per year |
|---|---|---|---|
| Observation | 62 of 66 | 16 hours | 1.1 |
| Attention | 62 of 66 | 12 hours | 0.8 |
| Alarm | 62 of 66 | 11 hours | 0.3 |

The four floods missed are those of Estrela in 2022, when its gauge had little history to learn from.

### Nova Palmira

A small town high up the Caí, where the water comes fast. Its own model joined on 26 December 2026 and is counted apart, 2021 to 2026:

| Level of warning | Floods warned 3 hours or more before | Half of them with at least | False warnings per year |
|---|---|---|---|
| Observation | 12 of 12 | 21 hours | 5.0 |
| Attention | 12 of 12 | 9 hours | 4.7 |
| Alarm | 12 of 12 | 7 hours | 1.5 |

It warns falsely more often than the other towns: a warning here is a call to look at the river, not a certainty. With its gauge silent for a day it still warns the 12.

### The other rivers

Since 26 December 2026 the Uruguai, Ibicuí, Quaraí, Jacuí, Sinos, Gravataí and Guaíba are in too, with the lower Taquari and Caí: 26 places, forecast up to 48 hours ahead. Each year from 2022 to 2026 was forecast only with the years before it.

| Level of warning | Floods warned 3 hours or more before | Median warning | False warnings per place per year |
|---|---|---|---|
| Attention | 199 of 200 | 48 hours | 3.7 |
| Alarm | 186 of 200 | 34 hours | 1.2 |

The average hides weak places. In Iraí the alarm caught 10 of 18 floods, in Dona Francisca 10 of 13 and in Porto Alegre 2 of 4; there the attention level is the one to follow. Six places had only one or two floods in these years, which proves little. With the water high, the river stayed below the announced maximum about 8 times in 10: it is not a worst case. Place by place: [state-places.csv](reports/metrics/state-places.csv).

Flood levels are the ones published by the Brazilian Geological Survey. For Dona Francisca and Campo Bom no official document was found and the level is the one the press reports; the dashboard says so.

### Beside the official forecast

The Brazilian Geological Survey (SGB) keeps its bulletins in public. Each forecast written in them since 2022 was compared with ours for the same town, the same hour of the readings and the same hours ahead: 832 forecasts.

| | Official bulletin | This project |
|---|---|---|
| Mean error, every forecast | 27 cm | 20 cm |
| Mean error, river rising | 54 cm | 37 cm |
| Missed by more than 1 metre | 47 | 16 |
| First warning of the flood level, median | 5 hours before | 11 hours before |

In an ordinary hour the two are nearly equal (13 and 11 cm in the middle of the list). The difference is in the hard hours. The comparison favours this project in one way: the survey works live, with gauges failing, and ours is an exam done afterwards on the readings as they are kept.

![Mean error beside the official forecast](reports/figures/01-beside-the-official-forecast.png)

![First warning of each flood](reports/figures/02-first-warning.png)

### When the gauge fails

Gauges stop in the worst floods, and then a forecast that depends on them stops too. A second model takes over when a town's own gauge goes silent. Counting also the floods that only the official bulletins recorded, 75 in all, the project warned 63 of them without it and 71 with it, for almost the same number of false alarms (0.34 per town per year).

All the numbers are in [reports/metrics](reports/metrics) and the other charts in [reports/figures](reports/figures).

## Limits

- The forecasts run live only since 26 December 2026. That is the only proof that counts. The first floods came the same day, in the west of the state, and will be scored when they are over.
- Only the Taquari and Caí valleys have a study of what each level reaches. For the other places the project says how high the river may get, not which homes.
- In May 2024 the forecast for Muçum went up to 8 metres too high after the peak.
- If every gauge goes silent at once, only the satellite is left, and the alarm finds 30 of 75 floods.
- With the town's gauge silent the error 6 hours ahead doubles. It has to be shown as an estimate, and never as safe.

## Sources

River and rain readings: Agência Nacional de Águas e Saneamento Básico (ANA) and the state network. Weather forecasts: open archives of national weather services. Official bulletins: Serviço Geológico do Brasil.
