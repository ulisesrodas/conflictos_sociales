#!/usr/bin/env python3
"""
Actualiza los datos del dashboard de conflictos sociales.

Fuente: Defensoría del Pueblo del Perú, "Mapas de Conflictos Sociales"
https://www.defensoria.gob.pe/mapas-de-conflictos-sociales/

La página incrusta un mapa de Google My Maps por cada Reporte Mensual de
Conflictos Sociales. Cada mapa se puede exportar como KML; este script:

1. Lee la página de la Defensoría y extrae los identificadores de los mapas.
2. Descarga el KML de cada mapa (guarda una copia en .cache/kml/).
3. Toma la capa principal de cada mapa (todos los casos del mes), normaliza
   los campos y los une en una sola tabla.
4. Escribe:
   - data/conflictos.csv       una fila por caso y mes (todos los estados),
                               con códigos de ubigeo INEI (ver scripts/ubigeo.py)
   - data/resumen_oficial.csv  cifras que la Defensoría publica en cada mapa
   - data/fuentes.csv          mapa de origen de cada mes
   - data/dashboard.js         versión compacta que lee la página web
                               (un .js y no un .json para que la página
                               funcione también abriendo index.html con doble clic)

Solo usa la biblioteca estándar de Python (3.9+).

Uso:
    python scripts/actualizar_datos.py              # usa la caché si existe
    python scripts/actualizar_datos.py --refrescar  # vuelve a descargar todo
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import re
import sys
import time
import unicodedata
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import ubigeo  # scripts/ubigeo.py

PAGINA = "https://www.defensoria.gob.pe/mapas-de-conflictos-sociales/"
KML_URL = "https://www.google.com/maps/d/kml?mid={mid}&forcekml=1"
NS = {"k": "http://www.opengis.net/kml/2.2"}
PREFIJO_JS = "// Generado por scripts/actualizar_datos.py — no editar a mano\nwindow.DATOS_CONFLICTOS = "
UA = "Mozilla/5.0 (compatible; dashboard-conflictos-sociales/1.0)"

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
CACHE = RAIZ / ".cache" / "kml"

MESES = {
    "enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
    "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
    "noviembre": 11, "diciembre": 12,
}

# Variantes de escritura -> nombre normalizado
DEPARTAMENTOS = {
    "ancash": "Áncash", "apurimac": "Apurímac", "huanvavelica": "Huancavelica",
    "tumbes": "Tumbes", "la libertad": "La Libertad", "lima provincias": "Lima Provincias",
    "lima metropolitana": "Lima Metropolitana", "lima y callao": "Lima Metropolitana",
    "huanuco": "Huánuco", "junin": "Junín", "san martin": "San Martín",
}
MULTI = {"multiregion", "multirregion", "multirregional", "multiregional"}

# Los 7 mapas más antiguos no traen el campo "Estado"; se deduce del color del
# ícono (la Defensoría usa naranja = activo, azul/verde oscuro = latente).
# Con esta regla los conteos coinciden con las cifras oficiales de cada mes.
COLOR_ESTADO = {
    "E65100": "Activo", "F57C00": "Activo", "FF5252": "Activo",
    "0288D1": "Latente", "0097A7": "Latente", "558B2F": "Latente",
    "7CB342": "Resuelto", "BDBDBD": "Retirado", "757575": "Retirado",
}

COLUMNAS = [
    "periodo", "anio", "mes", "caso_id", "caso", "estado", "estado_inferido",
    "tipo", "actividad", "alcance", "departamento", "provincia", "distrito",
    "ubigeo_dpto", "ubigeo_prov", "ubigeo_dist",
    "localidad", "otros_lugares", "empresa", "fase", "momento_dialogo",
    "mecanismo_dialogo", "participacion_dp", "hecho_violencia",
    "dialogo_tras_violencia", "presencia_dp", "competencia", "direccion",
]

# Campos que viajan al dashboard (codificados como índices de diccionario)
CAMPOS_WEB = [
    "caso_id", "caso", "estado", "tipo", "actividad", "alcance", "departamento",
    "provincia", "distrito", "empresa", "fase", "momento_dialogo",
    "mecanismo_dialogo", "participacion_dp", "hecho_violencia",
    "dialogo_tras_violencia", "presencia_dp", "competencia",
]


def descargar(url: str, intentos: int = 4) -> bytes:
    for i in range(intentos):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            if i == intentos - 1:
                raise
            espera = 2 ** (i + 1)
            print(f"  reintento en {espera}s ({e})", file=sys.stderr)
            time.sleep(espera)
    raise RuntimeError("inalcanzable")


def ids_de_mapas(pagina_html: str) -> list[str]:
    mids = re.findall(r"google\.com/maps/d/(?:u/\d+/)?(?:embed|viewer)\?mid=([A-Za-z0-9_-]+)", pagina_html)
    vistos, salida = set(), []
    for m in mids:
        if m not in vistos:
            vistos.add(m)
            salida.append(m)
    return salida


def limpiar(v: str | None) -> str:
    if v is None:
        return ""
    v = html.unescape(v).replace("\xa0", " ")
    v = re.sub(r"\s*\n\s*", " / ", v.strip())
    return re.sub(r"\s{2,}", " ", v)


def sin_tildes(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def clave_caso(nombre: str) -> str:
    s = sin_tildes(nombre.lower())
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return re.sub(r"\s+", "-", s.strip())


def capitalizar(v: str) -> str:
    return v[:1].upper() + v[1:] if v else v


def normalizar_dpto(dpto: str, provincia: str) -> str:
    k = sin_tildes(dpto.lower()).strip()
    if k in MULTI or k == "nacional" or not k:
        return ""
    if k == "lima":
        return "Lima Metropolitana" if sin_tildes(provincia.lower()) == "lima" else "Lima Provincias"
    if k in DEPARTAMENTOS:
        return DEPARTAMENTOS[k]
    return dpto.strip().title() if dpto.isupper() else dpto.strip()


def alcance(dpto: str, multi: str) -> str:
    a, b = sin_tildes(dpto.lower()), sin_tildes(multi.lower())
    if a == "nacional" or b == "nacional":
        return "Nacional"
    if a in MULTI or b in MULTI:
        return "Multirregional"
    return "Regional"


def periodo_desde_nombre(nombre: str) -> tuple[int, int]:
    m = re.search(r"(enero|febrero|marzo|abril|mayo|junio|julio|agosto|se?ptiembre|setiembre|octubre|noviembre|diciembre)\s+(\d{4})",
                  sin_tildes(nombre.lower()))
    if not m:
        raise ValueError(f"No se reconoce el mes en: {nombre!r}")
    return int(m.group(2)), MESES[m.group(1)]


def resumen_oficial(desc: str) -> dict:
    d = sin_tildes(html.unescape(desc or "").lower())
    out = {}
    m = re.search(r"da cuenta de (\d+) conflictos sociales: (\d+) activos y (\d+) latentes", d)
    if m:
        out = {"total": int(m.group(1)), "activos": int(m.group(2)), "latentes": int(m.group(3))}
    m = re.search(r"proceso de dialogo: (\d+)", d)
    if m:
        out["en_dialogo"] = int(m.group(1))
    m = re.search(r"https?://\S+?\.pdf", html.unescape(desc or ""), flags=re.I)
    if m:
        out["reporte_pdf"] = m.group(0)
    return out


def procesar_kml(contenido: bytes, mid: str) -> tuple[dict, list[dict]]:
    raiz = ET.fromstring(contenido)
    nombre = limpiar(raiz.findtext("k:Document/k:name", namespaces=NS))
    anio, mes = periodo_desde_nombre(nombre)
    periodo = f"{anio}-{mes:02d}"
    carpetas = raiz.findall(".//k:Folder", NS)
    # La primera capa contiene todos los casos del mes (las demás son
    # subconjuntos: ACTIVOS, SOCIOAMBIENTALES o copias).
    capa = carpetas[0] if carpetas else raiz
    filas = []
    for p in capa.findall("k:Placemark", NS):
        d = {x.get("name"): limpiar(x.findtext("k:value", namespaces=NS))
             for x in p.findall(".//k:Data", NS)}
        caso = d.get("Denominación del caso") or limpiar(p.findtext("k:name", namespaces=NS))
        estado, inferido = d.get("Estado", ""), ""
        if "Estado" not in d:
            color = re.search(r"icon-\d+-([0-9A-Fa-f]{6})", p.findtext("k:styleUrl", namespaces=NS) or "")
            estado = COLOR_ESTADO.get(color.group(1).upper(), "") if color else ""
            inferido = "sí"
        provincia = d.get("Provincia", "")
        presencia = d.get("Presencia de la Defensoria del Pueblo", "")
        if presencia.lower() == "solo monitoreo":
            presencia = "Solo monitoreo"
        filas.append({
            "periodo": periodo, "anio": anio, "mes": mes,
            "caso_id": clave_caso(caso), "caso": caso,
            "estado": capitalizar(estado), "estado_inferido": inferido,
            "tipo": capitalizar(d.get("Tipo", "")),
            "actividad": d.get("Actividad", ""),
            "alcance": alcance(d.get("Dpto.", ""), d.get("Multiregión o nacional", "")),
            "departamento": normalizar_dpto(d.get("Dpto.", ""), provincia),
            "provincia": provincia, "distrito": d.get("Distrito", ""),
            "localidad": d.get("Localidad", ""),
            "otros_lugares": d.get("Otros lugares involucrados", ""),
            "empresa": d.get("Empresa involucrada", ""),
            "fase": d.get("Fases (casos activos)", d.get("Fases activos", "")),
            "momento_dialogo": d.get("Momento del diálogo", ""),
            "mecanismo_dialogo": d.get("Mecanismo del diálogo", ""),
            "participacion_dp": d.get("Participación de la DP en el espacio de diálogo", ""),
            "hecho_violencia": d.get("Al menos tuvieron un hecho de violencia", ""),
            "dialogo_tras_violencia": d.get("Diálogo después de hecho de violencia (crisis)", ""),
            "presencia_dp": presencia,
            "competencia": d.get("Principal competencias por nivel de gobierno", ""),
            "direccion": limpiar(p.findtext("k:address", namespaces=NS)),
        })
    info = {"periodo": periodo, "anio": anio, "mes": mes, "titulo": nombre, "mid": mid,
            "url": f"https://www.google.com/maps/d/viewer?mid={mid}", "casos_en_mapa": len(filas),
            **resumen_oficial(raiz.findtext("k:Document/k:description", namespaces=NS) or "")}
    return info, filas


def obtener_kml(mid: str, refrescar: bool) -> bytes:
    ruta = CACHE / f"{mid}.kml"
    if ruta.exists() and ruta.stat().st_size > 0 and not refrescar:
        return ruta.read_bytes()
    contenido = descargar(KML_URL.format(mid=mid))
    ruta.write_bytes(contenido)
    return contenido


def compactar(filas: list[dict], fuentes: list[dict]) -> dict:
    """Codifica cada campo de texto como índice de un diccionario."""
    dicc = {c: [] for c in CAMPOS_WEB}
    idx = {c: {} for c in CAMPOS_WEB}
    periodos = [f["periodo"] for f in fuentes]
    pos_periodo = {p: i for i, p in enumerate(periodos)}
    registros = []
    for f in filas:
        reg = [pos_periodo[f["periodo"]]]
        for c in CAMPOS_WEB:
            v = f[c]
            if v not in idx[c]:
                idx[c][v] = len(dicc[c])
                dicc[c].append(v)
            reg.append(idx[c][v])
        registros.append(reg)
    return {
        "generado": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "fuente": PAGINA,
        "periodos": periodos,
        "oficial": {f["periodo"]: {k: f.get(k) for k in ("total", "activos", "latentes", "en_dialogo") if f.get(k) is not None}
                    for f in fuentes},
        "mapas": {f["periodo"]: f["url"] for f in fuentes},
        "reportes": {f["periodo"]: f["reporte_pdf"] for f in fuentes if f.get("reporte_pdf")},
        "campos": ["periodo"] + CAMPOS_WEB,
        "valores": dicc,
        "filas": registros,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refrescar", action="store_true", help="volver a descargar todos los KML")
    args = ap.parse_args()

    CACHE.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)

    print(f"Leyendo {PAGINA}")
    mids = ids_de_mapas(descargar(PAGINA).decode("utf-8", "replace"))
    if not mids:
        print("No se encontraron mapas en la página. ¿Cambió su estructura?", file=sys.stderr)
        return 1
    print(f"{len(mids)} mapas encontrados; descargando KML…")

    with ThreadPoolExecutor(max_workers=6) as ex:
        contenidos = list(ex.map(lambda m: obtener_kml(m, args.refrescar), mids))

    fuentes, filas = [], []
    for mid, contenido in zip(mids, contenidos):
        info, fs = procesar_kml(contenido, mid)
        # Si la página repitiera un mes, se conserva el primer mapa
        if any(f["periodo"] == info["periodo"] for f in fuentes):
            print(f"Aviso: {info['periodo']} aparece dos veces; se omite el mapa {mid}.", file=sys.stderr)
            continue
        fuentes.append(info)
        filas.extend(fs)

    # Algunos casos distintos comparten nombre en un mismo mes (p. ej. dos
    # "Contaminación del río Coralaque" en distritos diferentes). Para que su
    # historia no se mezcle, a esos nombres se les añade el distrito al id.
    repetidos = {k[1] for k, n in Counter((f["periodo"], f["caso_id"]) for f in filas).items() if n > 1}
    for f in filas:
        if f["caso_id"] in repetidos:
            f["caso_id"] = f"{f['caso_id']}--{clave_caso(f['distrito'] or f['provincia'] or 'sd')}"

    # Códigos de ubigeo (INEI) a partir de los nombres
    r = ubigeo.asignar(filas)
    print(f"Ubigeo: departamento {r['dpto']}/{r['filas']} filas · provincia {r['prov']}/{r['prov_con_texto']} "
          f"con provincia escrita · distrito {r['dist']}/{r['dist_con_texto']} con distrito escrito.")

    fuentes.sort(key=lambda f: f["periodo"])
    filas.sort(key=lambda f: (f["periodo"], f["departamento"], f["caso"]))

    with open(DATA / "conflictos.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNAS)
        w.writeheader()
        w.writerows(filas)

    with open(DATA / "resumen_oficial.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["periodo", "total", "activos", "latentes", "en_dialogo", "casos_en_mapa"])
        for f in fuentes:
            w.writerow([f["periodo"], f.get("total", ""), f.get("activos", ""), f.get("latentes", ""),
                        f.get("en_dialogo", ""), f["casos_en_mapa"]])

    with open(DATA / "fuentes.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["periodo", "titulo", "mapa", "reporte_pdf"])
        for f in fuentes:
            w.writerow([f["periodo"], f["titulo"], f["url"], f.get("reporte_pdf", "")])

    # dashboard.js solo se reescribe si los datos cambiaron (así la fecha
    # "generado" indica la última vez que hubo datos nuevos)
    nuevo = compactar(filas, fuentes)
    ruta_js = DATA / "dashboard.js"
    try:
        texto = ruta_js.read_text(encoding="utf-8")
        viejo = json.loads(texto[texto.index("{"):texto.rindex("}") + 1])
    except (OSError, ValueError):
        viejo = {}
    if {k: v for k, v in viejo.items() if k != "generado"} != {k: v for k, v in nuevo.items() if k != "generado"}:
        ruta_js.write_text(PREFIJO_JS + json.dumps(nuevo, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
        print("dashboard.js actualizado.")
    else:
        print("Sin cambios en los datos.")

    # Control: casos activos + latentes vs. cifras oficiales
    dif = []
    for f in fuentes:
        if "activos" in f:
            act = sum(1 for r in filas if r["periodo"] == f["periodo"] and r["estado"] == "Activo")
            lat = sum(1 for r in filas if r["periodo"] == f["periodo"] and r["estado"] == "Latente")
            if (act, lat) != (f["activos"], f["latentes"]):
                dif.append(f"{f['periodo']}: mapa {act}+{lat}, oficial {f['activos']}+{f['latentes']}")
    print(f"Listo: {len(filas)} registros, {len(fuentes)} meses "
          f"({fuentes[0]['periodo']} a {fuentes[-1]['periodo']}).")
    if dif:
        print("Meses donde el mapa no coincide con la cifra oficial:\n  " + "\n  ".join(dif))
    return 0


if __name__ == "__main__":
    sys.exit(main())
