"""Official reference levels, in cm.

From Tables 1 and 2 of "Tempos de deslocamento de aumento nos níveis dos rios
Caí e Taquari", Geological Survey of Brazil (SGB), 2025:
https://rigeo.sgb.gov.br/handle/doc/25757
Attention: a flood is possible. Alert: a flood is likely. Flood: the first damage in town.
"""
LEVELS = {
    "86472600": (600, 900, 1500), "86510000": (500, 900, 1800), "86720000": (500, 900, 1200),
    "86780000": (400, 600, 1000), "86879300": (1500, 1700, 1900), "86881000": (900, 1200, 1650),
    "86895000": (700, 1100, 1400), "86950000": (400, 650, 850), "87160000": (200, 300, 470),
    "87170000": (500, 700, 1050), "87230000": (500, 700, 1000), "87270000": (300, 400, 600),
}
