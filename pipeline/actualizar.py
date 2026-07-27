"""
actualizar.py - Pipeline completo del dashboard HIRIPRO en una corrida.

Stateless: descarga desde la API solo la ventana del experimento (equipos del
test + equipo de referencia), calcula coordenadas/serie/estado y escribe
public/index.html listo para Netlify. Sin base de datos.

Uso: python pipeline/actualizar.py
"""

import json
import time
import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
import pandas as pd
import os
# ===================== CONFIGURACION =====================
TEST_ID = "test_2026_06"
EQUIPOS_TEST = ["HIRIPRO-14", "HIRIPRO-15", "HIRIPRO-17", "HIRIPRO-18",
                "HIRIPRO-19", "HIRIPRO-21", "HIRIPRO-16", "HIRIPRO-25"]
FECHA_DESDE_EXPERIMENTO = pd.Timestamp("2026-06-26 09:00:00")

EQUIPO_REFERENCIA_LABORATORIO = "HIRIPRO-11"   # placeholder de coordenada
ID_PROYECTO = 18
DIAS_POR_BLOQUE = 7
REINTENTOS = 3
ESPERA_REINTENTO = 10
PAUSA_ENTRE_LLAMADAS = 1.0
UMBRAL_HORAS_INACTIVO = 2

BASE_URL = os.environ["API_URL"]
COL_PM25 = "PMS5003 [Material particulado PM 2.5 (µg/m³)]"
COL_LAT  = "Metadatos Estacion [Latitud (°)]"
COL_LON  = "Metadatos Estacion [Longitud (°)]"

RAIZ = Path(__file__).resolve().parent.parent
PUBLIC = RAIZ / "public"
FMT_ISO = "%Y-%m-%dT%H:%M:%S"
TZ_CHILE = ZoneInfo("America/Santiago")

# --- DEBUG TEMPORAL: imprime la estructura cruda del JSON una sola vez ---
_DEBUG_PAGINACION_IMPRESO = False
# =========================================================


# ---------------------- Descarga ----------------------

def bloques_fechas(desde, hasta):
    bloques, cursor = [], desde
    while cursor < hasta:
        fin = min(cursor + dt.timedelta(days=DIAS_POR_BLOQUE), hasta)
        bloques.append((cursor, fin))
        cursor = fin
    return bloques


def descargar_bloque(session, codigo, ini, fin):
    global _DEBUG_PAGINACION_IMPRESO

    params = {
        "tabla": "datos",
        "disp.id_proyecto": ID_PROYECTO,
        "disp.codigo_interno": codigo,
        "fecha_inicio": ini.isoformat(),
        "fecha_fin": fin.isoformat(),
    }
    for intento in range(1, REINTENTOS + 1):
        try:
            r = session.get(BASE_URL, params=params, timeout=300)
            if r.status_code == 400:
                return []
            r.raise_for_status()
            data_completa = r.json()

            # --- DEBUG TEMPORAL: solo la primera vez ---
            if not _DEBUG_PAGINACION_IMPRESO:
                _DEBUG_PAGINACION_IMPRESO = True
                print("\n" + "=" * 60)
                print(f"DEBUG PAGINACION - bloque {codigo} {ini}..{fin}")
                print("URL final:", r.url)
                nivel_data = data_completa.get("data", {})
                print("Llaves en 'data':", list(nivel_data.keys()))
                print("Llaves en la raiz del JSON:", list(data_completa.keys()))
                print("--- Estructura completa (primeros 3000 caracteres) ---")
                # Recortamos tableData para no inundar el log si es muy largo
                copia = json.loads(json.dumps(data_completa))
                if isinstance(copia.get("data", {}).get("tableData"), list):
                    n = len(copia["data"]["tableData"])
                    copia["data"]["tableData"] = copia["data"]["tableData"][:2]
                    copia["data"]["_tableData_total_filas_en_esta_pagina"] = n
                print(json.dumps(copia, indent=2, ensure_ascii=False)[:3000])
                print("=" * 60 + "\n")
            # --- FIN DEBUG TEMPORAL ---

            return data_completa.get("data", {}).get("tableData", []) or []
        except Exception as e:
            print(f"    intento {intento}/{REINTENTOS} fallo ({codigo} {ini}..{fin}): {e}")
            if intento < REINTENTOS:
                time.sleep(ESPERA_REINTENTO)
    print(f"    !! se OMITE el bloque {codigo} {ini}..{fin}")
    return []


def descargar_ventana():
    """Descarga desde FECHA_DESDE_EXPERIMENTO hasta hoy para test + referencia."""
    equipos = list(dict.fromkeys(EQUIPOS_TEST + [EQUIPO_REFERENCIA_LABORATORIO]))
    desde = FECHA_DESDE_EXPERIMENTO.date()
    hasta = dt.date.today() + dt.timedelta(days=1)   # fin exclusivo -> incluye hoy

    session = requests.Session()
    filas = []
    for codigo in equipos:
        print(f"{codigo}: descargando {desde}..{hasta}")
        for ini, fin in bloques_fechas(desde, hasta):
            registros = descargar_bloque(session, codigo, ini, fin)
            if registros:
                print(f"    {ini}..{fin}: {len(registros)} filas")
            filas.extend(registros)
            time.sleep(PAUSA_ENTRE_LLAMADAS)

    dat = pd.DataFrame(filas)
    if dat.empty:
        raise SystemExit("La API no devolvio datos: se aborta sin tocar el sitio.")
    dat = dat[["codigo_interno", "fecha", COL_PM25, COL_LAT, COL_LON]]
    dat.columns = ["codigo_interno", "fecha", "pm25", "lat", "lon"]
    for c in ("pm25", "lat", "lon"):
        dat[c] = pd.to_numeric(dat[c], errors="coerce")
    dat["fecha"] = pd.to_datetime(dat["fecha"], format="mixed", errors="coerce")
    # 'fecha' ya viene en hora de Chile (confirmado 30-jun-2026): NO convertir.
    print(f"\nTotal: {len(dat)} filas, {dat['codigo_interno'].nunique()} equipos")
    return dat


# ---------------------- Preparacion ----------------------

def preparar(dat):
    ahora_chile = dt.datetime.now(TZ_CHILE).replace(tzinfo=None)

    # Coordenadas: ultima valida por equipo; placeholder = referencia
    validas = dat[dat["lat"].notna() & dat["lon"].notna()
                  & ~((dat["lat"] == 0) & (dat["lon"] == 0))]
    coords = (validas.sort_values(["codigo_interno", "fecha"], ascending=[True, False])
                     .groupby("codigo_interno", as_index=False)
                     .first()[["codigo_interno", "lat", "lon"]])

    ref = coords[coords["codigo_interno"] == EQUIPO_REFERENCIA_LABORATORIO]
    lab_lat = ref["lat"].iloc[0] if not ref.empty else float("nan")
    lab_lon = ref["lon"].iloc[0] if not ref.empty else float("nan")

    maestro = pd.DataFrame({"codigo_interno": EQUIPOS_TEST}).merge(
        coords, on="codigo_interno", how="left")
    sin_coord = maestro["lat"].isna()
    maestro.loc[sin_coord, ["lat", "lon"]] = [lab_lat, lab_lon]
    print(f"Coordenadas: {int((~sin_coord).sum())} reales, {int(sin_coord.sum())} placeholder")

    # Serie PM2.5: redondeo al minuto + rejilla completa con NA explicito
    serie_cruda = dat.loc[dat["codigo_interno"].isin(EQUIPOS_TEST)
                          & (dat["fecha"] >= FECHA_DESDE_EXPERIMENTO)
                          & dat["pm25"].notna(),
                          ["codigo_interno", "fecha", "pm25"]].copy()
    serie_cruda["fecha"] = serie_cruda["fecha"].dt.round("min")
    serie_cruda = (serie_cruda.sort_values(["codigo_interno", "fecha"])
                              .drop_duplicates(["codigo_interno", "fecha"]))

    partes = []
    for cod, g in serie_cruda.groupby("codigo_interno"):
        idx = pd.date_range(g["fecha"].min(), g["fecha"].max(), freq="min")
        pm = g.set_index("fecha")["pm25"].reindex(idx)
        partes.append(pd.DataFrame({"codigo_interno": cod, "fecha": idx, "pm25": pm.values}))
    serie = pd.concat(partes, ignore_index=True)

    # Estado de actividad
    estado = (serie.groupby("codigo_interno", as_index=False)["fecha"]
                   .max().rename(columns={"fecha": "ultima_lectura"}))
    estado["horas"] = (ahora_chile - estado["ultima_lectura"]).dt.total_seconds() / 3600
    estado["estado"] = estado["horas"].map(
        lambda h: "Inactivo" if h > UMBRAL_HORAS_INACTIVO else "Activo")

    maestro = maestro.merge(estado, on="codigo_interno", how="left")
    maestro["estado"] = maestro["estado"].fillna("Sin dato")
    maestro["color_punto"] = maestro["estado"].map(
        {"Activo": "#2ca25f", "Inactivo": "#d73027"}).fillna("#999999")
    maestro["etiqueta_mapa"] = maestro.apply(
        lambda r: f"{r.codigo_interno} \u26a0" if r.estado == "Inactivo" else r.codigo_interno,
        axis=1)

    return maestro, serie, ahora_chile


# ---------------------- HTML ----------------------

PLANTILLA = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Red HIRIPRO - __TEST_ID__</title>
<link href="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.css" rel="stylesheet">
<script src="https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js"></script>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js"></script>
<style>
  html, body { margin:0; padding:0; font-family: sans-serif; }
  #mapa { position:absolute; top:0; bottom:0; width:100%; }
  #panel-grafico {
    position:absolute; top:10px; left:10px; z-index:5;
    background:white; border-radius:8px; box-shadow:0 2px 10px rgba(0,0,0,0.3);
    padding:0; width:450px; min-width:280px; min-height:200px;
    max-width:calc(100vw - 40px); overflow:hidden;
    resize:both;
  }
  #barra-arrastre {
    background:#f0f0f0; padding:4px 10px; cursor:grab; user-select:none;
    border-bottom:1px solid #ddd; border-radius:8px 8px 0 0;
    display:flex; justify-content:space-between; align-items:center;
    font-size:11px; color:#555;
  }
  #barra-arrastre:active { cursor:grabbing; }
  #barra-arrastre .titulo-equipo { font-weight:bold; color:#222; }
  #grafico-equipo { width:100%; height:calc(100% - 30px); min-height:170px; }
  #leyenda {
    position:absolute; bottom:25px; left:10px; z-index:5;
    background:white; border-radius:6px; box-shadow:0 1px 6px rgba(0,0,0,0.3);
    padding:8px 12px; font-size:12px;
  }
  #leyenda .titulo { font-weight:bold; margin-bottom:4px; }
  #leyenda .item { display:flex; align-items:center; gap:6px; margin:2px 0; }
  #leyenda .punto { width:12px; height:12px; border-radius:50%; border:2px solid white;
                     box-shadow:0 0 0 1px rgba(0,0,0,0.2); }
  #actualizado {
    position:absolute; bottom:25px; right:10px; z-index:5;
    background:rgba(255,255,255,0.9); border-radius:6px; padding:4px 10px;
    font-size:11px; color:#444;
  }
</style>
</head>
<body>
<div id="mapa"></div>
<div id="panel-grafico">
  <div id="barra-arrastre"><span class="titulo-equipo" id="titulo-panel">Haz clic en un sensor</span><span>\u2725 arrastra | \u25f2 redimensiona</span></div>
  <div id="grafico-equipo"></div>
</div>
<div id="leyenda">
  <div class="titulo">Estado de transmisi\u00f3n</div>
  <div class="item"><span class="punto" style="background:#2ca25f"></span>Activo</div>
  <div class="item"><span class="punto" style="background:#d73027"></span>Inactivo (&gt;2h sin datos)</div>
</div>
<div id="actualizado">Actualizado: __ACTUALIZADO__ (hora Chile)</div>

<script>
var datosSeries = __SERIES_JSON__;
var rangoXFijo  = __RANGO_X__;
var sensores    = __GEOJSON__;
var equipoInicial = __EQUIPO_INICIAL__;

function actualizarGrafico(cod) {
  if (!datosSeries[cod]) return;
  var d = datosSeries[cod];
  document.getElementById('titulo-panel').textContent =
    cod + '  |  ' + d.estado + '  |  \u00dalt: ' + d.ultima_lectura;
  Plotly.react('grafico-equipo', [{
    x: d.x, y: d.y,
    type: 'scatter', mode: 'lines', connectgaps: false,
    line: {color: 'black', width: 1.2}, name: cod
  }], {
    xaxis: {title: '', type: 'date', range: rangoXFijo},
    yaxis: {title: 'PM2.5 (\u00b5g/m\u00b3)'},
    margin: {t: 10, b: 30, l: 45, r: 10}
  }, {displayModeBar: false, responsive: true});
}

// --- Arrastrar el panel ---
(function() {
  var panel = document.getElementById('panel-grafico');
  var barra = document.getElementById('barra-arrastre');
  var dx = 0, dy = 0, startX = 0, startY = 0, dragging = false;

  barra.addEventListener('mousedown', function(e) {
    dragging = true;
    startX = e.clientX; startY = e.clientY;
    var rect = panel.getBoundingClientRect();
    dx = rect.left; dy = rect.top;
    e.preventDefault();
  });
  document.addEventListener('mousemove', function(e) {
    if (!dragging) return;
    panel.style.left = (dx + e.clientX - startX) + 'px';
    panel.style.top  = (dy + e.clientY - startY) + 'px';
    panel.style.right = 'auto'; panel.style.bottom = 'auto';
  });
  document.addEventListener('mouseup', function() { dragging = false; });

  // touch (movil)
  barra.addEventListener('touchstart', function(e) {
    dragging = true;
    var t = e.touches[0]; startX = t.clientX; startY = t.clientY;
    var rect = panel.getBoundingClientRect();
    dx = rect.left; dy = rect.top;
  }, {passive: true});
  document.addEventListener('touchmove', function(e) {
    if (!dragging) return;
    var t = e.touches[0];
    panel.style.left = (dx + t.clientX - startX) + 'px';
    panel.style.top  = (dy + t.clientY - startY) + 'px';
    panel.style.right = 'auto'; panel.style.bottom = 'auto';
  }, {passive: true});
  document.addEventListener('touchend', function() { dragging = false; });

  // Re-dibujar Plotly cuando se redimensiona el panel
  new ResizeObserver(function() {
    Plotly.Plots.resize('grafico-equipo');
  }).observe(panel);
})();

var mapa = new maplibregl.Map({
  container: 'mapa',
  style: 'https://basemaps.cartocdn.com/gl/voyager-gl-style/style.json',
  bounds: __BOUNDS__,
  fitBoundsOptions: {padding: 80, maxZoom: 15}
});
mapa.addControl(new maplibregl.NavigationControl(), 'top-right');

mapa.on('load', function() {
  mapa.addSource('sensores', {type: 'geojson', data: sensores});
  mapa.addLayer({
    id: 'sensores', type: 'circle', source: 'sensores',
    paint: {
      'circle-color': ['get', 'color_punto'],
      'circle-radius': 16,
      'circle-stroke-color': 'white',
      'circle-stroke-width': 2
    }
  });
  mapa.addLayer({
    id: 'sensores_nombre', type: 'symbol', source: 'sensores',
    layout: {
      'text-field': ['get', 'etiqueta_mapa'],
      'text-size': 12,
      'text-offset': [0, 2],
      'text-allow-overlap': true,
      'text-font': ['Montserrat Regular']
    },
    paint: {'text-color': '#1a1a1a', 'text-halo-color': 'white', 'text-halo-width': 1}
  });

  mapa.on('click', 'sensores', function(e) {
    actualizarGrafico(e.features[0].properties.codigo_interno);
  });
  mapa.on('mouseenter', 'sensores', function() { mapa.getCanvas().style.cursor = 'pointer'; });
  mapa.on('mouseleave', 'sensores', function() { mapa.getCanvas().style.cursor = ''; });
});

actualizarGrafico(equipoInicial);
</script>
</body>
</html>
"""


def generar_html(maestro, serie, ahora_chile):
    rango_x_fijo = [FECHA_DESDE_EXPERIMENTO.strftime(FMT_ISO),
                    ahora_chile.strftime(FMT_ISO)]

    series_js = {}
    for cod, d in serie.groupby("codigo_interno"):
        fila = maestro[maestro["codigo_interno"] == cod].iloc[0]
        ult = fila["ultima_lectura"]
        series_js[cod] = {
            "x": d["fecha"].dt.strftime(FMT_ISO).tolist(),
            "y": [None if pd.isna(v) else float(v) for v in d["pm25"]],
            "estado": fila["estado"],
            "ultima_lectura": ult.strftime("%Y-%m-%d %H:%M") if pd.notna(ult) else "sin dato",
        }

    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {"type": "Point", "coordinates": [r.lon, r.lat]},
                "properties": {
                    "codigo_interno": r.codigo_interno,
                    "color_punto": r.color_punto,
                    "etiqueta_mapa": r.etiqueta_mapa,
                    "estado": r.estado,
                },
            }
            for r in maestro.itertuples()
            if pd.notna(r.lat) and pd.notna(r.lon)
        ],
    }
    if not geojson["features"]:
        raise SystemExit("Ningun equipo tiene coordenada: se aborta sin tocar el sitio.")

    lons = [f["geometry"]["coordinates"][0] for f in geojson["features"]]
    lats = [f["geometry"]["coordinates"][1] for f in geojson["features"]]
    bounds = [[min(lons), min(lats)], [max(lons), max(lats)]]

    html = (PLANTILLA
            .replace("__TEST_ID__", TEST_ID)
            .replace("__ACTUALIZADO__", ahora_chile.strftime("%Y-%m-%d %H:%M"))
            .replace("__SERIES_JSON__", json.dumps(series_js, ensure_ascii=False))
            .replace("__RANGO_X__", json.dumps(rango_x_fijo))
            .replace("__GEOJSON__", json.dumps(geojson, ensure_ascii=False))
            .replace("__EQUIPO_INICIAL__", json.dumps(maestro["codigo_interno"].iloc[0]))
            .replace("__BOUNDS__", json.dumps(bounds)))

    PUBLIC.mkdir(exist_ok=True)
    salida = PUBLIC / "index.html"
    salida.write_text(html, encoding="utf-8")
    print(f"Escrito: {salida} ({salida.stat().st_size / 1024:.0f} KB)")


if __name__ == "__main__":
    dat = descargar_ventana()
    maestro, serie, ahora_chile = preparar(dat)
    print(maestro[["codigo_interno", "estado", "ultima_lectura"]].to_string(index=False))
    generar_html(maestro, serie, ahora_chile)
    print("Listo.")
