# Dashboard de conflictos sociales

Dashboard web de los conflictos sociales registrados cada mes por la **Defensoría del Pueblo del Perú** (enero 2019 – enero 2026), adaptado a móvil, tablet y PC.

**Ver en línea:** https://ulisesrodas.github.io/conflictos_sociales/ (cuando GitHub Pages esté activado; ver abajo).

## Qué muestra

- **Indicadores del mes:** conflictos registrados (activos + latentes), activos, latentes, casos en diálogo y casos con al menos un hecho de violencia, con su variación frente al mes anterior y frente al mismo mes del año previo.
- **Evolución mensual** por estado. Toca una columna para ver ese mes.
- **Mapa y ranking por departamento.** Toca un departamento para filtrar.
- **Distribuciones** por tipo, actividad (socioambientales), fase, nivel de gobierno competente, mecanismo de diálogo y presencia de la Defensoría.
- **Tabla de casos** con buscador, orden por columnas y descarga en CSV. Al tocar un caso se abre su ficha, con su historia mes a mes.
- **Filtros** por mes, departamento, tipo, actividad y estado. Quedan guardados en la URL, así que se puede compartir un enlace a una vista filtrada.

## Fuente y método

La Defensoría publica en <https://www.defensoria.gob.pe/mapas-de-conflictos-sociales/> un mapa de Google My Maps por cada Reporte Mensual de Conflictos Sociales. El script `scripts/actualizar_datos.py` hace lo siguiente:

1. Lee esa página y obtiene los mapas.
2. Descarga cada mapa en formato KML.
3. Normaliza los campos y los une en una sola tabla.

Detalles:

- **Conflictos registrados** = activos + latentes, como en las cifras oficiales.
- **Abril y agosto 2019 no están disponibles.** La página enlaza dos veces el mapa de marzo 2019 y no publica el de agosto 2019.
- **Estado deducido en 7 mapas.** Los mapas de enero, febrero, marzo, mayo y junio de 2019, y de marzo y junio de 2020, no traen el campo «Estado»; se deduce del color del ícono. Con eso, los conteos coinciden con las cifras oficiales.
- **Control de calidad contra las cifras oficiales.** 79 mapas traen la cifra oficial del mes y en 76 de ellos los activos y latentes coinciden exactamente. El script lista las diferencias en cada corrida.

## Archivos

| Archivo | Contenido |
|---|---|
| `index.html`, `assets/` | El dashboard: HTML, CSS y JavaScript sin dependencias externas. |
| `data/conflictos.csv` | Una fila por caso y mes, con todos los campos y estados. |
| `data/resumen_oficial.csv` | Cifras oficiales de cada mes (total, activos, latentes, en diálogo). |
| `data/fuentes.csv` | Enlace al mapa y al PDF del reporte de cada mes. |
| `data/dashboard.json` | Versión compacta de los datos que lee la página. |
| `data/peru_departamentos.geojson` | Límites departamentales ([juaneladio/peru-geojson](https://github.com/juaneladio/peru-geojson), licencia MPL-2.0). |
| `scripts/actualizar_datos.py` | Descarga y procesa los datos (solo Python estándar, 3.9+). |

## Actualizar los datos

Cuando la Defensoría publique un nuevo mes:

```bash
python scripts/actualizar_datos.py
```

Luego haz commit y push de la carpeta `data/`. Los KML descargados se guardan en `.cache/` (no se suben al repositorio). Para forzar una descarga completa, usa `--refrescar`.

## Publicar con GitHub Pages

1. En GitHub, entra a **Settings → Pages**.
2. En *Build and deployment*, elige *Source*: **Deploy from a branch**.
3. Elige la rama **main** y la carpeta **/ (root)**, y pulsa **Save**.
4. En uno o dos minutos el dashboard queda en https://ulisesrodas.github.io/conflictos_sociales/.

## Ver en local

Abre una terminal en la carpeta del repositorio y ejecuta:

```bash
python -m http.server 8000
```

Luego abre http://localhost:8000 en el navegador. Abrir `index.html` con doble clic no funciona, porque el navegador bloquea la carga de los datos desde archivos locales.
