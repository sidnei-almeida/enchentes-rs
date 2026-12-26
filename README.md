# Enchentes RS

River level forecasts and flood warnings for the Taquari and Caí valleys, in Rio Grande do Sul, Brazil, from open data.

This is an independent study. It does not replace the alerts of Defesa Civil.

![Six floods as they were forecast twelve hours before](reports/figures/04-six-floods.png)

## Results

Five towns, 2021 to 2026. Every year is forecast only with what was learned from the years before it.

| Level of warning | Floods warned 3 hours or more before | Half of them with at least | False warnings per town per year |
|---|---|---|---|
| Observation | 62 of 66 | 16 hours | 1.1 |
| Attention | 62 of 66 | 12 hours | 0.8 |
| Alarm | 62 of 66 | 11 hours | 0.3 |

The four floods missed are those of Estrela in 2022, when its gauge had little history to learn from.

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

All the numbers are in [reports/metrics](reports/metrics) and the other charts in [reports/figures](reports/figures).

## Limits

- The forecasts have not run live yet. That is the only proof that counts, and it is the next step.
- In May 2024 the forecast for Muçum went up to 8 metres too high after the peak.
- A gauge that stops leaves a town without a reliable reading. That must never be shown as safe.

## Sources

River and rain readings: Agência Nacional de Águas e Saneamento Básico (ANA) and the state network. Weather forecasts: open archives of national weather services. Official bulletins: Serviço Geológico do Brasil.
