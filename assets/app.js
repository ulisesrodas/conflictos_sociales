/* Dashboard de conflictos sociales — lógica y gráficos (SVG, sin dependencias) */
(() => {
  'use strict';

  const $ = (s) => document.querySelector(s);
  const NS = 'http://www.w3.org/2000/svg';
  const MESES = ['enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'setiembre', 'octubre', 'noviembre', 'diciembre'];
  const MES_C = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'set', 'oct', 'nov', 'dic'];
  const GRUPOS = ['Activo', 'Latente', 'Otros'];
  const GRUPO_NOMBRE = { Activo: 'Activos', Latente: 'Latentes', Otros: 'Retirados, resueltos u otros' };
  const GRUPO_COLOR = { Activo: 'var(--c-activo)', Latente: 'var(--c-latente)', Otros: 'var(--c-otros)' };
  const FASES = ['Fase temprana', 'Escalamiento', 'Crisis', 'Desescalamiento', 'Diálogo'];
  const LIMA = '__LIMA';
  const NACIONAL = 'Nacional (sin departamento)';
  const fmt = (n) => (n == null ? '—' : n.toLocaleString('es-PE'));
  const pct = (a, b) => (b ? Math.round((100 * a) / b) + '%' : '—');
  const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const grupo = (e) => (e === 'Activo' || e === 'Latente' ? e : 'Otros');
  const mesLargo = (p) => { const [y, m] = p.split('-'); return `${MESES[+m - 1]} ${y}`; };
  const mesCorto = (p) => { const [y, m] = p.split('-'); return `${MES_C[+m - 1]} ${y}`; };
  const sinTildes = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '');

  let D = null;          // datos crudos
  let filas = [];        // registros decodificados
  let porPeriodo = new Map();
  let porCaso = new Map();
  let linea = [];        // todos los meses entre el primero y el último (con huecos)
  let geo = null;
  const st = { mes: '', dpto: '', tipo: '', act: '', estado: 'registrados', q: '', orden: { k: 'departamento', dir: 1 }, limite: 25, verDptos: innerWidth > 720 };

  /* ---------- utilidades SVG ---------- */
  function el(tag, attrs = {}, parent) {
    const n = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) if (v != null) n.setAttribute(k, v);
    if (parent) parent.appendChild(n);
    return n;
  }
  function txt(parent, x, y, s, attrs = {}) { const t = el('text', { x, y, ...attrs }, parent); t.textContent = s; return t; }
  // Rectángulo con esquinas redondeadas solo en el extremo de datos
  function barra(x, y, w, h, r, lado) {
    r = Math.max(0, Math.min(r, w / 2, h / 2));
    if (w <= 0 || h <= 0) return '';
    if (lado === 'derecha') return `M${x},${y}h${w - r}a${r},${r} 0 0 1 ${r},${r}v${h - 2 * r}a${r},${r} 0 0 1 ${-r},${r}h${-(w - r)}z`;
    if (lado === 'arriba') return `M${x},${y + h}v${-(h - r)}a${r},${r} 0 0 1 ${r},${-r}h${w - 2 * r}a${r},${r} 0 0 1 ${r},${r}v${h - r}z`;
    return `M${x},${y}h${w}v${h}h${-w}z`;
  }
  function pasoBonito(max, n = 4) {
    if (max <= 0) return 1;
    const bruto = max / n, mag = 10 ** Math.floor(Math.log10(bruto)), f = bruto / mag;
    return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 2.5 ? 2.5 : f <= 5 ? 5 : 10) * mag;
  }
  const lienzo = document.createElement('canvas').getContext('2d');
  function ancho(s, px = 12) { lienzo.font = `${px}px system-ui, -apple-system, "Segoe UI", Roboto, sans-serif`; return lienzo.measureText(s).width; }
  function recortar(s, max, px = 12) {
    if (ancho(s, px) <= max) return s;
    let a = 0, b = s.length;
    while (a < b) { const m = (a + b + 1) >> 1; if (ancho(s.slice(0, m) + '…', px) <= max) a = m; else b = m - 1; }
    return s.slice(0, a).trimEnd() + '…';
  }

  /* ---------- tooltip ---------- */
  const tip = $('#tooltip');
  function mostrarTip(html, ev) {
    tip.innerHTML = html; tip.hidden = false;
    const r = tip.getBoundingClientRect(), pad = 12;
    let x = ev.clientX + pad, y = ev.clientY + pad;
    if (x + r.width > innerWidth - 4) x = ev.clientX - r.width - pad;
    if (y + r.height > innerHeight - 4) y = ev.clientY - r.height - pad;
    tip.style.left = Math.max(4, x) + 'px'; tip.style.top = Math.max(4, y) + 'px';
  }
  const ocultarTip = () => { tip.hidden = true; };
  addEventListener('scroll', ocultarTip, { passive: true });
  function tipFilas(partes, total, extra = '') {
    let h = '';
    for (const g of GRUPOS) if (partes[g]) h += `<div class="tt-row"><span><i class="key" style="--k:${GRUPO_COLOR[g]}"></i>${GRUPO_NOMBRE[g]}</span><span>${fmt(partes[g])}</span></div>`;
    if (GRUPOS.filter((g) => partes[g]).length > 1) h += `<div class="tt-row"><span>Total</span><span>${fmt(total)}</span></div>`;
    return h + extra;
  }
  function conectarTip(nodo, fn, alClic) {
    nodo.addEventListener('pointermove', (e) => mostrarTip(fn(), e));
    nodo.addEventListener('pointerleave', ocultarTip);
    if (alClic) nodo.addEventListener('click', (e) => { alClic(e); });
  }

  /* ---------- carga ---------- */
  async function iniciar() {
    try {
      const [d, g] = await Promise.all([
        fetch('data/dashboard.json').then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }),
        fetch('data/peru_departamentos.geojson').then((r) => r.json()).catch(() => null),
      ]);
      D = d; geo = g;
    } catch (e) {
      document.querySelector('.grid').innerHTML = `<p class="card wide">No se pudieron cargar los datos (${esc(e.message)}). Si abriste el archivo directamente, usa la versión publicada en GitHub Pages o un servidor local.</p>`;
      return;
    }
    decodificar();
    llenarFiltros();
    leerHash();
    conectarControles();
    render();
    new ResizeObserver(debounce(renderGraficos, 120)).observe(document.querySelector('.grid'));
  }

  function decodificar() {
    const c = D.campos, v = D.valores;
    filas = D.filas.map((r) => {
      const o = { p: D.periodos[r[0]] };
      for (let i = 1; i < c.length; i++) o[c[i]] = v[c[i]][r[i]];
      if (!o.departamento) o.departamento = NACIONAL;
      o.g = grupo(o.estado);
      return o;
    });
    for (const f of filas) {
      if (!porPeriodo.has(f.p)) porPeriodo.set(f.p, []);
      porPeriodo.get(f.p).push(f);
      if (!porCaso.has(f.caso_id)) porCaso.set(f.caso_id, []);
      porCaso.get(f.caso_id).push(f);
    }
    const [y0, m0] = D.periodos[0].split('-').map(Number);
    const ult = D.periodos[D.periodos.length - 1];
    for (let y = y0, m = m0; ; m++) {
      if (m > 12) { m = 1; y++; }
      const p = `${y}-${String(m).padStart(2, '0')}`;
      linea.push(p);
      if (p === ult) break;
    }
    st.mes = ult;
    $('#rango-periodo').textContent = `${mesLargo(D.periodos[0])} – ${mesLargo(ult)}`;
    if (D.generado) $('#generado').textContent = `Datos descargados el ${new Date(D.generado).toLocaleDateString('es-PE', { day: 'numeric', month: 'long', year: 'numeric' })}.`;
  }

  function opciones(sel, valores, primera) {
    sel.innerHTML = `<option value="">${primera}</option>` + valores.map(([v, t]) => `<option value="${esc(v)}">${esc(t)}</option>`).join('');
  }
  function llenarFiltros() {
    const meses = [...D.periodos].reverse();
    $('#f-mes').innerHTML = meses.map((p) => `<option value="${p}">${mesLargo(p)}</option>`).join('');
    const cuenta = (k) => { const c = new Map(); for (const f of filas) if (f[k]) c.set(f[k], (c.get(f[k]) || 0) + 1); return [...c.keys()].sort((a, b) => a.localeCompare(b, 'es')); };
    const dptos = cuenta('departamento').filter((d) => d !== NACIONAL);
    const conLima = [];
    for (const d of dptos) { if (d === 'Lima Metropolitana') conLima.push([LIMA, 'Lima (Metropolitana y Provincias)']); conLima.push([d, d]); }
    conLima.push([NACIONAL, NACIONAL]);
    opciones($('#f-dpto'), conLima, 'Todos');
    opciones($('#f-tipo'), cuenta('tipo').map((t) => [t, t]), 'Todos');
    opciones($('#f-act'), cuenta('actividad').map((t) => [t, t]), 'Todas');
  }

  /* ---------- estado y filtros ---------- */
  function leerHash() {
    const h = new URLSearchParams(location.hash.slice(1));
    if (h.get('mes') && D.periodos.includes(h.get('mes'))) st.mes = h.get('mes');
    for (const k of ['dpto', 'tipo', 'act']) if (h.get(k)) st[k] = h.get(k);
    if (['registrados', 'Activo', 'Latente', 'todos'].includes(h.get('estado'))) st.estado = h.get('estado');
  }
  function escribirHash() {
    const h = new URLSearchParams();
    if (st.mes !== D.periodos[D.periodos.length - 1]) h.set('mes', st.mes);
    for (const k of ['dpto', 'tipo', 'act']) if (st[k]) h.set(k, st[k]);
    if (st.estado !== 'registrados') h.set('estado', st.estado);
    const s = h.toString();
    history.replaceState(null, '', s ? '#' + s : location.pathname + location.search);
  }
  function sincronizarControles() {
    $('#f-mes').value = st.mes; $('#f-dpto').value = st.dpto; $('#f-tipo').value = st.tipo;
    $('#f-act').value = st.act; $('#f-estado').value = st.estado;
  }
  function conectarControles() {
    const cambio = (k) => (e) => { st[k] = e.target.value; st.limite = 25; render(); };
    $('#f-mes').addEventListener('change', cambio('mes'));
    $('#f-dpto').addEventListener('change', cambio('dpto'));
    $('#f-tipo').addEventListener('change', cambio('tipo'));
    $('#f-act').addEventListener('change', cambio('act'));
    $('#f-estado').addEventListener('change', cambio('estado'));
    $('#limpiar').addEventListener('click', () => {
      Object.assign(st, { dpto: '', tipo: '', act: '', estado: 'registrados', q: '', limite: 25 });
      $('#buscar').value = ''; render();
    });
    $('#buscar').addEventListener('input', debounce((e) => { st.q = e.target.value; st.limite = 25; renderTabla(); }, 150));
    $('#mas').addEventListener('click', () => { st.limite += 100; renderTabla(); });
    $('#descargar').addEventListener('click', descargarCSV);
    $('#tema').addEventListener('click', () => {
      const actual = document.documentElement.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
      const nuevo = actual === 'dark' ? 'light' : 'dark';
      document.documentElement.dataset.theme = nuevo;
      try { localStorage.setItem('tema', nuevo); } catch (_) { /* sin almacenamiento */ }
    });
    addEventListener('hashchange', () => { leerHash(); render(); });
  }
  function fijar(k, v) { st[k] = st[k] === v ? '' : v; st.limite = 25; render(); }

  const okDpto = (f) => !st.dpto || (st.dpto === LIMA ? f.departamento.startsWith('Lima ') : f.departamento === st.dpto);
  const okBase = (f) => okDpto(f) && (!st.tipo || f.tipo === st.tipo) && (!st.act || f.actividad === st.act);
  const okEstado = (f) => (st.estado === 'registrados' ? f.g !== 'Otros' : st.estado === 'todos' ? true : f.estado === st.estado);
  const ok = (f) => okBase(f) && okEstado(f);
  // Igual que ok(), pero sin aplicar un filtro (para que su propio gráfico muestre todas las opciones)
  const okSin = (k) => (f) => okEstado(f) && (k === 'dpto' || okDpto(f)) && (k === 'tipo' || !st.tipo || f.tipo === st.tipo) && (k === 'act' || !st.act || f.actividad === st.act);
  const delMes = (p) => (porPeriodo.get(p) || []);

  function partes(lista) {
    const c = { Activo: 0, Latente: 0, Otros: 0 };
    for (const f of lista) c[f.g]++;
    return c;
  }

  /* ---------- render general ---------- */
  function render() {
    sincronizarControles();
    escribirHash();
    renderResumen();
    renderKPIs();
    renderGraficos();
    renderTabla();
    renderEnlaces();
  }
  function renderGraficos() {
    renderSerie();
    renderMapa();
    const todos = delMes(st.mes), mes = todos.filter(ok);
    renderBarras('#ch-dpto', agrupar(todos.filter(okSin('dpto')), (f) => f.departamento), { filtro: 'dpto', top: st.verDptos ? 0 : 12, alternar: true });
    renderBarras('#ch-tipo', agrupar(todos.filter(okSin('tipo')), (f) => f.tipo), { filtro: 'tipo' });
    renderBarras('#ch-act', agrupar(todos.filter(okSin('act')).filter((f) => f.tipo === 'Socioambiental'), (f) => f.actividad || 'Sin especificar'), { filtro: 'act' });
    renderBarras('#ch-fase', agrupar(mes.filter((f) => f.estado === 'Activo'), (f) => f.fase || 'Sin fase registrada'), { orden: [...FASES, 'Sin fase registrada'] });
    renderBarras('#ch-comp', agrupar(mes, (f) => f.competencia || 'Sin dato'));
    renderBarras('#ch-dialogo', agrupar(mes.filter((f) => f.mecanismo_dialogo), (f) => f.mecanismo_dialogo));
    renderBarras('#ch-dp', agrupar(mes, (f) => f.presencia_dp || 'Sin dato'));
  }

  function renderResumen() {
    const partesTxt = [];
    if (st.dpto) partesTxt.push(st.dpto === LIMA ? 'Lima (Metropolitana y Provincias)' : st.dpto);
    if (st.tipo) partesTxt.push(st.tipo);
    if (st.act) partesTxt.push(st.act);
    const est = { registrados: 'activos y latentes', Activo: 'solo activos', Latente: 'solo latentes', todos: 'todos los estados' }[st.estado];
    $('#resumen-filtros').textContent = `Mostrando ${mesLargo(st.mes)} · ${est}` + (partesTxt.length ? ' · ' + partesTxt.join(' · ') : ' · todo el país');
  }

  function previo(p, meses) {
    const i = linea.indexOf(p) - meses;
    if (i < 0) return null;
    if (meses === 1) { for (let j = i; j >= 0; j--) if (porPeriodo.has(linea[j])) return linea[j]; return null; }
    return porPeriodo.has(linea[i]) ? linea[i] : null;
  }
  function delta(nodo, actual, fn) {
    const ant = previo(st.mes, 1), anio = previo(st.mes, 12);
    const trozos = [];
    for (const [p, et] of [[ant, 'vs ' + (ant ? mesCorto(ant) : '')], [anio, 'vs hace un año']]) {
      if (!p) continue;
      const d = actual - fn(delMes(p));
      const cls = d > 0 ? 'up' : d < 0 ? 'down' : '';
      const fl = d > 0 ? '▲' : d < 0 ? '▼' : '＝';
      trozos.push(`<span class="${cls}">${fl} ${fmt(Math.abs(d))}</span> ${et}`);
    }
    nodo.innerHTML = trozos.join(' · ');
  }

  function renderKPIs() {
    const mes = delMes(st.mes);
    const sel = mes.filter(ok), base = mes.filter(okBase);
    const etiqueta = { registrados: 'Conflictos registrados', Activo: 'Conflictos activos', Latente: 'Conflictos latentes', todos: 'Casos en el mapa (todos los estados)' }[st.estado];
    $('#kpi-total-label').textContent = etiqueta;
    $('#kpi-total').textContent = fmt(sel.length);
    delta($('#kpi-total-delta'), sel.length, (l) => l.filter(ok).length);
    const act = base.filter((f) => f.estado === 'Activo'), lat = base.filter((f) => f.estado === 'Latente');
    $('#kpi-activos').textContent = fmt(act.length);
    delta($('#kpi-activos-delta'), act.length, (l) => l.filter((f) => okBase(f) && f.estado === 'Activo').length);
    $('#kpi-latentes').textContent = fmt(lat.length);
    delta($('#kpi-latentes-delta'), lat.length, (l) => l.filter((f) => okBase(f) && f.estado === 'Latente').length);
    const dia = act.filter((f) => f.fase === 'Diálogo').length;
    $('#kpi-dialogo').textContent = fmt(dia);
    $('#kpi-dialogo-sub').textContent = act.length ? `${pct(dia, act.length)} de los ${fmt(act.length)} activos` : 'Sin casos activos';
    const vio = sel.filter((f) => f.hecho_violencia === 'Sí').length;
    $('#kpi-violencia').textContent = fmt(vio);
    $('#kpi-violencia-sub').textContent = sel.length ? `${pct(vio, sel.length)} de los casos (en toda su historia)` : '';
  }

  /* ---------- serie mensual (columnas apiladas) ---------- */
  function renderSerie() {
    const cont = $('#ch-serie');
    const W = cont.clientWidth || 600;
    const H = W < 520 ? 220 : 280;
    const m = { l: 34, r: 6, t: 22, b: 26 };
    const pw = W - m.l - m.r, ph = H - m.t - m.b;
    const datos = linea.map((p) => {
      const l = porPeriodo.get(p);
      if (!l) return { p, hueco: true };
      const c = partes(l.filter(ok));
      return { p, c, total: c.Activo + c.Latente + c.Otros };
    });
    const grupos = GRUPOS.filter((g) => datos.some((d) => d.c && d.c[g]));
    $('#leg-serie').innerHTML = grupos.map((g) => `<span><i class="key" style="--k:${GRUPO_COLOR[g]}"></i>${GRUPO_NOMBRE[g]}</span>`).join('');
    const max = Math.max(1, ...datos.map((d) => d.total || 0));
    const paso = pasoBonito(max, H < 250 ? 3 : 4), top = Math.ceil(max / paso) * paso;
    const y = (v) => m.t + ph - (v / top) * ph;
    const banda = pw / datos.length;
    const sep = banda > 6 ? 2 : banda > 3 ? 1 : 0.5;
    const cw = Math.min(24, banda - sep);
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, height: H, role: 'img', 'aria-label': 'Columnas apiladas de conflictos por mes' });
    for (let v = 0; v <= top + 1e-9; v += paso) {
      el('line', { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: v === 0 ? 'baseline' : 'gridline' }, svg);
      txt(svg, m.l - 6, y(v) + 4, fmt(v), { 'text-anchor': 'end', class: 'tick' });
    }
    const iSel = linea.indexOf(st.mes);
    el('rect', { x: m.l + iSel * banda, y: m.t - 18, width: banda, height: ph + 18, class: 'selband' }, svg);
    let finEtiqueta = -Infinity;
    datos.forEach((d, i) => {
      const x0 = m.l + i * banda + (banda - cw) / 2;
      const [yy, mm] = d.p.split('-');
      if (mm === '01') {
        const xa = m.l + i * banda, wa = ancho(yy);
        if (xa >= finEtiqueta + 6 && xa + wa <= W) { txt(svg, xa, H - 8, yy, { class: 'tick' }); finEtiqueta = xa + wa; }
        else if (xa + wa > W && W - wa >= finEtiqueta + 6) { txt(svg, W, H - 8, yy, { class: 'tick', 'text-anchor': 'end' }); finEtiqueta = W; }
      }
      if (d.hueco) {
        el('circle', { cx: x0 + cw / 2, cy: y(0) - 3, r: 1.6, style: 'fill:var(--text-secondary)' }, svg);
      } else {
        let acum = 0;
        const visibles = grupos.filter((g) => d.c[g]);
        visibles.forEach((g, k) => {
          const v = d.c[g];
          const y1 = y(acum + v), y0 = y(acum);
          const ultimo = k === visibles.length - 1;
          const alto = Math.max(0, y0 - y1 - (k > 0 ? sep : 0));
          el('path', { d: barra(x0, y1, cw, alto, ultimo ? Math.min(4, cw / 2) : 0, ultimo ? 'arriba' : null), style: `fill:${GRUPO_COLOR[g]}` }, svg);
          acum += v;
        });
      }
      const hit = el('rect', { x: m.l + i * banda, y: m.t - 18, width: banda, height: ph + 18, class: 'hit' }, svg);
      conectarTip(hit, () => {
        if (d.hueco) return `<b>${mesLargo(d.p)}</b><div class="tt-note">Sin mapa publicado por la Defensoría.</div>`;
        const of = D.oficial[d.p];
        const sinFiltros = !st.dpto && !st.tipo && !st.act && st.estado === 'registrados';
        const nota = of && of.activos != null && sinFiltros ? `<div class="tt-note">Cifra oficial: ${fmt(of.activos + of.latentes)} (${fmt(of.activos)} activos, ${fmt(of.latentes)} latentes)</div>` : '';
        return `<b>${mesLargo(d.p)}</b>` + tipFilas(d.c, d.total, nota) + '<div class="tt-note">Toca para ver este mes</div>';
      }, () => { if (!d.hueco) { st.mes = d.p; render(); } });
    });
    const dSel = datos[iSel];
    if (dSel && !dSel.hueco) {
      const cx = m.l + iSel * banda + banda / 2;
      const anc = cx < m.l + 20 ? 'start' : cx > W - 20 ? 'end' : 'middle';
      txt(svg, cx, y(dSel.total) - 6, fmt(dSel.total), { 'text-anchor': anc, class: 'val', 'font-weight': 600 });
    }
    cont.replaceChildren(svg);
  }

  /* ---------- barras horizontales apiladas ---------- */
  function agrupar(lista, clave) {
    const mapa = new Map();
    for (const f of lista) {
      const k = clave(f);
      if (!mapa.has(k)) mapa.set(k, { key: k, c: { Activo: 0, Latente: 0, Otros: 0 }, total: 0 });
      const o = mapa.get(k); o.c[f.g]++; o.total++;
    }
    return [...mapa.values()];
  }
  function renderBarras(sel, items, opt = {}) {
    const cont = $(sel);
    const W = cont.clientWidth || 400;
    if (opt.orden) items.sort((a, b) => opt.orden.indexOf(a.key) - opt.orden.indexOf(b.key));
    else items.sort((a, b) => b.total - a.total || a.key.localeCompare(b.key, 'es'));
    const totalGen = items.reduce((s, i) => s + i.total, 0);
    const completos = items.length;
    if (opt.top && items.length > opt.top) items = items.slice(0, opt.top);
    const frag = document.createDocumentFragment();
    const grupos = GRUPOS.filter((g) => items.some((i) => i.c[g]));
    if (grupos.length > 1) {
      const leg = document.createElement('div');
      leg.className = 'legend'; leg.style.marginBottom = '6px';
      leg.innerHTML = grupos.map((g) => `<span><i class="key" style="--k:${GRUPO_COLOR[g]}"></i>${GRUPO_NOMBRE[g]}</span>`).join('');
      frag.appendChild(leg);
    }
    if (!items.length) {
      const p = document.createElement('p'); p.className = 'muted'; p.textContent = 'Sin casos con los filtros actuales.';
      frag.appendChild(p); cont.replaceChildren(frag); return;
    }
    const filaH = 28, barH = 14;
    const valW = 34;
    const etiquetaMax = Math.max(...items.map((i) => ancho(i.key)));
    const labW = Math.min(Math.max(70, etiquetaMax + 10), W * (W < 420 ? 0.46 : 0.4));
    const pw = Math.max(40, W - labW - valW - 6);
    const max = Math.max(1, ...items.map((i) => i.total));
    const H = items.length * filaH + 4;
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, height: H, role: 'img', 'aria-label': 'Barras horizontales' });
    el('line', { x1: labW, x2: labW, y1: 0, y2: H, class: 'baseline' }, svg);
    const activo = opt.filtro ? st[opt.filtro] : null;
    items.forEach((it, i) => {
      const esActivo = activo && (activo === it.key || (activo === LIMA && it.key.startsWith('Lima ')));
      const g = el('g', { class: 'row' + (esActivo ? ' activa' : activo ? ' atenuada' : ''), transform: `translate(0,${i * filaH})` }, svg);
      const hit = el('rect', { x: 0, y: 1, width: W, height: filaH - 2, rx: 4, class: 'hit' }, g);
      txt(g, 0, filaH / 2 + 4, recortar(it.key, labW - 10), { class: 'lbl' });
      let x = labW;
      const vis = grupos.filter((k) => it.c[k]);
      vis.forEach((k, j) => {
        const w = (it.c[k] / max) * pw;
        const ult = j === vis.length - 1;
        const wDib = Math.max(0, w - (ult ? 0 : 2));
        if (wDib > 0) el('path', { d: barra(x, (filaH - barH) / 2, wDib, barH, ult ? 4 : 0, ult ? 'derecha' : null), style: `fill:${GRUPO_COLOR[k]};pointer-events:none` }, g);
        x += w;
      });
      txt(g, x + 6, filaH / 2 + 4, fmt(it.total), { class: 'val' });
      conectarTip(hit, () => `<b>${esc(it.key)}</b>` + tipFilas(it.c, it.total, `<div class="tt-note">${pct(it.total, totalGen)} del total mostrado${opt.filtro && it.key !== 'Sin especificar' ? ' · toca para filtrar' : ''}</div>`),
        opt.filtro && it.key !== 'Sin especificar' ? () => { ocultarTip(); fijar(opt.filtro, it.key); } : null);
      if (!opt.filtro) g.style.cursor = 'default';
    });
    frag.appendChild(svg);
    if (opt.alternar && completos > 12) {
      const b = document.createElement('button');
      b.className = 'btn-ghost'; b.type = 'button'; b.style.marginTop = '6px';
      b.textContent = st.verDptos ? 'Ver solo los 12 primeros' : `Ver los ${completos}`;
      b.addEventListener('click', () => { st.verDptos = !st.verDptos; renderGraficos(); });
      frag.appendChild(b);
    }
    cont.replaceChildren(frag);
  }

  /* ---------- mapa coroplético ---------- */
  let proy = null;
  function prepararProyeccion() {
    if (proy || !geo) return;
    let x0 = Infinity, x1 = -Infinity, y0 = Infinity, y1 = -Infinity;
    const recorrer = (c, fn) => (typeof c[0] === 'number' ? fn(c) : c.forEach((k) => recorrer(k, fn)));
    for (const f of geo.features) recorrer(f.geometry.coordinates, ([x, y]) => { x0 = Math.min(x0, x); x1 = Math.max(x1, x); y0 = Math.min(y0, y); y1 = Math.max(y1, y); });
    const k = Math.cos((((y0 + y1) / 2) * Math.PI) / 180);
    proy = { x0, y1, k, w: (x1 - x0) * k, h: y1 - y0 };
  }
  function ruta(geom, s, ox, oy) {
    const anillo = (r) => 'M' + r.map(([x, y]) => `${(ox + (x - proy.x0) * proy.k * s).toFixed(1)},${(oy + (proy.y1 - y) * s).toFixed(1)}`).join('L') + 'Z';
    const polis = geom.type === 'Polygon' ? [geom.coordinates] : geom.coordinates;
    return polis.map((p) => p.map(anillo).join('')).join('');
  }
  function claveMapa(dpto) {
    if (dpto.startsWith('Lima ')) return 'LIMA';
    return sinTildes(dpto).toUpperCase();
  }
  function renderMapa() {
    const cont = $('#ch-mapa');
    if (!geo) { cont.innerHTML = '<p class="muted">No se pudo cargar el mapa.</p>'; return; }
    prepararProyeccion();
    const W = Math.min(cont.clientWidth || 400, 460);
    const s = W / proy.w, H = Math.round(proy.h * s);
    const mes = delMes(st.mes).filter(okSin('dpto'));
    const val = new Map(), det = new Map();
    for (const f of mes) {
      if (f.departamento === NACIONAL) continue;
      const k = claveMapa(f.departamento);
      if (!val.has(k)) { val.set(k, { Activo: 0, Latente: 0, Otros: 0, total: 0 }); det.set(k, new Map()); }
      const o = val.get(k); o[f.g]++; o.total++;
      det.get(k).set(f.departamento, (det.get(k).get(f.departamento) || 0) + 1);
    }
    const max = Math.max(0, ...[...val.values()].map((v) => v.total));
    const paso = Math.max(1, Math.ceil(max / 5));
    const clase = (v) => (v <= 0 ? 0 : Math.min(5, Math.ceil(v / paso)));
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, height: H, role: 'img', 'aria-label': 'Mapa del Perú por departamento' });
    const selK = st.dpto === LIMA ? 'LIMA' : st.dpto ? claveMapa(st.dpto) : null;
    for (const f of geo.features) {
      const k = f.properties.nombre;
      const v = val.get(k);
      const total = v ? v.total : 0;
      const p = el('path', { d: ruta(f.geometry, s, 0, 0), class: 'dep' + (selK === k ? ' sel' : selK ? ' atenuada' : ''), style: `fill:var(--m${clase(total)})` }, svg);
      const nombre = nombreBonito(k);
      conectarTip(p, () => {
        let extra = '';
        if (k === 'LIMA' && det.get(k)) extra = '<div class="tt-note">' + [...det.get(k)].map(([d, n]) => `${esc(d)}: ${fmt(n)}`).join(' · ') + '</div>';
        return `<b>${esc(nombre)}</b>` + (v ? tipFilas(v, v.total, extra) : '<div class="tt-note">Sin casos con los filtros actuales</div>') + '<div class="tt-note">Toca para filtrar</div>';
      }, () => { ocultarTip(); fijar('dpto', k === 'LIMA' ? LIMA : nombreDato(k)); });
    }
    if (selK) { const s2 = svg.querySelector('path.sel'); if (s2) svg.appendChild(s2); }
    cont.replaceChildren(svg);
    let leg = `<span><i style="background:var(--m0)"></i>0</span>`;
    for (let c = 1; c <= 5; c++) {
      const a = (c - 1) * paso + 1, b = c * paso;
      if (a > max) break;
      leg += `<span><i style="background:var(--m${c})"></i>${a === b ? a : `${a}–${b}`}</span>`;
    }
    $('#leg-mapa').innerHTML = leg;
    const nac = mes.filter((f) => f.departamento === NACIONAL).length;
    $('#mapa-sub').textContent = `Casos en ${mesLargo(st.mes)} por departamento principal.` + (nac ? ` ${nac} caso(s) nacional(es) sin departamento no aparecen en el mapa.` : '') + ' Toca un departamento para filtrar.';
  }
  const nombresDato = new Map();
  function nombreDato(k) {
    if (!nombresDato.size) for (const f of filas) nombresDato.set(claveMapa(f.departamento), f.departamento);
    return nombresDato.get(k) || k;
  }
  function nombreBonito(k) { return k === 'LIMA' ? 'Lima (Metropolitana y Provincias)' : nombreDato(k); }

  /* ---------- tabla ---------- */
  const COLS = [
    { k: 'caso', t: 'Caso', cls: 'caso' },
    { k: 'departamento', t: 'Departamento' },
    { k: 'provincia', t: 'Provincia' },
    { k: 'tipo', t: 'Tipo' },
    { k: 'actividad', t: 'Actividad' },
    { k: 'estado', t: 'Estado' },
    { k: 'fase', t: 'Fase' },
    { k: 'hecho_violencia', t: 'Violencia' },
    { k: 'empresa', t: 'Empresa' },
    { k: 'meses', t: 'Meses en registro', num: true },
  ];
  function mesesEnRegistro(f) {
    return (porCaso.get(f.caso_id) || []).filter((x) => x.p <= st.mes && x.g !== 'Otros').length;
  }
  function filasTabla() {
    const q = sinTildes(st.q.trim().toLowerCase());
    let l = delMes(st.mes).filter(ok);
    if (q) l = l.filter((f) => sinTildes([f.caso, f.empresa, f.provincia, f.distrito, f.departamento, f.tipo, f.actividad].join(' ').toLowerCase()).includes(q));
    l = l.map((f) => ({ ...f, meses: mesesEnRegistro(f) }));
    const { k, dir } = st.orden;
    l.sort((a, b) => {
      const va = a[k], vb = b[k];
      const r = typeof va === 'number' ? va - vb : String(va || '￿').localeCompare(String(vb || '￿'), 'es');
      return r * dir || a.caso.localeCompare(b.caso, 'es');
    });
    return l;
  }
  function renderTabla() {
    const thead = $('#tabla thead');
    thead.innerHTML = '<tr>' + COLS.map((c) => `<th scope="col" data-k="${c.k}" class="${c.num ? 'num' : ''}" ${st.orden.k === c.k ? `aria-sort="${st.orden.dir > 0 ? 'ascending' : 'descending'}"` : ''}>${c.t}</th>`).join('') + '</tr>';
    thead.querySelectorAll('th').forEach((th) => th.addEventListener('click', () => {
      const k = th.dataset.k;
      st.orden = { k, dir: st.orden.k === k ? -st.orden.dir : k === 'meses' ? -1 : 1 };
      renderTabla();
    }));
    const l = filasTabla();
    const vis = l.slice(0, st.limite);
    $('#tabla tbody').innerHTML = vis.map((f, i) => '<tr data-i="' + i + '" tabindex="0">' + COLS.map((c) => {
      let v = f[c.k];
      if (c.k === 'estado') v = `<span class="chip"><i class="key" style="--k:${GRUPO_COLOR[f.g]}"></i>${esc(v)}</span>`;
      else if (c.num) v = fmt(v);
      else v = esc(v || '—');
      return `<td class="${c.cls || ''} ${c.num ? 'num' : ''}">${v}</td>`;
    }).join('') + '</tr>').join('') || `<tr><td colspan="${COLS.length}" class="muted">Sin casos con los filtros actuales.</td></tr>`;
    $('#tabla tbody').querySelectorAll('tr[data-i]').forEach((tr) => {
      const abrir = () => abrirDetalle(vis[+tr.dataset.i]);
      tr.addEventListener('click', abrir);
      tr.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); abrir(); } });
    });
    $('#tabla-cuenta').textContent = `${fmt(Math.min(st.limite, l.length))} de ${fmt(l.length)} casos · ${mesLargo(st.mes)}`;
    $('#mas').hidden = l.length <= st.limite;
    $('#tabla-sub').textContent = 'Toca un caso para ver su detalle y su historia mes a mes.';
  }

  function descargarCSV() {
    const l = filasTabla();
    const cols = ['p', 'caso', 'estado', 'tipo', 'actividad', 'alcance', 'departamento', 'provincia', 'distrito', 'empresa', 'fase', 'momento_dialogo', 'mecanismo_dialogo', 'participacion_dp', 'hecho_violencia', 'dialogo_tras_violencia', 'presencia_dp', 'competencia', 'meses'];
    const cab = ['periodo', ...cols.slice(1, -1), 'meses_en_registro'];
    const q = (v) => { const s = String(v ?? ''); return /[",\n;]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    const csv = '﻿' + [cab.join(','), ...l.map((f) => cols.map((c) => q(f[c])).join(','))].join('\n');
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }));
    a.download = `conflictos_${st.mes}.csv`;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  }

  /* ---------- detalle de caso ---------- */
  function abrirDetalle(f) {
    const dlg = $('#detalle');
    $('#det-titulo').textContent = f.caso;
    const campos = [
      ['Estado', f.estado], ['Tipo', f.tipo], ['Actividad', f.actividad], ['Alcance', f.alcance],
      ['Departamento', f.departamento], ['Provincia', f.provincia], ['Distrito', f.distrito], ['Empresa involucrada', f.empresa],
      ['Fase (casos activos)', f.fase], ['Momento del diálogo', f.momento_dialogo], ['Mecanismo del diálogo', f.mecanismo_dialogo],
      ['Participación de la Defensoría en el diálogo', f.participacion_dp], ['Al menos un hecho de violencia', f.hecho_violencia],
      ['Diálogo después de hecho de violencia', f.dialogo_tras_violencia], ['Presencia de la Defensoría', f.presencia_dp],
      ['Nivel de gobierno competente', f.competencia],
    ].filter(([, v]) => v);
    const hist = (porCaso.get(f.caso_id) || []).slice().sort((a, b) => (a.p < b.p ? -1 : 1));
    const cambios = [];
    let previoE = null, previoF = null;
    for (const h of hist) {
      if (h.estado !== previoE) cambios.push(`<li><b>${mesCorto(h.p)}</b>: ${previoE ? esc(previoE) + ' → ' : 'aparece como '}${esc(h.estado)}${h.fase ? ' (' + esc(h.fase) + ')' : ''}</li>`);
      else if (h.fase && h.fase !== previoF && h.estado === 'Activo') cambios.push(`<li><b>${mesCorto(h.p)}</b>: fase ${esc(previoF || '—')} → ${esc(h.fase)}</li>`);
      previoE = h.estado; previoF = h.fase;
    }
    const nAct = hist.filter((h) => h.estado === 'Activo').length, nLat = hist.filter((h) => h.estado === 'Latente').length;
    const desde = hist.length ? (hist[0].p === D.periodos[0] ? `${mesCorto(hist[0].p)} o antes` : mesCorto(hist[0].p)) : '—';
    const mapa = D.mapas[st.mes], pdf = D.reportes && D.reportes[st.mes];
    $('#det-cuerpo').innerHTML = `
      <dl class="det-grid">${campos.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>
      <div class="historia">
        <h3>Historia en los reportes</h3>
        <p>En el registro desde ${desde} · ${nAct} meses activo · ${nLat} meses latente · último mapa: ${hist.length ? mesCorto(hist[hist.length - 1].p) : '—'}</p>
        <div id="det-tira" class="chart"></div>
        <ul style="margin:8px 0 0;padding-left:18px;font-size:.88rem">${cambios.slice(-14).join('')}</ul>
        <p style="margin-top:10px">Fuente del mes: <a href="${mapa}" target="_blank" rel="noopener">mapa de ${mesLargo(st.mes)}</a>${pdf ? ` · <a href="${pdf}" target="_blank" rel="noopener">reporte PDF</a>` : ''}</p>
      </div>`;
    dlg.showModal();
    tira($('#det-tira'), hist);
  }
  function tira(cont, hist) {
    const W = cont.clientWidth || 600, H = 46;
    const porP = new Map(hist.map((h) => [h.p, h]));
    const banda = W / linea.length;
    const svg = el('svg', { viewBox: `0 0 ${W} ${H}`, height: H, role: 'img', 'aria-label': 'Estado del caso mes a mes' });
    linea.forEach((p, i) => {
      const h = porP.get(p);
      const hueco = !porPeriodo.has(p);
      const r = el('rect', { x: i * banda, y: 4, width: Math.max(0.5, banda - (banda > 4 ? 1 : 0)), height: 20, rx: banda > 6 ? 2 : 0,
        style: `fill:${h ? GRUPO_COLOR[h.g] : 'var(--surface-2)'};${hueco ? 'opacity:.35' : ''}` }, svg);
      conectarTip(r, () => `<b>${mesLargo(p)}</b><div class="tt-note">${hueco ? 'Sin mapa publicado' : h ? esc(h.estado) + (h.fase ? ' · ' + esc(h.fase) : '') : 'No figura en el reporte'}</div>`);
      const [y, m] = p.split('-');
      if (m === '01' && i * banda + ancho(y, 11) <= W) txt(svg, i * banda, H - 4, y, { class: 'tick', 'font-size': 11 });
    });
    cont.replaceChildren(svg);
  }

  function renderEnlaces() {
    const mapa = D.mapas[st.mes], pdf = D.reportes && D.reportes[st.mes];
    $('#enlaces-mes').innerHTML = `Mes seleccionado: <a href="${mapa}" target="_blank" rel="noopener">mapa de ${mesLargo(st.mes)}</a>` + (pdf ? ` · <a href="${pdf}" target="_blank" rel="noopener">reporte PDF</a>` : '') + '.';
  }

  function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }

  try { const t = localStorage.getItem('tema'); if (t) document.documentElement.dataset.theme = t; } catch (_) { /* nada */ }
  iniciar();
})();
