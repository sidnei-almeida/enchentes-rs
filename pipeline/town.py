"""What stands in each town and the level of the river at which the water gets to it.

Schools, health units, police, fire brigade, public offices, homes for the old, water, power, food, fuel, medicine and industry come from
OpenStreetMap, from the national register of health units (CNES) and from the addresses of the 2022 census (IBGE, CNEFE), and go to the map with
their names: web/public/map/<slug>/services.json. Homes, farms and firms are only counted: web/src/lib/town.json has how many there are under
water at each level that is drawn. No address leaves this file, and neither does the name of a person: a doctor's or a lawyer's office is not kept.
The level of each point is read in the picture that the screen makes the water from, so the count and the map never disagree.
Run after pipeline/depth.py: python -m pipeline.town [fetch | a place ...]
"""
import io
import json
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import zipfile
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import polars as pl
import shapely
from PIL import Image
from scipy.ndimage import minimum_filter
from shapely.geometry import shape

from pipeline.around import SPOTS, wide_box_of
from pipeline.risk import ROOT
from pipeline.shapes import OUT, write

FACTS, TOWN, DRAWN = Path("web/src/lib/depth.json"), Path("web/src/lib/town.json"), Path("web/src/lib/drawn.json")
CENSUS, HEALTH, STREET = ROOT / "cnefe", ROOT / "cnes/cnes.zip", ROOT / "lugares/osm-town"
TRADE = ("market", "fuel", "pharmacy", "firm")  # many of them: on the map only where the water gets
APART = {"school": 90, "health": 90, "police": 150, "fire": 150, "public": 70, "care": 90, "water": 200, "power": 200, "market": 60, "fuel": 80, "pharmacy": 40, "firm": 80}  # metres under which two of a kind are one
OF_TAG = {
    "amenity": {"school": "school", "kindergarten": "school", "college": "school", "university": "school", "hospital": "health", "clinic": "health", "police": "police", "fire_station": "fire", "townhall": "public",
                "courthouse": "public", "prison": "public", "bus_station": "public", "social_facility": "care", "fuel": "fuel", "pharmacy": "pharmacy", "marketplace": "market"},
    "shop": {"supermarket": "market", "mall": "market", "wholesale": "market"}, "power": {"substation": "power", "plant": "power"}, "man_made": {"water_works": "water", "wastewater_plant": "water", "pumping_station": "water", "works": "firm", "silo": "firm"},
    "landuse": {"industrial": "firm"}, "building": {"industrial": "firm"}, "office": {"government": "public"}, "aeroway": {"aerodrome": "public"},
}
PLAIN = {"power": "Subestação de energia", "water": "Estação de água ou esgoto", "fuel": "Posto de combustível", "pharmacy": "Farmácia", "market": "Supermercado", "police": "Polícia", "fire": "Bombeiros"}
UNITS = {1: "", 2: "", 4: "", 5: "", 7: "", 15: "", 20: "", 21: "", 42: "", 61: "", 62: "", 69: "", 70: "", 73: ""}  # posts, health centres, hospitals, emergency rooms, ambulances, blood and mental health
NOT = r"DEPOSITO|GARAGEM|ALMOXARIFADO|VAG[OA]\b|ANTIG[OA]|DESATIVAD|ABANDONAD|GALPAO|OFICINA|BORRACHARIA|LANCHERIA|RESTAURANTE|\bBAR\b"
# In these two kinds many are the office of one person, or a shop: only what has the name of a public place is kept.
ONLY = {
    "health": r"HOSPITAL|\bUBS|\bUSF|\bESF|\bPSF|\bEAP\b|\bEMAP|\bUPA\b|^POSTO|^UNIDADE|^CENTRO (DE|MUNICIPAL|MATERNO|ESPECIALIZADO)|\bCAPS|\bSAMU\b|SANTA CASA|PRONTO|POLICLINICA|SAUDE|SALUD|AMBULATORIO|HEMOCENTRO|HEMORGS|^U\.?S\.?\b|\bPAM\b|FARMACIA (BASICA|MUNICIPAL)|^EQUIPE DE ATENCAO|INSTITUTO DE CARDIOLOGIA|INSTITUTO DO CEREBRO",
    "care": r"ASILO|IDOS|REPOUSO|GERIATR|ABRIGO|\bLAR\b|ALBERGUE|ACOLHIMENTO|\bAPAE\b|LONGA PERMANENCIA|CASA LAR|RESIDENCIAL|REFUGIO|HOGAR|ANCIAN|SENIOR",
}
RETAIL = r"CONSULT|ODONTO|FISIOTER|PSICOLOG|ESTETIC|ADVOCACIA|ADVOGAD|DENTISTA|DERMATO|VETERIN|\bPLANO\b|SINDICATO|LTDA|CONVENIO"
RULES = [  # kind, species of the census, what the name has, what it has not
    ("school", "4", r"ESCOLA|\bEMEI|\bEMEF|\bEEEF|\bEEEM|CRECHE|COLEGIO|INSTITUTO|UNIVERSIDADE|FACULDADE|JARDIM D|\bIF(SUL|RS|FAR)|SENA[IC]|\bAPAE|CIEP|CAMPUS|URCAMP|UNIPAMPA|UNISC|UFRGS|PUCRS|UNISINOS|EDUCACAO INFANTIL|BERCARIO",
     r"AUTO ?ESCOLA|CONDUTORES|MUSICA|IDIOMA|INGLES|FUTEBOL|DANCA|BALLET|NATACAO|INFORMATICA|CURSO|REFORCO|DESATIVAD|VAGA\b|ESCOLINHA|CABELEIR|SAMBA|SECRETARIA|YOGA|LUTA|TENIS|CORTE"),
    ("health", "5", r"HOSPITAL|UNIDADE (BASICA|DE SAUDE)|\bUBS\b|\bESF\b|POSTO DE SAUDE|POSTO SAUDE|PRONTO|\bUPA\b|\bSAMU\b|\bCAPS\b|SANTA CASA|CENTRO DE SAUDE|NUCLEO DE SAUDE|AMBULATORIO MUN|POLICLINICA|HEMOCENTRO|FARMACIA (BASICA|MUNICIPAL)", r"VETERIN|\bDR\b.*CONSULT|ODONTO"),
    ("fire", "6", r"BOMBEIRO", NOT),
    ("police", "6", r"DELEGACIA|BRIGADA MILITAR|POLICIA|POSTO POLICIAL|BATALHAO|\bBPM\b|PELOTAO|GUARDA MUNICIPAL", NOT + r"|EXERCITO|INFANTARIA|ENGENHARIA|TRIBUTARIA|SINDICATO|ASSOCIACAO"),
    ("care", "2", r"ASILO|IDOSO|REPOUSO|GERIATR|ABRIGO|ANCI|LAR\b|LONGA PERMANENCIA|ACOLHIMENTO", r"HOTEL|MOTEL"), ("care", "6", r"ASILO|IDOSOS|CASA DE REPOUSO|GERIATR|ABRIGO|LONGA PERMANENCIA", NOT + r"|ANIMA"),
    ("public", "2", r"PRESIDIO|PENITENCIARIA|QUARTEL", NOT),
    ("water", "6", r"\bCORSAN\b|SANEAMENTO|TRATAMENTO (DE|DA) (AGUA|ESGOTO)|\bSEMAE\b|\bDMAE\b|\bCOMUSA\b|CAPTACAO DE AGUA|CASA DE BOMBA|BOMBEAMENTO|HIDRAULICA MUN|\bETA\b|\bETE\b", NOT + r"|MATERIA|LOJA|CONEX"),
    ("power", "6", r"SUBESTACAO|\bCEEE\b|\bRGE\b|\bCERTEL\b|\bCOPREL\b|\bCRELUZ\b|HIDRELETRICA|TERMELETRICA", NOT + r"|LOJA|TRANSFORMADOR"),
    ("public", "6", r"^PREFEITURA|^CENTRO ADMINISTRATIVO|^SEDE (DA )?PREFEITURA|^FORUM\b|CAMARA (MUNICIPAL|DE VEREADORES)|PRESIDIO|PENITENCIARIA|DEFESA CIVIL|\bCRAS\b|\bCREAS\b|CONSELHO TUTELAR|ESTACAO RODOVIARIA|^RODOVIARIA\b|^CORREIOS?\b|AGENCIA DOS CORREIOS|QUARTEL|MINISTERIO PUBLICO|JUSTICA (FEDERAL|DO TRABALHO)", NOT + r"|SINDICATO|ASSOCIACAO"),
    ("market", "6", r"SUPERMERCADO|HIPERMERCADO|\bATACADAO|ATACAREJO|MERCADO PUBLICO", NOT + r"|MINI"),
    ("fuel", "6", r"POSTO DE (GASOLINA|COMBUST)|AUTO POSTO|POSTO (IPIRANGA|SHELL|BR\b|PETROBRAS|TEXACO|ALE\b|RODOIL|CHARRUA|LATINA|BUFFON|SIM\b)", NOT + r"|LAVAGEM|CONVENIENCIA"),
    ("pharmacy", "6", r"FARMACIA|DROGARIA", NOT + r"|VETERIN|MANIPULACAO"),
    ("firm", "6", r"^INDUSTRIA|FRIGORIFICO|COOPERATIVA|METALURGICA|CURTUME|CEREALISTA|LATICINIO|^SILOS?\b|^ENGENHO|BENEFICIAMENTO|TRANSPORTADORA|MOINHO|CERAMICA|^FABRICA DE (CALCADO|MOVE|RACA|ALIMENT|TIJOLO|EMBALAGE|MASSA|BEBIDA|PAPE|PLASTICO|TECIDO|CIMENTO|CONCRETO)|FUMAGEIRA|TABACO", NOT + r"|ESCRITORIO|LOJA|CONSERTO|CREDITO|SICREDI|SICOOB"),
]
NO_FIRM = r"\bVAG[OA]S?\b|SEM NOME|GALPAO|GALPOES|^GARAGEM|^DEPOSITO|ESTACIONAMENTO|FECHAD[OA]|IGREJA|TEMPLO|CAPELA|CEMITERIO|^PAVILHAO$|^CASA DE LUZ|SALAO (PAROQUIAL|COMUNITARIO)|GINASIO|^PRACA|DESOCUPAD|DESATIVAD|CENTRO ESPIRITA|TERREIRO|CASA DE BOMBA|^TORRE\b"
SPOKEN = {w.upper(): s for w, s in {
    "sao": "São", "joao": "João", "jose": "José", "antonio": "Antônio", "educacao": "Educação", "saude": "Saúde", "basica": "Básica", "basico": "Básico", "publica": "Pública", "publico": "Público", "policia": "Polícia", "farmacia": "Farmácia",
    "medio": "Médio", "tecnica": "Técnica", "tecnico": "Técnico", "infancia": "Infância", "crianca": "Criança", "criancas": "Crianças", "colegio": "Colégio", "clinica": "Clínica", "agua": "Água", "estacao": "Estação", "industria": "Indústria",
    "comercio": "Comércio", "presidio": "Presídio", "penitenciaria": "Penitenciária", "forum": "Fórum", "camara": "Câmara", "conceicao": "Conceição", "assuncao": "Assunção", "patricio": "Patrício", "rodoviaria": "Rodoviária", "hidraulica": "Hidráulica",
    "nucleo": "Núcleo", "policlinica": "Policlínica", "metalurgica": "Metalúrgica", "ceramica": "Cerâmica", "calcados": "Calçados", "combustivel": "Combustível", "combustiveis": "Combustíveis", "subestacao": "Subestação", "bercario": "Berçário",
    "ambulatorio": "Ambulatório", "laboratorio": "Laboratório", "municipio": "Município", "assistencia": "Assistência", "servico": "Serviço", "urgencia": "Urgência", "emergencia": "Emergência", "movel": "Móvel", "genesio": "Genésio", "gloria": "Glória",
    "vitoria": "Vitória", "getulio": "Getúlio", "ines": "Inês", "tres": "Três", "irma": "Irmã", "irmao": "Irmão", "irmaos": "Irmãos", "lucia": "Lúcia", "luis": "Luís", "nossa": "Nossa", "raca": "Raça", "racao": "Ração", "racoes": "Rações", "geriatrico": "Geriátrico",
    "geriatrica": "Geriátrica", "convivencia": "Convivência", "permanencia": "Permanência", "instituicao": "Instituição", "batalhao": "Batalhão", "pelotao": "Pelotão", "secao": "Seção", "psicossocial": "Psicossocial", "atencao": "Atenção", "frigorifico": "Frigorífico",
    "laticinio": "Laticínio", "laticinios": "Laticínios", "captacao": "Captação", "ministerio": "Ministério", "justica": "Justiça", "agencia": "Agência", "republica": "República", "helena": "Helena", "sebastiao": "Sebastião", "polo": "Polo", "gas": "Gás"}.items()}
SMALL = {"DE", "DA", "DO", "DAS", "DOS", "E", "EM", "A", "O", "PARA", "COM", "AO"}
LETTERS = {"EMEI", "EMEF", "EEEF", "EEEM", "EMEIF", "UBS", "ESF", "UPA", "SAMU", "CAPS", "CEEE", "RGE", "BPM", "CRAS", "CREAS", "APAE", "SENAI", "SENAC", "SESI", "IFSUL", "IFRS", "UFRGS", "PUCRS", "URCAMP", "UNISC", "CIEP", "SEMAE", "DMAE", "ETA", "ETE", "BR", "US", "II", "III", "IV", "CIA", "PM", "AD", "CNEC", "JK", "RS"}


def fetch() -> None:
    """What OpenStreetMap has beside the schools and the police: one question for each town, kept as it came."""
    STREET.mkdir(parents=True, exist_ok=True)
    kinds = '["amenity"~"^(fuel|pharmacy|prison|townhall|courthouse|social_facility|bus_station|marketplace|hospital|clinic|doctors|police|fire_station|school|kindergarten|college|university)$"]', '["shop"~"^(supermarket|mall|wholesale)$"]', '["power"~"^(substation|plant)$"]', \
        '["man_made"~"^(water_works|wastewater_plant|works|silo|pumping_station)$"]', '["landuse"="industrial"]["name"]', '["building"="industrial"]["name"]', '["office"="government"]', '["aeroway"="aerodrome"]'
    for slug in SPOTS:
        west, south, east, north = wide_box_of(slug)
        if (path := STREET / f"{slug}.json").exists():
            continue
        asked = "[out:json][timeout:120];(" + "".join(f"nwr{k}({south:.4f},{west:.4f},{north:.4f},{east:.4f});" for k in kinds) + ");out center tags;"
        request = urllib.request.Request("https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": asked}).encode(), {"User-Agent": "river-map-build/1.0"})
        path.write_bytes(urllib.request.urlopen(request, timeout=150).read())
        time.sleep(5)


def bare(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.upper()) if not unicodedata.combining(c))


def said(name: str) -> str:
    """The census writes in capitals, with no accents, and cuts a name at forty letters."""
    cut = len(name) >= 40 and " " in name
    name = name.rsplit(" ", 1)[0] if cut else name
    words = re.sub(r"\s+", " ", re.sub(r"\b(LTDA|EIRELI|S/?A|ME|EPP)\b\.?", "", name)).strip(" -.,").split()
    return " ".join(w if w in LETTERS else w.lower() if w in SMALL and i else SPOKEN.get(w, w.capitalize()) for i, w in enumerate(words)) + ("…" if cut else "")


def census(town: str) -> pl.DataFrame:
    with zipfile.ZipFile(next(CENSUS.glob(f"{town}*.zip"))) as box:
        text = box.read(next(n for n in box.namelist() if n.lower().endswith(".csv")))
    return pl.read_csv(io.BytesIO(text), separator=";", infer_schema=False, columns=["LATITUDE", "LONGITUDE", "COD_ESPECIE", "DSC_ESTABELECIMENTO"]).select(
        lon=pl.col("LONGITUDE").cast(pl.Float64), lat=pl.col("LATITUDE").cast(pl.Float64), kind="COD_ESPECIE", name=pl.col("DSC_ESTABELECIMENTO").fill_null("")).drop_nulls(["lon", "lat"])


def register(town: str) -> list[tuple[float, float, str, str]]:
    """The public health units and the hospitals of a town that are open."""
    with zipfile.ZipFile(HEALTH) as box:
        rows = pl.read_csv(io.BytesIO(box.read(box.namelist()[0])), separator=";", infer_schema=False, encoding="utf8-lossy", truncate_ragged_lines=True)
    rows = rows.filter((pl.col("CO_IBGE") == town[:6]) & pl.col("CO_MOTIVO_DESAB").is_null() & pl.col("NU_LATITUDE").is_not_null() & pl.col("TP_UNIDADE").cast(pl.Int32, strict=False).is_in(list(UNITS)))
    return [(float(lon), float(lat), "health", said(bare(name))) for name, lat, lon in rows.select("NO_FANTASIA", "NU_LATITUDE", "NU_LONGITUDE").iter_rows() if name and not re.search(r"ACADEMIA|SECRETARIA|CENTRAL DE|VIGILANCIA", bare(name))]


def street(slug: str) -> list[tuple[float, float, str, str]]:
    out = []
    for e in json.loads((STREET / f"{slug}.json").read_text())["elements"]:
        tags, at = e.get("tags", {}), e.get("center", e)
        kind = next((of[tags[tag]] for tag, of in OF_TAG.items() if tags.get(tag) in of), None)
        name = tags.get("name") or tags.get("operator") or PLAIN.get(kind)
        if not kind or not name or "lon" not in at or "disused" in " ".join(tags) or "DESATIVAD" in bare(name) or (kind == "school" and re.search(r"PARK|FESTA|FUTEBOL|AUTO ?ESCOLA|IDIOMA|WIZARD|CCAA|INGLES|DANCA", bare(name))):
            continue
        if tags.get("office") == "government" and not re.search(r"PREFEIT|SECRETARIA|CRAS\b|CREAS\b|INSS|FORUM|CAMARA|RECEITA|DETRAN|MINISTERIO|JUSTICA|DEFESA|TRIBUNAL|INTENDENCIA|JUZGADO|CONSELHO|EMATER|IBGE|FISCAL", bare(name)):
            continue
        # Somebody may have drawn a hospital and called it police.
        if re.search(r"^HOSPITAL|SANTA CASA|PRONTO SOCORRO", bare(name)):
            kind = "health"
        elif re.search(r"\bC?CRAS\b|\bCREAS\b", bare(name)):
            kind = "public"
        elif "BOMBEIRO" in bare(name) or "BOMBERO" in bare(name):
            kind = "fire"
        elif re.search(r"GENDARMER|POLICIA|BRIGADA MILITAR|DELEGACIA", bare(name)) and kind in ("public", "police"):
            kind = "police"
        out.append((at["lon"], at["lat"], kind, name.strip()))
    return out


def one_each(spots: list[tuple[float, float, str, str]], lat: float) -> list[tuple[float, float, str, str]]:
    """The first of those that are the same thing told twice: near each other, or with the same name a little further."""
    kept: list[tuple[float, float, str, str]] = []
    for spot in spots:
        far = lambda other, spot=spot: 111_000 * np.hypot((spot[0] - other[0]) * np.cos(np.radians(lat)), spot[1] - other[1])
        words = set(bare(spot[3]).split()) - SMALL
        if not any(k[2] == spot[2] and ((d := far(k)) < APART[spot[2]] or (d < 900 and len(words & (set(bare(k[3]).split()) - SMALL)) >= max(2, 0.7 * len(words)))) for k in kept):
            kept.append(spot)
    return kept


def place(slug: str) -> tuple[str, dict]:
    facts, spot, levels = json.loads(FACTS.read_text())[slug], SPOTS[slug], json.loads(DRAWN.read_text())[slug]["levels"]
    west, south, east, north = facts["box"]
    red = np.asarray(Image.open(OUT / slug / "depth.webp").convert("RGB"))[..., 0].astype("float32")
    wet = np.where(red <= 250, facts["base"] + np.maximum(red - 1, 0) / 249 * (facts["top"] - facts["base"]), np.inf)

    def level_at(lon: np.ndarray, lat: np.ndarray, grid: np.ndarray) -> np.ndarray:
        col, row = ((np.asarray(lon) - west) / (east - west) * grid.shape[1]).astype(int), ((north - np.asarray(lat)) / (north - south) * grid.shape[0]).astype(int)
        here = (col >= 0) & (row >= 0) & (col < grid.shape[1]) & (row < grid.shape[0])
        return np.where(here, grid[np.clip(row, 0, grid.shape[0] - 1), np.clip(col, 0, grid.shape[1] - 1)], np.nan)

    people = census(spot["town"]).with_columns(level=pl.lit(0.0))
    homes = people.filter(pl.col("kind") == "1").height  # of the whole municipality, also where the picture does not get
    people = people.with_columns(level=pl.Series(level_at(people["lon"].to_numpy(), people["lat"].to_numpy(), wet))).filter(pl.col("level").is_not_nan())
    inside = lambda s: west < s[0] < east and south < s[1] < north
    named = street(slug) + [s for s in register(spot["town"]) if inside(s)]
    for kind, species, has, has_not in RULES:
        some = people.filter((pl.col("kind") == species) & pl.col("name").str.contains(has) & ~pl.col("name").str.contains(has_not))
        named += [(lon, lat, kind, said(name)) for lon, lat, name in some.sort("name").select("lon", "lat", "name").iter_rows()]
    spots = one_each([s for s in named if s[2] not in ONLY or (re.search(ONLY[s[2]], bare(s[3])) and not re.search(RETAIL, bare(s[3])))], spot["lat"])
    # A building is wider than its point: the water that touches it counts.
    first = level_at([s[0] for s in spots], [s[1] for s in spots], minimum_filter(wet, 3)) if spots else np.zeros(0)
    marks = [0 if not np.isfinite(v) else int(max(levels[0], np.ceil(v / 10) * 10)) for v in first]
    keep = [(s, m) for s, m in zip(spots, marks, strict=True) if m or s[2] not in TRADE]
    # The map shows the neighbours too; what is counted for a town is inside its own municipality.
    land = shapely.union_all([shape(f["geometry"]) for f in json.loads((OUT / "limits.json").read_text())["features"] if f["properties"]["s"] == slug])
    own = [bool(shapely.contains_xy(land, s[0], s[1])) for s, _ in keep]
    mine = [(s[2], m) for (s, m), here in zip(keep, own, strict=True) if here]
    write(OUT / slug / "services.json", [(shapely.Point(round(s[0], 5), round(s[1], 5)), {"n": s[3], "k": s[2], "l": m} | ({} if here else {"o": 0})) for (s, m), here in zip(keep, own, strict=True)])
    firms = people.filter((pl.col("kind") == "6") & ~pl.col("name").str.contains(NO_FIRM))
    under = lambda table: [int((table["level"] <= cm).sum()) for cm in levels]
    count = lambda kinds: [sum(0 < m <= cm for kind, m in mine if kind in kinds) for cm in levels]
    row = {"town": spot["town"], "levels": levels, "home": under(people.filter(pl.col("kind") == "1")), "firm": under(firms), "farm": under(people.filter(pl.col("kind") == "3")), "school": count(("school",)), "health": count(("health",)),
           "safety": count(("police", "fire")), "public": count(("public", "care", "water", "power")), "homes": homes, "firms": firms.height}
    print(f"{slug:22} {len(keep):5} places on the map, of {row['homes']:6} homes {row['home'][0]:5} at {levels[0]} and {row['home'][-1]:6} at {levels[-1]}; firms {row['firm'][-1]}, schools {row['school'][-1]}, health {row['health'][-1]}, police and fire {row['safety'][-1]}, public {row['public'][-1]}", flush=True)
    return slug, row


def main(only: list[str]) -> None:
    if only == ["fetch"]:
        return fetch()
    slugs = [s for s in SPOTS if (not only or s in only) and (OUT / s / "depth.webp").exists()]
    with ProcessPoolExecutor(6, mp_context=get_context("spawn")) as pool:
        found = dict(pool.map(place, slugs))
    known = json.loads(TOWN.read_text()) if TOWN.exists() else {}
    TOWN.write_text(json.dumps(known | found, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main(sys.argv[1:])
