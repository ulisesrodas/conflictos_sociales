"""
Conflictos sociales en el Perú — app de Streamlit

Datos: mapas mensuales de la Defensoría del Pueblo, procesados por
scripts/actualizar_datos.py (data/conflictos.csv), con códigos de ubigeo INEI
e indicadores de referencia (data/referencias/).

Ejecutar:  streamlit run app.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly.colors as pcolors
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

DATA = Path(__file__).resolve().parent / "data"

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "setiembre", "octubre", "noviembre", "diciembre"]
GRUPOS = ["Activo", "Latente", "Otros"]
GRUPO_NOMBRE = {"Activo": "Activos", "Latente": "Latentes", "Otros": "Retirados, resueltos u otros"}
COLOR = {"Activos": "#f47230", "Latentes": "#257de0", "Retirados, resueltos u otros": "#00b894"}
FASES = ["Fase temprana", "Escalamiento", "Crisis", "Desescalamiento", "Diálogo"]
COLOR_FASE = {"Fase temprana": "#00b894", "Escalamiento": "#f2a600", "Crisis": "#ec4647",
              "Desescalamiento": "#6a4ce2", "Diálogo": "#257de0", "Sin fase registrada": "#c2c2c2"}
ESTADOS = {"Activos y latentes": ("Activo", "Latente"), "Solo activos": ("Activo",),
           "Solo latentes": ("Latente",), "Todos (incluye retirados y resueltos)": None}
LIMA = "Lima (Metropolitana y Provincias)"


def titulo(s: str) -> str:
    """«DATEM DEL MARAÑON» -> «Datem del Marañon»."""
    menores = {"de", "del", "la", "las", "los", "y", "el"}
    return " ".join(w if i and w in menores else w.capitalize() for i, w in enumerate(s.lower().split()))


def mes_largo(p: str) -> str:
    y, m = p.split("-")
    return f"{MESES[int(m) - 1]} {y}"


def mes_corto(p: str) -> str:
    y, m = p.split("-")
    return f"{MESES[int(m) - 1][:3]} {y}"


# set_page_config debe ser la primera instrucción de Streamlit
st.set_page_config(page_title="Conflictos sociales en el Perú", page_icon="📊", layout="wide")

# ---------------------------------------------------------------- datos
@st.cache_data(show_spinner="Cargando datos…")
def cargar():
    df = pd.read_csv(DATA / "conflictos.csv", dtype=str, keep_default_na=False)
    df["grupo"] = df["estado"].where(df["estado"].isin(["Activo", "Latente"]), "Otros")
    df["grupo_nombre"] = df["grupo"].map(GRUPO_NOMBRE)
    df["fecha"] = pd.to_datetime(df["periodo"] + "-01")
    df["departamento"] = df["departamento"].replace("", "Nacional (sin departamento)")

    oficial = pd.read_csv(DATA / "resumen_oficial.csv", dtype={"periodo": str})
    fuentes = pd.read_csv(DATA / "fuentes.csv", dtype=str, keep_default_na=False)

    ref_dep = pd.read_csv(DATA / "referencias" / "ubigeo_departamento.csv", dtype={"inei": str})
    ref_dep["ubigeo"] = ref_dep["inei"].str[:2]
    ref_dep["poblacion"] = (ref_dep["pob_densidad_2020"] * ref_dep["superficie"]).round()
    ref_prov = pd.read_csv(DATA / "referencias" / "ubigeo_provincia.csv", dtype={"inei": str})
    ref_prov["ubigeo"] = ref_prov["inei"].str[:4]
    ref_prov["poblacion"] = (ref_prov["pob_densidad_2020"] * ref_prov["superficie"]).round()

    geo_dep = json.loads((DATA / "peru_departamentos.geojson").read_text(encoding="utf-8"))
    geo_prov = json.loads((DATA / "peru_provincias.geojson").read_text(encoding="utf-8"))

    # Nombres legibles para cada código
    nom_dep = (df[df["ubigeo_dpto"] != ""].groupby("ubigeo_dpto")["departamento"].agg(lambda s: s.mode().iat[0]).to_dict())
    nom_dep["15"] = LIMA
    nom_prov = {f["properties"]["ubigeo"]: titulo(f["properties"]["nombre"]) for f in geo_prov["features"]}
    nom_prov.update({r.ubigeo: titulo(r.provincia) for r in ref_prov.itertuples()})
    return df, oficial, fuentes, ref_dep, ref_prov, geo_dep, geo_prov, nom_dep, nom_prov


df, oficial, fuentes, ref_dep, ref_prov, geo_dep, geo_prov, nom_dep, nom_prov = cargar()
PERIODOS = sorted(df["periodo"].unique())
TODOS_MESES = pd.date_range(PERIODOS[0] + "-01", PERIODOS[-1] + "-01", freq="MS")

# ---------------------------------------------------------------- página
st.markdown("""
<style>
  .block-container { padding-top: 1.6rem; }
  [data-testid="stMetricValue"] { font-size: 2rem; }
  [data-testid="stMetricLabel"] p { font-size: .9rem; }
</style>""", unsafe_allow_html=True)

# ---------------------------------------------------------------- filtros
with st.sidebar:
    st.header("Filtros")
    mes = st.selectbox("Mes", PERIODOS[::-1], format_func=mes_largo)
    estado_sel = st.radio("Estado", list(ESTADOS), index=0)
    dptos = sorted(df["departamento"].unique(), key=lambda s: (s.startswith("Nacional"), s))
    f_dpto = st.multiselect("Departamento", dptos, placeholder="Todos")
    f_tipo = st.multiselect("Tipo de conflicto", sorted(df["tipo"].unique()), placeholder="Todos")
    f_act = st.multiselect("Actividad", sorted(a for a in df["actividad"].unique() if a), placeholder="Todas")
    f_comp = st.multiselect("Nivel de gobierno competente", sorted(c for c in df["competencia"].unique() if c), placeholder="Todos")
    st.divider()
    st.caption("Fuente: [Defensoría del Pueblo – Mapas de Conflictos Sociales]"
               "(https://www.defensoria.gob.pe/mapas-de-conflictos-sociales/). "
               "Detalles en la pestaña **Datos y método**.")


def filtrar(d: pd.DataFrame, sin: str | None = None, con_estado: bool = True) -> pd.DataFrame:
    """Aplica los filtros de la barra lateral (menos el indicado en `sin`)."""
    m = pd.Series(True, index=d.index)
    if con_estado and ESTADOS[estado_sel]:
        m &= d["estado"].isin(ESTADOS[estado_sel])
    if f_dpto and sin != "dpto":
        m &= d["departamento"].isin(f_dpto)
    if f_tipo and sin != "tipo":
        m &= d["tipo"].isin(f_tipo)
    if f_act and sin != "act":
        m &= d["actividad"].isin(f_act)
    if f_comp:
        m &= d["competencia"].isin(f_comp)
    return d[m]


base = filtrar(df, con_estado=False)          # filtros sin estado (para activos/latentes)
sel = filtrar(df)                             # todos los filtros
mes_df = sel[sel["periodo"] == mes]
mes_base = base[base["periodo"] == mes]

idx = PERIODOS.index(mes)
mes_ant = PERIODOS[idx - 1] if idx > 0 else None
hace_anio = f"{int(mes[:4]) - 1}{mes[4:]}"
hace_anio = hace_anio if hace_anio in PERIODOS else None

# ---------------------------------------------------------------- encabezado
st.title("Conflictos sociales en el Perú")
resumen = [mes_largo(mes), estado_sel.lower()]
for etq, v in (("dpto", f_dpto), ("tipo", f_tipo), ("act", f_act), ("comp", f_comp)):
    if v:
        resumen.append(", ".join(v))
st.caption(f"Reportes mensuales de la Defensoría del Pueblo · {mes_largo(PERIODOS[0])} – {mes_largo(PERIODOS[-1])}  \n"
           f"**Mostrando:** {' · '.join(resumen)}")


def conteo(d: pd.DataFrame, p: str | None, estado: str | None = None) -> int | None:
    if p is None:
        return None
    d = d[d["periodo"] == p]
    return int((d["estado"] == estado).sum()) if estado else len(d)


def delta_txt(actual: int, previo: int | None, etiqueta: str) -> str | None:
    if previo is None:
        return None
    return f"{actual - previo:+d} vs {etiqueta}"


etq_ant = mes_corto(mes_ant) if mes_ant else ""
k1, k2, k3, k4, k5 = st.columns([1.3, 1, 1, 1, 1.2])
total = len(mes_df)
titulo_total = {"Activos y latentes": "Conflictos registrados", "Solo activos": "Conflictos activos",
                "Solo latentes": "Conflictos latentes"}.get(estado_sel, "Casos en el mapa (todos)")
k1.metric(titulo_total, f"{total:,}", delta_txt(total, conteo(sel, mes_ant), etq_ant), delta_color="inverse",
          help=f"Hace un año ({mes_corto(hace_anio)}): {conteo(sel, hace_anio)}" if hace_anio else None)
act = conteo(base, mes, "Activo")
lat = conteo(base, mes, "Latente")
k2.metric("Activos", act, delta_txt(act, conteo(base, mes_ant, "Activo"), etq_ant), delta_color="inverse")
k3.metric("Latentes", lat, delta_txt(lat, conteo(base, mes_ant, "Latente"), etq_ant), delta_color="inverse")
dial = int(((mes_base["estado"] == "Activo") & (mes_base["fase"] == "Diálogo")).sum())
k4.metric("En diálogo", dial, f"{dial / act:.0%} de los activos" if act else None, delta_color="off", delta_arrow="off",
          help="Casos activos cuya fase es «Diálogo» (como en la cifra oficial «casos en proceso de diálogo»).")
vio = int((mes_df["hecho_violencia"] == "Sí").sum())
k5.metric("Con al menos un hecho de violencia", vio, f"{vio / total:.0%} de los casos" if total else None,
          delta_color="off", delta_arrow="off", help="Según la Defensoría: el caso registró al menos un hecho de violencia en toda su historia.")


# ---------------------------------------------------------------- utilidades de gráficos
def estilo(fig: go.Figure, alto: int = 360, leyenda: bool = True) -> go.Figure:
    fig.update_layout(height=alto, margin=dict(l=8, r=8, t=36 if leyenda else 8, b=8),
                      legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, title=None),
                      showlegend=leyenda, hoverlabel=dict(namelength=-1), font=dict(size=13))
    fig.update_xaxes(showgrid=False, title=None)
    fig.update_yaxes(gridcolor="rgba(128,128,128,.18)", title=None)
    return fig


def barras(d: pd.DataFrame, campo: str, orden: list[str] | None = None, top: int | None = None,
           vacio: str = "Sin dato", alto_fila: int = 30) -> go.Figure | None:
    """Barras horizontales apiladas por estado."""
    if d.empty:
        return None
    t = d.assign(**{campo: d[campo].replace("", vacio)}).groupby([campo, "grupo_nombre"]).size().reset_index(name="casos")
    tot = t.groupby(campo)["casos"].sum()
    cats = [c for c in orden if c in tot.index] if orden else tot.sort_values(ascending=False).index.tolist()
    if top:
        cats = cats[:top]
    t = t[t[campo].isin(cats)]
    fig = px.bar(t, y=campo, x="casos", color="grupo_nombre", orientation="h", color_discrete_map=COLOR,
                 category_orders={campo: cats, "grupo_nombre": list(COLOR)},
                 labels={"casos": "Casos", campo: "", "grupo_nombre": "Estado"})
    fig.update_traces(marker_line_width=0, hovertemplate="%{y}<br>%{fullData.name}: <b>%{x}</b><extra></extra>")
    fig.update_layout(bargap=0.35)
    # Total al final de cada barra
    fig.add_trace(go.Scatter(x=[tot[c] for c in cats], y=cats, mode="text", text=[f"  {tot[c]}" for c in cats],
                             textposition="middle right", showlegend=False, hoverinfo="skip"))
    estilo(fig, alto=max(160, 60 + alto_fila * len(cats)), leyenda=t["grupo_nombre"].nunique() > 1)
    fig.update_xaxes(range=[0, tot[cats].max() * 1.15], showticklabels=False)
    return fig


def mapa(gm: pd.DataFrame, geo: dict, col: str, titulo: str, etiqueta: str) -> go.Figure:
    """Coroplético dibujado con polígonos de Plotly (sin mapa base ni conexión a internet)."""
    vals = gm.drop_duplicates("ubigeo").set_index("ubigeo")
    vmax = float(max(gm[col].max(), 1))
    fig = go.Figure()
    for f in geo["features"]:
        u = f["properties"]["ubigeo"]
        if u not in vals.index:
            continue
        r = vals.loc[u]
        v = float(r[col])
        color = "#ececec" if v <= 0 else pcolors.sample_colorscale("Purples", [0.18 + 0.82 * v / vmax])[0]
        g = f["geometry"]
        polis = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        xs, ys = [], []
        for poli in polis:
            anillo = poli[0]  # contorno exterior
            xs += [p[0] for p in anillo] + [None]
            ys += [p[1] for p in anillo] + [None]
        texto = (f"<b>{r['nombre']}</b> ({u})<br>Casos: {int(r['casos'])} · activos {int(r['activos'])} · latentes {int(r['latentes'])}"
                 + (f"<br>{etiqueta}: {v:,.1f}" if col != "casos" else ""))
        fig.add_trace(go.Scatter(x=xs, y=ys, fill="toself", fillcolor=color, mode="lines",
                                 line=dict(color="white", width=0.6), hoveron="fills", hoverinfo="text",
                                 text=texto, showlegend=False))
    # Barra de color
    fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", showlegend=False, hoverinfo="skip",
                             marker=dict(colorscale=[[0, pcolors.sample_colorscale("Purples", [0.18])[0]], [1, pcolors.sample_colorscale("Purples", [1.0])[0]]],
                                         cmin=0, cmax=vmax, color=[0], showscale=True,
                                         colorbar=dict(title=titulo, thickness=12, len=0.5, x=0.98))))
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False, scaleanchor="x", scaleratio=1)
    fig.update_layout(height=640, margin=dict(l=0, r=0, t=0, b=0), plot_bgcolor="rgba(0,0,0,0)",
                      paper_bgcolor="rgba(0,0,0,0)", hoverlabel=dict(align="left"))
    return fig


def mostrar(fig: go.Figure | None, vacio: str = "Sin casos con los filtros actuales.", **kw):
    if fig is None:
        st.info(vacio)
    else:
        st.plotly_chart(fig, width="stretch", config={"displaylogo": False, "locale": "es"}, **kw)


# ---------------------------------------------------------------- pestañas
t_pan, t_ter, t_din, t_cas, t_met = st.tabs(["Panorama", "Territorio", "Dinámica", "Casos", "Datos y método"])

# ======== Panorama
with t_pan:
    st.subheader("Evolución mensual")
    serie = sel.groupby(["fecha", "grupo_nombre"]).size().reset_index(name="casos")
    fig = px.bar(serie, x="fecha", y="casos", color="grupo_nombre", color_discrete_map=COLOR,
                 category_orders={"grupo_nombre": list(COLOR)}, labels={"fecha": "", "casos": "Casos"})
    fig.update_traces(marker_line_width=0, hovertemplate="%{x|%b %Y}<br>%{fullData.name}: <b>%{y}</b><extra></extra>")
    fig.add_vrect(x0=pd.Timestamp(mes + "-01") - pd.Timedelta(days=15), x1=pd.Timestamp(mes + "-01") + pd.Timedelta(days=15),
                  fillcolor="rgba(128,128,128,.18)", line_width=0, layer="below")
    fig.update_layout(bargap=0.15, hovermode="x unified")
    fig.update_xaxes(dtick="M12", tickformat="%Y")
    mostrar(estilo(fig, 360))
    st.caption("La franja gris marca el mes seleccionado. Abril y agosto de 2019 no tienen mapa publicado.")

    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Tipo de conflicto")
        mostrar(barras(filtrar(df, sin="tipo").query("periodo == @mes"), "tipo"))
    with c2:
        st.subheader("Actividad (socioambientales)")
        d = filtrar(df, sin="act").query("periodo == @mes and tipo == 'Socioambiental'")
        mostrar(barras(d, "actividad", vacio="Sin especificar"))
    c3, c4 = st.columns(2)
    with c3:
        st.subheader("Fase de los casos activos")
        mostrar(barras(mes_df[mes_df["estado"] == "Activo"], "fase", orden=FASES + ["Sin fase registrada"],
                       vacio="Sin fase registrada"))
    with c4:
        st.subheader("Nivel de gobierno competente")
        mostrar(barras(mes_df, "competencia"))
    c5, c6 = st.columns(2)
    with c5:
        st.subheader("Mecanismo de diálogo")
        mostrar(barras(mes_df[mes_df["mecanismo_dialogo"] != ""], "mecanismo_dialogo"))
    with c6:
        st.subheader("Presencia de la Defensoría")
        mostrar(barras(mes_df, "presencia_dp"))

# ======== Territorio
with t_ter:
    a, b = st.columns([1, 1])
    nivel = a.radio("Nivel", ["Departamento", "Provincia"], horizontal=True)
    medida = b.radio("Medida", ["Número de casos", "Casos por millón de habitantes"], horizontal=True)
    d = filtrar(df, sin="dpto").query("periodo == @mes")
    if f_dpto and nivel == "Provincia":
        d = d[d["departamento"].isin(f_dpto)]
    cod, geo, ref, nombres = (("ubigeo_dpto", geo_dep, ref_dep, nom_dep) if nivel == "Departamento"
                              else ("ubigeo_prov", geo_prov, ref_prov, nom_prov))
    g = d[d[cod] != ""].groupby(cod).agg(casos=("caso", "size"),
                                          activos=("estado", lambda s: (s == "Activo").sum()),
                                          latentes=("estado", lambda s: (s == "Latente").sum())).reset_index()
    g = g.rename(columns={cod: "ubigeo"}).merge(ref[["ubigeo", "poblacion", "idh_2019", "pct_pobreza_total"]], on="ubigeo", how="left")
    g["nombre"] = g["ubigeo"].map(nombres).fillna(g["ubigeo"])
    g["por_millon"] = (g["casos"] / g["poblacion"] * 1e6).round(1)
    col_val = "casos" if medida == "Número de casos" else "por_millon"
    todos = pd.DataFrame({"ubigeo": sorted({f["properties"]["ubigeo"] for f in geo["features"]})})
    gm = todos.merge(g, on="ubigeo", how="left").fillna({"casos": 0, "por_millon": 0, "activos": 0, "latentes": 0})
    gm["nombre"] = gm["ubigeo"].map(nombres).fillna(gm["ubigeo"])
    if f_dpto and nivel == "Provincia":
        cods = set(d["ubigeo_dpto"])
        gm = gm[gm["ubigeo"].str[:2].isin(cods)]

    m1, m2 = st.columns([1.15, 1])
    with m1:
        fig = mapa(gm, geo, col_val, "Casos" if col_val == "casos" else "Por millón", "Casos por millón de habitantes")
        mostrar(fig)
    with m2:
        st.markdown(f"**{nivel}s con casos en {mes_largo(mes)}**")
        tabla = g.sort_values([col_val, "casos"], ascending=False)[
            ["nombre", "ubigeo", "casos", "activos", "latentes", "por_millon", "idh_2019", "pct_pobreza_total"]]
        st.dataframe(tabla, hide_index=True, width="stretch", height=600, column_config={
            "nombre": nivel, "ubigeo": "Ubigeo", "casos": st.column_config.NumberColumn("Casos"),
            "activos": "Activos", "latentes": "Latentes",
            "por_millon": st.column_config.NumberColumn("Por millón hab.", format="%.1f"),
            "idh_2019": st.column_config.NumberColumn("IDH 2019", format="%.3f"),
            "pct_pobreza_total": st.column_config.NumberColumn("Pobreza %", format="%.1f")})
    sin_cod = int((d[cod] == "").sum())
    notas = [f"Ubigeo según INEI. El departamento es el principal del caso; {sin_cod} caso(s) del mes no tienen "
             f"{nivel.lower()} identificable (casos nacionales, multirregionales o con varios lugares) y no aparecen en el mapa."]
    if nivel == "Provincia":
        notas.append("Putumayo (Loreto, creada en 2014) no tiene polígono en el mapa base; sus casos sí están en la tabla.")
    notas.append("Población 2020, IDH 2019 y pobreza: [jmcastagnetto/ubigeo-peru-aumentado](https://github.com/jmcastagnetto/ubigeo-peru-aumentado).")
    st.caption(" ".join(notas))

    if nivel == "Departamento" and len(g) > 3:
        st.subheader("Conflictos y pobreza")
        fig = px.scatter(g, x="pct_pobreza_total", y="por_millon", size="casos", hover_name="nombre", text="nombre",
                         labels={"pct_pobreza_total": "Pobreza total (%)", "por_millon": "Casos por millón de habitantes", "casos": "Casos"},
                         color_discrete_sequence=["#6a4ce2"])
        fig.update_traces(textposition="top center", textfont_size=11, marker_line_width=1, marker_line_color="white")
        estilo(fig, 460, leyenda=False)
        fig.update_xaxes(title="Pobreza total (%)", showgrid=True, gridcolor="rgba(128,128,128,.18)")
        fig.update_yaxes(title="Casos por millón de habitantes")
        mostrar(fig)
        st.caption("Cada punto es un departamento (Lima incluye Metropolitana y Provincias); el tamaño es el número de casos. "
                   "Es una relación descriptiva, no causal.")

# ======== Dinámica
with t_din:
    st.subheader("Fase de los casos activos en el tiempo")
    fa = base[base["estado"] == "Activo"].assign(fase=lambda x: x["fase"].replace("", "Sin fase registrada"))
    fa = fa.groupby(["fecha", "fase"]).size().reset_index(name="casos")
    fa["pct"] = fa["casos"] / fa.groupby("fecha")["casos"].transform("sum")
    fig = px.area(fa, x="fecha", y="pct", color="fase", color_discrete_map=COLOR_FASE,
                  category_orders={"fase": FASES + ["Sin fase registrada"]}, labels={"pct": "", "fecha": ""},
                  custom_data=["casos"])
    fig.update_traces(line_width=0.5, hovertemplate="%{fullData.name}: <b>%{y:.0%}</b> (%{customdata[0]})<extra></extra>")
    fig.update_yaxes(tickformat=".0%", range=[0, 1])
    fig.update_layout(hovermode="x unified")
    mostrar(estilo(fig, 380))
    st.caption("Proporción de casos activos en cada fase. Abril y agosto de 2019 se interpolan visualmente (no hay mapa).")

    c1, c2 = st.columns(2)
    reg = base[base["estado"].isin(["Activo", "Latente"])]
    with c1:
        st.subheader("Casos activos en diálogo")
        x = base[base["estado"] == "Activo"].groupby("fecha").agg(act=("caso", "size"), dia=("fase", lambda s: (s == "Diálogo").sum()))
        x["pct"] = x["dia"] / x["act"]
        fig = px.line(x.reset_index(), x="fecha", y="pct", markers=False, labels={"fecha": "", "pct": ""},
                      color_discrete_sequence=["#257de0"], custom_data=["dia", "act"])
        fig.update_traces(line_width=2, hovertemplate="%{x|%b %Y}: <b>%{y:.0%}</b> (%{customdata[0]} de %{customdata[1]})<extra></extra>")
        fig.update_yaxes(tickformat=".0%", rangemode="tozero")
        mostrar(estilo(fig, 300, leyenda=False))
    with c2:
        st.subheader("Casos con al menos un hecho de violencia")
        x = reg.groupby("fecha").agg(n=("caso", "size"), v=("hecho_violencia", lambda s: (s == "Sí").sum()))
        x["pct"] = x["v"] / x["n"]
        fig = px.line(x.reset_index(), x="fecha", y="pct", labels={"fecha": "", "pct": ""},
                      color_discrete_sequence=["#ec4647"], custom_data=["v", "n"])
        fig.update_traces(line_width=2, hovertemplate="%{x|%b %Y}: <b>%{y:.0%}</b> (%{customdata[0]} de %{customdata[1]})<extra></extra>")
        fig.update_yaxes(tickformat=".0%", rangemode="tozero")
        mostrar(estilo(fig, 300, leyenda=False))
        st.caption("Sobre casos activos y latentes.")

    st.subheader("Entradas y salidas del registro")
    primeros = base.groupby("caso_id")["periodo"].min()
    nuevos = base[(base["periodo"] == base["caso_id"].map(primeros)) & (base["periodo"] != PERIODOS[0])]
    nuevos = nuevos.groupby("fecha").size().rename("Casos nuevos")
    salidas = base[base["grupo"] == "Otros"].groupby("fecha").size().rename("Retirados o resueltos")
    es = pd.concat([nuevos, -salidas], axis=1).reindex(TODOS_MESES).fillna(0).reset_index(names="fecha")
    es = es.melt(id_vars="fecha", var_name="flujo", value_name="casos")
    es = es[es["fecha"].dt.strftime("%Y-%m").isin(PERIODOS[1:])]
    fig = px.bar(es, x="fecha", y="casos", color="flujo", labels={"fecha": "", "casos": ""},
                 color_discrete_map={"Casos nuevos": "#f47230", "Retirados o resueltos": "#00b894"}, custom_data=["flujo"])
    fig.update_traces(marker_line_width=0, hovertemplate="%{x|%b %Y} · %{customdata[0]}: <b>%{y:+}</b><extra></extra>")
    fig.update_layout(barmode="relative", bargap=0.15)
    mostrar(estilo(fig, 320))
    st.caption("Aproximado: un caso «nuevo» es el que aparece por primera vez en los mapas (identificado por su nombre; "
               "si la Defensoría lo renombró, cuenta como nuevo). Las salidas son los casos marcados como retirados, resueltos "
               "o fusionados en el mapa del mes.")

# ======== Casos
with t_cas:
    q = st.text_input("Buscar", placeholder="Nombre del caso, empresa, provincia, distrito…")
    casos = mes_df.copy()
    if q:
        txt = casos[["caso", "empresa", "provincia", "distrito", "localidad", "departamento"]].agg(" ".join, axis=1)
        casos = casos[txt.str.contains(q, case=False, regex=False)]
    hist = df.groupby("caso_id").agg(desde=("periodo", "min"), meses=("estado", lambda s: s.isin(["Activo", "Latente"]).sum()))
    casos = casos.join(hist, on="caso_id")
    cols = ["caso", "estado", "departamento", "provincia", "distrito", "ubigeo_dist", "tipo", "actividad", "fase",
            "hecho_violencia", "empresa", "competencia", "desde", "meses"]
    st.dataframe(casos[cols].sort_values(["departamento", "caso"]), hide_index=True, width="stretch", height=460,
                 column_config={"caso": st.column_config.TextColumn("Caso", width="large"), "ubigeo_dist": "Ubigeo",
                                "estado": "Estado", "departamento": "Departamento", "provincia": "Provincia",
                                "distrito": "Distrito", "tipo": "Tipo", "actividad": "Actividad", "fase": "Fase",
                                "empresa": "Empresa", "competencia": "Gobierno competente",
                                "hecho_violencia": "Violencia", "desde": "En mapas desde",
                                "meses": st.column_config.NumberColumn("Meses registrado")})
    d1, d2 = st.columns([1, 3])
    d1.download_button("Descargar CSV", casos.drop(columns=["fecha", "grupo", "grupo_nombre"]).to_csv(index=False).encode("utf-8-sig"),
                       file_name=f"conflictos_{mes}.csv", mime="text/csv")
    d2.caption(f"{len(casos)} casos en {mes_largo(mes)}. Datos completos (todos los meses): data/conflictos.csv")

    st.divider()
    st.subheader("Ficha de un caso")
    opciones = casos.sort_values("caso")[["caso_id", "caso", "departamento"]].drop_duplicates("caso_id")
    if opciones.empty:
        st.info("No hay casos con los filtros actuales.")
    else:
        elegido = st.selectbox("Caso", opciones["caso_id"],
                               format_func=lambda c: " · ".join(opciones.loc[opciones["caso_id"] == c, ["caso", "departamento"]].iloc[0]))
        h = df[df["caso_id"] == elegido].sort_values("periodo")
        f = h[h["periodo"] == mes].iloc[0] if (h["periodo"] == mes).any() else h.iloc[-1]
        campos = [("Estado", f.estado), ("Tipo", f.tipo), ("Actividad", f.actividad), ("Alcance", f.alcance),
                  ("Ubicación", ", ".join(x for x in [f.distrito, f.provincia, f.departamento] if x)),
                  ("Ubigeo", f.ubigeo_dist or f.ubigeo_prov or f.ubigeo_dpto), ("Localidad", f.localidad),
                  ("Otros lugares", f.otros_lugares), ("Empresa", f.empresa), ("Fase", f.fase),
                  ("Momento del diálogo", f.momento_dialogo), ("Mecanismo del diálogo", f.mecanismo_dialogo),
                  ("Participación de la Defensoría", f.participacion_dp), ("Hecho de violencia", f.hecho_violencia),
                  ("Diálogo tras violencia", f.dialogo_tras_violencia), ("Presencia de la Defensoría", f.presencia_dp),
                  ("Gobierno competente", f.competencia)]
        campos = [(k, v) for k, v in campos if v]
        cc = st.columns(3)
        for i, (k, v) in enumerate(campos):
            cc[i % 3].markdown(f"<small style='opacity:.7'>{k}</small><br>{v}", unsafe_allow_html=True)

        st.markdown("**Historia en los reportes**")
        hh = h.assign(fase=h["fase"].replace("", "—"))
        fig = px.scatter(hh, x="fecha", y="estado", color="grupo_nombre", color_discrete_map=COLOR, symbol_sequence=["square"],
                         custom_data=["fase"], category_orders={"estado": ["Activo", "Latente", "Resuelto", "Retirado", "Fusionado", "Reactivado"]},
                         labels={"fecha": "", "estado": ""})
        fig.update_traces(marker_size=11, hovertemplate="%{x|%b %Y}: %{y} · fase %{customdata[0]}<extra></extra>")
        fig.update_xaxes(range=[TODOS_MESES[0] - pd.Timedelta(days=20), TODOS_MESES[-1] + pd.Timedelta(days=20)])
        mostrar(estilo(fig, 200, leyenda=False))
        cambios, prev_e, prev_f = [], None, None
        for r in h.itertuples():
            if r.estado != prev_e:
                cambios.append(f"**{mes_corto(r.periodo)}**: {'aparece como ' if prev_e is None else prev_e + ' → '}{r.estado}"
                               + (f" ({r.fase})" if r.fase else ""))
            elif r.estado == "Activo" and r.fase and r.fase != prev_f:
                cambios.append(f"**{mes_corto(r.periodo)}**: fase {prev_f or '—'} → {r.fase}")
            prev_e, prev_f = r.estado, r.fase
        primero = h["periodo"].iloc[0]
        st.markdown(f"En los mapas desde **{mes_corto(primero)}{' o antes' if primero == PERIODOS[0] else ''}** · "
                    f"{(h['estado'] == 'Activo').sum()} meses activo · {(h['estado'] == 'Latente').sum()} meses latente · "
                    f"último mapa: {mes_corto(h['periodo'].iloc[-1])}")
        st.markdown("\n".join(f"- {c}" for c in cambios[-15:]))
        fu = fuentes.set_index("periodo")
        enlaces = f"[Mapa de {mes_largo(f.periodo)}]({fu.at[f.periodo, 'mapa']})"
        if fu.at[f.periodo, "reporte_pdf"]:
            enlaces += f" · [Reporte PDF]({fu.at[f.periodo, 'reporte_pdf']})"
        st.caption("Fuente: " + enlaces)

# ======== Datos y método
with t_met:
    st.markdown("""
**Fuente.** La Defensoría del Pueblo publica en [Mapas de Conflictos Sociales](https://www.defensoria.gob.pe/mapas-de-conflictos-sociales/)
un mapa de Google My Maps por cada Reporte Mensual de Conflictos Sociales. `scripts/actualizar_datos.py` descarga esos mapas (KML),
normaliza los campos y genera `data/conflictos.csv` (una fila por caso y mes).

**Definiciones.** *Conflictos registrados* = activos + latentes, como en las cifras oficiales. Los casos retirados, resueltos o
fusionados aparecen en el mapa del mes en que salen del registro (filtro «Todos»).

**Ubigeo.** Los nombres de departamento, provincia y distrito se cruzan con la tabla del INEI
([jmcastagnetto/ubigeo-peru-aumentado](https://github.com/jmcastagnetto/ubigeo-peru-aumentado), MIT) en `scripts/ubigeo.py`:
sin tildes, con variantes conocidas («Prov. Const. del Callao», «El Santa», «Cercado de Lima»…). Si el distrito no está en la
provincia escrita pero es único en el departamento, se usa ese distrito y su provincia real (p. ej. Yurimaguas figura en la provincia
«Loreto»; es de Alto Amazonas). Si el texto no identifica un solo lugar (listas de distritos, datos contradictorios), ese nivel queda vacío.

**Limitaciones.**
- Abril y agosto de 2019 no tienen mapa: la página enlaza dos veces el de marzo de 2019 y no publica el de agosto.
- Siete mapas antiguos (ene–jun 2019, mar y jun 2020) no traen «Estado»; se deduce del color del ícono y coincide con las cifras oficiales.
- La historia de un caso se reconstruye por su nombre; si la Defensoría lo renombró, aparece como un caso distinto.
- Límites departamentales y provinciales: [juaneladio/peru-geojson](https://github.com/juaneladio/peru-geojson) (MPL-2.0).
""")
    st.subheader("Control contra las cifras oficiales")
    cmp_ = (df[df["estado"].isin(["Activo", "Latente"])].groupby(["periodo", "estado"]).size().unstack(fill_value=0)
            .rename(columns={"Activo": "activos_mapa", "Latente": "latentes_mapa"}).reset_index())
    cmp_ = oficial.merge(cmp_, on="periodo", how="left")
    igual = (cmp_["activos"] == cmp_["activos_mapa"]) & (cmp_["latentes"] == cmp_["latentes_mapa"])
    cmp_["coincide"] = igual.map({True: "Sí", False: "No"}).where(cmp_["activos"].notna(), "Sin cifra oficial")
    st.caption(f"{int(cmp_['activos'].notna().sum())} mapas traen la cifra oficial del mes; en {int(igual.sum())} "
               "coinciden exactamente activos y latentes.")
    st.dataframe(cmp_.sort_values("periodo", ascending=False), hide_index=True, width="stretch", height=320,
                 column_config={"periodo": "Mes", "total": "Total oficial", "activos": "Activos oficial",
                                "latentes": "Latentes oficial", "en_dialogo": "En diálogo oficial",
                                "casos_en_mapa": "Casos en el mapa", "activos_mapa": "Activos mapa",
                                "latentes_mapa": "Latentes mapa", "coincide": "Coincide"})
    st.subheader("Mapas y reportes de cada mes")
    st.dataframe(fuentes.sort_values("periodo", ascending=False), hide_index=True, width="stretch", height=320,
                 column_config={"periodo": "Mes", "titulo": "Título",
                                "mapa": st.column_config.LinkColumn("Mapa", display_text="abrir mapa"),
                                "reporte_pdf": st.column_config.LinkColumn("Reporte", display_text="PDF")})
