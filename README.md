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

## App de Streamlit (análisis)

Además del dashboard estático, `app.py` es una app de Streamlit para análisis más detallado. Usa los mismos datos de la Defensoría, con códigos de ubigeo del INEI e indicadores de referencia:

- **Panorama:** indicadores, evolución mensual, tipo, actividad, fase, nivel de gobierno, diálogo y presencia de la Defensoría.
- **Territorio:** mapa por **departamento o provincia** (ubigeo INEI), en número de casos o **casos por millón de habitantes**. Incluye una tabla con IDH y pobreza, y un gráfico de conflictos frente a pobreza.
- **Dinámica:** fases de los casos activos en el tiempo, porcentaje en diálogo y con violencia, entradas y salidas del registro.
- **Casos:** buscador, descarga en CSV y ficha de cada caso con su historia mes a mes.
- **Datos y método:** control contra las cifras oficiales y enlaces al mapa y al PDF de cada mes.

Para correrla en tu computadora, abre una terminal en la carpeta del repositorio e instala las dependencias:

```bash
pip install -r requirements.txt
```

Luego inicia la app:

```bash
streamlit run app.py
```

Para publicarla gratis en internet:

1. Entra a https://share.streamlit.io con tu cuenta de GitHub.
2. Pulsa **Create app**, elige el repositorio `ulisesrodas/conflictos_sociales`, la rama `main` y el archivo `app.py`.
3. Pulsa **Deploy**.

La app se «duerme» si nadie la usa en varios días; la primera visita después tarda un poco en cargar.

## Fuente y método

La Defensoría publica en <https://www.defensoria.gob.pe/mapas-de-conflictos-sociales/> un mapa de Google My Maps por cada Reporte Mensual de Conflictos Sociales. El script `scripts/actualizar_datos.py` hace lo siguiente:

1. Lee esa página y obtiene los mapas.
2. Descarga cada mapa en formato KML.
3. Normaliza los campos y los une en una sola tabla.

Detalles:

- **Conflictos registrados** = activos + latentes, como en las cifras oficiales.
- **Abril y agosto 2019 no están disponibles.** La página enlaza dos veces el mapa de marzo 2019 y no publica el de agosto 2019.
- **Estado deducido en 7 mapas.** Los mapas de enero, febrero, marzo, mayo y junio de 2019, y de marzo y junio de 2020, no traen el campo «Estado»; se deduce del color del ícono. Con eso, los conteos coinciden con las cifras oficiales.
- **Ubigeo (INEI).** `scripts/ubigeo.py` cruza los nombres de departamento, provincia y distrito con la tabla de [jmcastagnetto/ubigeo-peru-aumentado](https://github.com/jmcastagnetto/ubigeo-peru-aumentado) (MIT). La comparación es sin tildes y con variantes conocidas («Prov. Const. del Callao», «El Santa», «Cercado de Lima»…). Si el distrito no está en la provincia escrita pero es único en el departamento, se usa ese distrito y su provincia real: la fuente a veces se equivoca, por ejemplo Yurimaguas figura en la provincia «Loreto». Resultado: 99,7 % de las filas tienen departamento, 99,98 % de las provincias escritas y 99,8 % de los distritos escritos tienen código. Si el texto no identifica un solo lugar, ese nivel queda vacío; nunca se adivina.
- **Control de calidad contra las cifras oficiales.** 79 mapas traen la cifra oficial del mes y en 76 de ellos los activos y latentes coinciden exactamente. El script lista las diferencias en cada corrida.

## Archivos

| Archivo | Contenido |
|---|---|
| `index.html`, `assets/` | El dashboard: HTML, CSS y JavaScript sin dependencias externas. |
| `data/conflictos.csv` | Una fila por caso y mes, con todos los campos y estados, y ubigeo de departamento, provincia y distrito. |
| `data/resumen_oficial.csv` | Cifras oficiales de cada mes (total, activos, latentes, en diálogo). |
| `data/fuentes.csv` | Enlace al mapa y al PDF del reporte de cada mes. |
| `data/dashboard.js` | Versión compacta de los datos que lee la página (en `.js` para que funcione también sin servidor). |
| `data/referencias/` | Tablas de ubigeo INEI/RENIEC con población, IDH y pobreza ([jmcastagnetto/ubigeo-peru-aumentado](https://github.com/jmcastagnetto/ubigeo-peru-aumentado), MIT). |
| `data/peru_provincias.geojson` | Límites provinciales con ubigeo ([juaneladio/peru-geojson](https://github.com/juaneladio/peru-geojson), MPL-2.0). Putumayo (2014) no tiene polígono. |
| `app.py`, `requirements.txt`, `.streamlit/` | App de Streamlit. |
| `scripts/ubigeo.py` | Asigna códigos de ubigeo INEI a cada caso. |
| `data/peru_departamentos.geojson` / `.js` | Límites departamentales ([juaneladio/peru-geojson](https://github.com/juaneladio/peru-geojson), licencia MPL-2.0). |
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

Abre `index.html` con doble clic: funciona sin servidor ni conexión a internet. Después de actualizar los datos, recarga la página.
