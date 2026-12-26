"""The other rivers of the state: the gauges with an official flood level, and what each one hears.

The two steep valleys have models of their own (pipeline/river.py). These rivers are longer and slower, and most of what will reach a
town is already in the gauges above it, so all of them share one recipe, each town with its own numbers.

Levels in cm. SGB: technical note of the reference levels of its warning systems, November 2026 (rigeo.sgb.gov.br/handle/doc/26209), and
the bulletins of 2026 (doc/26251, doc/26264). Where two of them differ the lower one is used. PRESS: only seen in the page of river levels
of a newspaper (agorars.com/monitor-dos-rios), so the screen says so.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Place:
    slug: str
    name: str
    river: str
    basin: str
    levels: tuple[int | None, int | None, int | None]  # attention, alert, flood
    source: str = "SGB"
    drains: tuple[float, float] | None = None  # a point of the river, where the gauge itself falls in the basin beside


PLACES = {
    "74100000": Place("irai", "Iraí", "Rio Uruguai", "Uruguai", (500, 600, 800)),
    "74500000": Place("tiradentes-do-sul", "Tiradentes do Sul", "Rio Uruguai", "Uruguai", (1700, 1900, 2100)),
    "74720000": Place("porto-maua", "Porto Mauá", "Rio Uruguai", "Uruguai", (800, 950, 1050)),
    "74800000": Place("porto-lucena", "Porto Lucena", "Rio Uruguai", "Uruguai", (800, 900, 1000)),
    "75550000": Place("garruchos", "Garruchos", "Rio Uruguai", "Uruguai", (1300, 1400, 1500)),
    "75780000": Place("sao-borja", "São Borja", "Rio Uruguai", "Uruguai", (700, 800, 900)),
    "75900000": Place("itaqui", "Itaqui", "Rio Uruguai", "Uruguai", (630, 730, 830)),
    "77150000": Place("uruguaiana", "Uruguaiana", "Rio Uruguai", "Uruguai", (650, 750, 850)),
    "76251000": Place("dom-pedrito", "Dom Pedrito", "Rio Santa Maria", "Ibicuí", (940, 1020, 1100)),
    "76310000": Place("rosario-do-sul", "Rosário do Sul", "Rio Santa Maria", "Ibicuí", (450, 550, 650)),
    "76560000": Place("manoel-viana", "Manoel Viana", "Rio Ibicuí", "Ibicuí", (760, 860, 960)),
    "76750000": Place("alegrete", "Alegrete", "Rio Ibirapuitã", "Ibicuí", (750, 850, 970)),
    "76800000": Place("passo-mariano-pinto", "Passo Mariano Pinto", "Rio Ibicuí", "Ibicuí", (700, 750, 1050)),
    "77500000": Place("quarai", "Quaraí", "Rio Quaraí", "Quaraí", (600, 750, 950)),
    "85400000": Place("dona-francisca", "Dona Francisca", "Rio Jacuí", "Jacuí", (None, None, 750), "PRESS", (-53.35, -29.55)),
    "85900000": Place("rio-pardo", "Rio Pardo", "Rio Jacuí", "Jacuí", (850, 1000, 1250)),
    "87010000": Place("triunfo", "Triunfo", "Rio Jacuí", "Jacuí", (350, 425, 525)),
    "87380000": Place("campo-bom", "Campo Bom", "Rio dos Sinos", "Sinos", (500, 600, 680), "PRESS"),
    "87382000": Place("sao-leopoldo", "São Leopoldo", "Rio dos Sinos", "Sinos", (350, 400, 450)),
    "87399000": Place("gravatai", "Gravataí", "Rio Gravataí", "Gravataí", (300, 375, 475)),
    "87450004": Place("porto-alegre", "Porto Alegre", "Guaíba", "Guaíba", (190, 260, 300), drains=(-51.32, -29.99)),
    "86472600": Place("santa-tereza", "Santa Tereza", "Rio Taquari", "Taquari", (600, 900, 1500)),
    "86881000": Place("bom-retiro-do-sul", "Bom Retiro do Sul", "Rio Taquari", "Taquari", (900, 1200, 1650)),
    "86895000": Place("porto-mariante", "Porto Mariante", "Rio Taquari", "Taquari", (700, 1100, 1400)),
    "86950000": Place("taquari", "Taquari", "Rio Taquari", "Taquari", (400, 650, 850)),
    "87230000": Place("costa-do-cadeia", "Costa do Cadeia", "Rio Cadeia", "Caí", (500, 790, 1000)),
}
BANDS = {"near": (0, 80), "middle": (80, 200), "upper": (200, 450), "far": (450, 9000)}  # km along the river
