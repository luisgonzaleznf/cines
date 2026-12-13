"""Genera el índice de CINES a partir del NGMEP y las capitales de IGR-PO."""

import argparse
import csv
import hashlib
import io
import json
import re
from collections import defaultdict
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

OUTPUT = Path(__file__).resolve().parents[1] / "src/cines/datos/municipios.csv"
ENTIDADES = (
    "https://raw.githubusercontent.com/OSM-es/validador-ine/"
    "a9ff1cedf3efe8ecb217d5b2bc24836035488770/ENTIDADES.2025.csv"
)
SHA256 = "56c865780d49970a5a8e9b88beb362565a6fcad7b1140bff895956eccf49a3dd"
NUCLEOS = (
    "https://api-features.ign.es/collections/nuc/items?"
    "f=json&limit=10000&skipGeometry=true&filter=capital%20LIKE%20%27___1__%27"
)
ATTRIBUTION = (
    "Obra derivada de NGMEP CC-BY 4.0 ign.es. Obra derivada de IGR-PO CC-BY 4.0 scne.es. "
    "https://creativecommons.org/licenses/by/4.0/"
)


def read(path: Path | None, url: str) -> bytes:
    if path:
        return path.read_bytes()
    req = Request(url, headers={"User-Agent": "Cines/0.5.0 (https://github.com/mugar123/cines)"})
    limit = 48 << 20
    with urlopen(req, timeout=60) as response:
        payload = response.read(limit + 1)
    if len(payload) > limit:
        raise ValueError("la descarga supera el tamaño previsto")
    return payload


def coordinates(lat, lng) -> tuple[float, float]:
    lat, lng = (float(str(x).replace(",", ".")) for x in (lat, lng))
    if not (27 <= lat <= 44 and -19 <= lng <= 5):
        raise ValueError("coordenadas fuera de España")
    return round(lat, 6), round(lng, 6)


def municipalities(payload: bytes) -> tuple[dict, dict]:
    towns = {}
    capitals = {}
    for row in csv.DictReader(io.StringIO(payload.decode("utf-8-sig")), delimiter=";"):
        kind = row["TIPO"]
        if kind not in {"Municipio", "Capital de municipio"}:
            continue
        ine = row["INEMUNI"]
        code = row["CODIGOINE"]
        if (
            not re.fullmatch("[0-9]{11}", code)
            or code[:5] != ine
            or code[:2] != row["COD_PROV"]
            or (kind == "Municipio" and row["SUPRIMIDA_INE"] != "0")
        ):
            raise ValueError(f"registro municipal inconsistente para {ine}")
        if kind == "Capital de municipio":
            if ine in capitals:
                raise ValueError(f"capital duplicada para {ine}")
            capitals[ine] = code if row["SUPRIMIDA_INE"] == "0" else None
        else:
            name, province = row["NOMBRE"].strip(), row["PROVINCIA"].strip()
            if not name or not province or ine in towns or code[5:] != "000000":
                raise ValueError(f"municipio incompleto o repetido para {ine}")
            point = coordinates(row["LATITUD_ETRS89_REGCAN95"], row["LONGITUD_ETRS89_REGCAN95"])
            towns[ine] = (name, province, point)
    if (
        len(towns) != 8132
        or towns.keys() != capitals.keys()
        or {k[:2] for k in towns} != {f"{i:02}" for i in range(1, 53)}
    ):
        raise ValueError("el conjunto de municipios ha cambiado. Contrasta los códigos con el INE")
    return towns, capitals


def points(payload: bytes) -> dict:
    response = json.loads(payload)
    features = response["features"]
    if len(features) != response["numberMatched"] or len(features) < 8000:
        raise ValueError("descarga incompleta de núcleos del IGN")
    found = defaultdict(list)
    for feature in features:
        row = feature["properties"]
        code = row["codine"]
        if not re.fullmatch("[0-9]{11}", code) or not re.fullmatch("[01]{3}1[01]{2}", row["capital"]):
            raise ValueError("código de capital incorrecto en IGR-PO")
        found[code].append(coordinates(row["latitud"], row["longitud"]))
    # Una discrepancia o un duplicado mantiene el punto del NGMEP.
    return {code: values[0] for code, values in found.items() if len(values) == 1}


def build(entities: bytes, nuclei: bytes) -> bytes:
    towns, capitals = municipalities(entities)
    locations = points(nuclei)
    buf = io.StringIO(newline="")
    buf.write("# " + ATTRIBUTION + "\n")
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(["ine", "nombre", "provincia", "lat", "lng", "origen"])
    precise = 0
    for ine, (name, province, point) in sorted(towns.items()):
        code = capitals[ine]
        origin = "NGMEP"
        if code in locations:
            point = locations[code]
            origin = "IGR-PO"
            precise += 1
        writer.writerow([ine, name, province, *point, origin])
    if precise < 8000:
        raise ValueError("el cruce de capitales con IGR-PO requiere revisión")
    return buf.getvalue().encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entidades", type=Path, help="copia local de ENTIDADES.2025.csv")
    parser.add_argument("--nucleos", type=Path, help="respuesta JSON de la API del IGN")
    parser.add_argument("--salida", type=Path, default=OUTPUT)
    args = parser.parse_args()
    entities = read(args.entidades, ENTIDADES)
    if hashlib.sha256(entities).hexdigest() != SHA256:
        parser.error("la huella del NGMEP ha cambiado. Revisa la edición antes de regenerar")
    result = build(entities, read(args.nucleos, NUCLEOS))
    args.salida.parent.mkdir(exist_ok=True, parents=True)
    with NamedTemporaryFile(dir=args.salida.parent, delete_on_close=False) as tmp:
        tmp.write(result)
        tmp.close()
        Path(tmp.name).chmod(0o644)
        Path(tmp.name).replace(args.salida)
    print(f"{args.salida} · SHA-256 {hashlib.sha256(result).hexdigest()}")


if __name__ == "__main__":
    main()
