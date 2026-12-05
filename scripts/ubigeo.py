"""
Asigna códigos de UBIGEO (INEI) a los casos de conflictos sociales.

La Defensoría registra departamento, provincia y distrito como texto. Este
módulo los cruza con la tabla de ubigeo de data/referencias/ (fuente:
https://github.com/jmcastagnetto/ubigeo-peru-aumentado, licencia MIT):

- ubigeo_dpto  (2 dígitos), ubigeo_prov (4) y ubigeo_dist (6), códigos INEI.
- Se compara sin tildes ni mayúsculas y se corrigen variantes conocidas.
- Si el distrito no está en la provincia escrita pero su nombre es único en
  el departamento, se usa ese distrito y su provincia (la fuente a veces
  anota la provincia equivocada: Yurimaguas figura en «Loreto», no en
  Alto Amazonas).
- Si el texto no identifica un único lugar (p. ej. «Chicche y Chongos Alto»,
  una lista de distritos o una provincia que no pertenece al departamento),
  el código de ese nivel queda vacío: nunca se adivina.
"""

from __future__ import annotations

import csv
import difflib
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

REF = Path(__file__).resolve().parent.parent / "data" / "referencias"

# Variantes de escritura en los mapas de la Defensoría -> nombre INEI
ALIAS_DPTO = {"LIMA METROPOLITANA": "LIMA", "LIMA PROVINCIAS": "LIMA", "LIMA Y CALLAO": "LIMA"}
ALIAS_PROV = {"PROV CONST DEL CALLAO": "CALLAO", "PROVINCIA CONSTITUCIONAL DEL CALLAO": "CALLAO",
              "EL SANTA": "SANTA", "LIMA METROPOLITANA": "LIMA"}
ALIAS_DIST = {"CERCADO DE LIMA": "LIMA", "LIMA CERCADO": "LIMA", "BANOS DEL INCA": "LOS BANOS DEL INCA",
              "SALAS GUADALUPE": "SALAS", "SURCO": "SANTIAGO DE SURCO"}


def norm(s: str | None) -> str:
    s = "".join(c for c in unicodedata.normalize("NFD", s or "") if unicodedata.category(c) != "Mn").upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", s)).strip()


def _es_lista(s: str) -> bool:
    """Texto con varios lugares: «Livitaca / Chamaca», «Pachacamac y Lurín»."""
    return "/" in s or "," in s or re.search(r"\s(y|e)\s", s, flags=re.I) is not None


class Ubigeo:
    def __init__(self, ref: Path = REF):
        self.dptos: dict[str, str] = {}
        self.provs: dict[tuple[str, str], str] = {}
        self.provs_por_nombre: dict[str, list[str]] = defaultdict(list)
        self.dists: dict[str, list[dict]] = defaultdict(list)  # por departamento
        with open(ref / "ubigeo_departamento.csv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                self.dptos[norm(r["departamento"])] = r["inei"][:2]
        with open(ref / "ubigeo_provincia.csv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                self.provs[(norm(r["departamento"]), norm(r["provincia"]))] = r["inei"][:4]
                self.provs_por_nombre[norm(r["provincia"])].append(r["inei"][:4])
        with open(ref / "ubigeo_distrito.csv", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                self.dists[r["inei"][:2]].append({"cod": r["inei"], "prov": r["inei"][:4], "nombre": norm(r["distrito"])})
        self._cache: dict[tuple[str, str, str], tuple[str, str, str]] = {}

    def codigos(self, departamento: str, provincia: str, distrito: str) -> tuple[str, str, str]:
        clave = (departamento, provincia, distrito)
        if clave not in self._cache:
            self._cache[clave] = self._codigos(*clave)
        return self._cache[clave]

    def _codigos(self, departamento: str, provincia: str, distrito: str) -> tuple[str, str, str]:
        d = norm(departamento)
        d = ALIAS_DPTO.get(d, d)
        cd = self.dptos.get(d, "")

        # Provincia
        cp = ""
        p = norm(provincia)
        p = ALIAS_PROV.get(p, p)
        if p and not _es_lista(provincia):
            if cd:
                cp = self.provs.get((d, p), "")
                if not cp:  # pequeñas diferencias de escritura dentro del departamento
                    nombres = {k[1]: v for k, v in self.provs.items() if k[0] == d}
                    m = difflib.get_close_matches(p, nombres, n=2, cutoff=0.88)
                    cp = nombres[m[0]] if len(m) == 1 else ""
            elif len(self.provs_por_nombre.get(p, [])) == 1:  # caso multirregional sin departamento
                cp = self.provs_por_nombre[p][0]
                cd = cp[:2]
        if not cp and cd == "15" and norm(departamento) == "LIMA METROPOLITANA":
            cp = "1501"
        if not cp and cd == "07":  # Callao es departamento y provincia a la vez
            cp = "0701"

        # Distrito
        cdi = ""
        di = norm(distrito)
        di = ALIAS_DIST.get(di, di)
        if di and cd and not _es_lista(distrito):
            cands = [x for x in self.dists[cd] if (not cp or x["prov"] == cp)]
            exactos = [x for x in cands if x["nombre"] == di]
            if len(exactos) == 1:
                cdi = exactos[0]["cod"]
            elif not exactos:
                m = difflib.get_close_matches(di, [x["nombre"] for x in cands], n=2, cutoff=0.88)
                if len(m) == 1:
                    cdi = next(x["cod"] for x in cands if x["nombre"] == m[0])
            if not cdi and cp:
                # A veces la provincia escrita no es la del distrito (p. ej. Yurimaguas
                # anotado en la provincia «Loreto»). Si el nombre del distrito es único
                # en el departamento, se toma ese distrito y su provincia real.
                en_dpto = [x for x in self.dists[cd] if x["nombre"] == di]
                if len(en_dpto) == 1:
                    cdi = en_dpto[0]["cod"]
            if cdi:
                cp = cdi[:4]
        return cd, cp, cdi


def asignar(filas: list[dict]) -> dict:
    """Añade ubigeo_dpto, ubigeo_prov y ubigeo_dist a cada fila. Devuelve un resumen."""
    u = Ubigeo()
    n = {"filas": len(filas), "dpto": 0, "prov_con_texto": 0, "prov": 0, "dist_con_texto": 0, "dist": 0}
    for f in filas:
        cd, cp, cdi = u.codigos(f["departamento"], f["provincia"], f["distrito"])
        f["ubigeo_dpto"], f["ubigeo_prov"], f["ubigeo_dist"] = cd, cp, cdi
        n["dpto"] += bool(cd)
        n["prov_con_texto"] += bool(f["provincia"])
        n["prov"] += bool(cp and f["provincia"])
        n["dist_con_texto"] += bool(f["distrito"])
        n["dist"] += bool(cdi)
    return n
