"""Prepara los municipios de CINES sin copiar la configuración del usuario."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main():
    from cines import __version__, cadenas, geografia, tarifas_extra
    from cines.coincidencias import key
    from cines.errors import UsageError
    from cines.exhibidores.contraste import EVENTS, PREFER_GUIDE, UNNAMED
    from cines.exhibidores.tucine import FACTS, NAMES, TITLES

    towns, provinces, aliases = geografia._index()
    names = {}
    for alias in sorted(aliases):
        try:
            location = geografia.resolve(alias)
        except UsageError:
            location = None
        names[alias] = location["ine"] if location else None
    data = {
        "version": __version__,
        "credit": (
            "Obra derivada de NGMEP (ign.es) e IGR-PO (scne.es). "
            "CC BY 4.0 https://creativecommons.org/licenses/by/4.0/"
        ),
        "towns": towns,
        "links": cadenas._SITES,
        "titles": TITLES,
        "filmFacts": FACTS,
        "datedPrices": tarifas_extra.DATED,
        "priceSources": tarifas_extra._CINEMAS,
        "buildings": cadenas._BUILDINGS,
        "cinemaLengths": json.loads(
            (ROOT / "src/cines/datos/metrajes.json").read_text(encoding="utf-8")
        ),
        "filmLabels": json.loads((ROOT / "src/cines/datos/versiones.json").read_text(encoding="utf-8")),
        "durations": json.loads((ROOT / "src/cines/datos/duraciones.json").read_text(encoding="utf-8")),
        "filmNames": NAMES,
        "events": EVENTS,
        "preferredGuides": PREFER_GUIDE,
        "untitled": UNNAMED.pattern,
        "guides": json.loads((ROOT / "src/cines/datos/contrastes.json").read_text(encoding="utf-8")),
        "provinces": {k: sorted(v) for k, v in provinces.items()},
        "names": names,
        "options": {tag: sorted(ids) for tag, ids in sorted(aliases.items()) if len(ids) > 1},
        "venues": json.loads((ROOT / "src/cines/datos/recintos.json").read_text(encoding="utf-8")),
        "identities": json.loads(
            (ROOT / "src/cines/datos/identidades.json").read_text(encoding="utf-8")
        ),
    }
    for city in ("Madrid", "Salamanca", "Béjar", "Granada", "Las Palmas", "L'Hospitalet"):
        assert data["names"][key(city)] == geografia.resolve(city)["ine"]
    target = ROOT / "remoto/municipios.json"
    target.write_text(
        json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True),
        encoding="utf-8",
    )
    print(f"CINES {__version__} · {len(towns)} municipios · {len(names)} nombres")


if __name__ == "__main__":
    main()
