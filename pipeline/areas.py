"""Official drainage area of each gauge of the Guaíba and coastal basins, from the inventory of ANA.

Writes data/areas.parquet (code, km2). Areas worked out from the map are checked against it.
"""
import re
import time
import urllib.error
import urllib.request

import polars as pl

URL = ("http://telemetriaws1.ana.gov.br/ServiceANA.asmx/HidroInventario?codEstDE=86000000&codEstATE=87999999&tpEst=1&nmEst=&nmRio="
       "&codSubBacia=&codBacia=&nmMunicipio=&nmEstado=&sgResp=&sgOper=&telemetrica=")


def main() -> None:
    for wait in (10, 60, 300, 0):  # the service often answers with an error and comes back
        try:
            with urllib.request.urlopen(URL, timeout=120) as reply:
                text = reply.read().decode("utf8", "ignore")
            break
        except urllib.error.HTTPError:
            if not wait:
                raise
            time.sleep(wait)
    found = {}
    for part in re.findall(r"<Table .*?</Table>", text, re.DOTALL):
        code, area = re.search(r"<Codigo>(\d+)<", part), re.search(r"<AreaDrenagem>([\d.,]+)<", part)
        if code and area and float(area[1]) > 0:
            found[code[1]] = float(area[1])
    pl.DataFrame({"code": list(found), "km2": list(found.values())}).write_parquet("data/areas.parquet")
    print(len(found), "official areas")


if __name__ == "__main__":
    main()
