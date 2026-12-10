import { useEffect, useRef, useState } from "react";
import { Map as MLMap, NavigationControl, ScaleControl, setWorkerUrl, type GeoJSONSource, type MapLayerMouseEvent, type StyleSpecification } from "maplibre-gl";
import type { Heatmap, MapLayers, VesselState, VizFrame, WhatIf } from "../api/types";
import { KN, project } from "../geo";
// Bundle MapLibre's module worker (and its shared chunk) locally: offline, no CDN.
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";

setWorkerUrl(workerUrl);

// Offline-first style: no glyphs, no sprites. All geometry comes from the backend. An optional online OSM raster
// basemap (visual context only, never used for navigation checks) can be toggled on; the app works without it.
const STYLE: StyleSpecification = {
  version: 8,
  sources: {
    osm: { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"], tileSize: 256, maxzoom: 18,
      attribution: "© OpenStreetMap katkıcıları" },
  },
  layers: [
    { id: "bg", type: "background", paint: { "background-color": "#06090d" } },
    { id: "osm", type: "raster", source: "osm", layout: { visibility: "none" }, paint: { "raster-opacity": 0.45, "raster-saturation": -0.8, "raster-brightness-max": 0.55 } },
  ],
};
const EMPTY: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };
const MAP_LAYERS = ["coverage", "depth", "land", "tss_lane", "tss_separation", "bridge", "obstacle"] as const;
const VECTOR_MIN = 6;

function hull(v: VesselState): GeoJSON.Feature {
  const L = v.dims?.length_m ?? 50, B = v.dims?.beam_m ?? 10;
  const h = v.heading_deg ?? v.cog_deg ?? 0;
  const pts: [number, number][] = [[0, L / 2], [B / 2, L / 4], [B / 2, -L / 2], [-B / 2, -L / 2], [-B / 2, L / 4]];
  const ring = pts.map(([x, y]) => {
    const d = Math.hypot(x, y), a = (Math.atan2(x, y) * 180) / Math.PI + h;
    return project(v.lat, v.lon, a, d);
  });
  ring.push(ring[0]);
  return { type: "Feature", geometry: { type: "Polygon", coordinates: [ring] }, properties: { id: v.vessel_id, own: v.is_own_ship } };
}

function arrowImage(color: string): ImageData {
  const s = 32, c = document.createElement("canvas");
  c.width = c.height = s;
  const g = c.getContext("2d")!;
  g.fillStyle = color; g.strokeStyle = "#06090d"; g.lineWidth = 2;
  g.beginPath(); g.moveTo(16, 2); g.lineTo(27, 29); g.lineTo(16, 23); g.lineTo(5, 29); g.closePath(); g.fill(); g.stroke();
  return g.getImageData(0, 0, s, s);
}

export function MapView({ layers, frame, tracks, selected, onSelect, route, heat, whatif }: {
  layers: MapLayers | null; frame: VizFrame | null; tracks: GeoJSON.FeatureCollection | null;
  selected: string | null; onSelect: (id: string) => void;
  route?: GeoJSON.FeatureCollection | null; heat?: Heatmap | null; whatif?: WhatIf | null;
}) {
  const [basemap, setBasemap] = useState(false);
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MLMap | null>(null);
  const [ready, setReady] = useState(false);
  const fitted = useRef<string | null>(null);

  useEffect(() => {
    const m = new MLMap({ container: el.current!, style: STYLE, center: [29.05, 41.1], zoom: 11, attributionControl: false });
    m.addControl(new NavigationControl({ visualizePitch: true }), "top-right");
    m.addControl(new ScaleControl({ unit: "nautical" }), "bottom-left");
    m.on("load", () => {
      for (const l of MAP_LAYERS) m.addSource(`map-${l}`, { type: "geojson", data: EMPTY });
      for (const s of ["tracks", "hulls", "vessels", "vectors", "cpa", "route", "heat", "whatif"]) m.addSource(s, { type: "geojson", data: EMPTY });
      m.addImage("own", arrowImage("#3dd6d0"));
      m.addImage("tgt", arrowImage("#e8edf2"));
      m.addImage("sel", arrowImage("#ffb547"));
      m.addLayer({ id: "coverage-fill", type: "fill", source: "map-coverage", paint: { "fill-color": "#0b1a2a" } });
      m.addLayer({ id: "coverage-line", type: "line", source: "map-coverage", paint: { "line-color": "#41607e", "line-dasharray": [3, 3], "line-width": 1 } });
      m.addLayer({ id: "depth-fill", type: "fill", source: "map-depth", paint: {
        "fill-color": ["interpolate", ["linear"], ["coalesce", ["get", "depth_m"], 0], 0, "#2a6f8f", 10, "#18506e", 30, "#0f3552", 60, "#0b2740"] } });
      m.addLayer({ id: "land-fill", type: "fill", source: "map-land", paint: { "fill-color": "#1e2520" } });
      m.addLayer({ id: "land-line", type: "line", source: "map-land", paint: { "line-color": "#5b6b58", "line-width": 1 } });
      m.addLayer({ id: "tss-fill", type: "fill", source: "map-tss_lane", paint: { "fill-color": "#7d6bd6", "fill-opacity": 0.08 } });
      m.addLayer({ id: "tss-line", type: "line", source: "map-tss_lane", paint: { "line-color": "#9b8cf0", "line-width": 1, "line-dasharray": [6, 4] } });
      m.addLayer({ id: "sep-fill", type: "fill", source: "map-tss_separation", paint: { "fill-color": "#c25bd6", "fill-opacity": 0.35 } });
      m.addLayer({ id: "bridge-fill", type: "fill", source: "map-bridge", paint: { "fill-color": "#ffb547", "fill-opacity": 0.55 } });
      m.addLayer({ id: "obstacle-fill", type: "fill", source: "map-obstacle", paint: { "fill-color": "#ff4d5e", "fill-opacity": 0.8 } });
      m.addLayer({ id: "heat", type: "circle", source: "heat", paint: {
        "circle-radius": ["interpolate", ["exponential", 2], ["zoom"], 10, 2, 13, 12, 15, 45],
        "circle-color": ["interpolate", ["linear"], ["get", "v"], 0.05, "#1d8f8b", 0.4, "#ffb547", 0.8, "#ff4d5e"],
        "circle-opacity": ["*", 0.5, ["get", "v"]], "circle-blur": 0.8 } });
      m.addLayer({ id: "route", type: "line", source: "route", paint: { "line-color": "#9b8cf0", "line-width": 2, "line-opacity": 0.7, "line-dasharray": [4, 2] } });
      m.addLayer({ id: "whatif", type: "line", source: "whatif", paint: {
        "line-color": ["case", ["get", "base"], "#c7d3de", "#ffb547"], "line-width": 2, "line-dasharray": [1.5, 1.5] } });
      m.addLayer({ id: "tracks", type: "line", source: "tracks", paint: { "line-color": "#6fb7ff", "line-opacity": 0.55, "line-width": 1.2 } });
      m.addLayer({ id: "cpa", type: "line", source: "cpa", paint: { "line-color": "#ffb547", "line-width": 1.5, "line-dasharray": [2, 2] } });
      m.addLayer({ id: "vectors", type: "line", source: "vectors", paint: { "line-color": ["case", ["get", "own"], "#3dd6d0", "#c7d3de"], "line-width": 1.5 } });
      m.addLayer({ id: "hulls", type: "fill", source: "hulls", minzoom: 13, paint: { "fill-color": ["case", ["get", "own"], "#3dd6d0", "#e8edf2"], "fill-opacity": 0.85 } });
      m.addLayer({ id: "vessels", type: "symbol", source: "vessels", maxzoom: 15, layout: {
        "icon-image": ["get", "icon"], "icon-rotate": ["get", "hdg"], "icon-rotation-alignment": "map", "icon-allow-overlap": true, "icon-size": 0.7 } });
      m.on("click", "vessels", (e: MapLayerMouseEvent) => { const id = e.features?.[0]?.properties?.id; if (id) onSelect(String(id)); });
      m.on("click", "hulls", (e: MapLayerMouseEvent) => { const id = e.features?.[0]?.properties?.id; if (id) onSelect(String(id)); });
      for (const l of ["vessels", "hulls"]) {
        m.on("mouseenter", l, () => (m.getCanvas().style.cursor = "pointer"));
        m.on("mouseleave", l, () => (m.getCanvas().style.cursor = ""));
      }
      setReady(true);
    });
    map.current = m;
    return () => { m.remove(); map.current = null; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // static map layers
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    for (const l of MAP_LAYERS) (m.getSource(`map-${l}`) as GeoJSONSource).setData(layers?.layers[l] ?? EMPTY);
    if (layers?.bounds && fitted.current !== layers.dataset_id) {
      const [a, b, c, d] = layers.bounds;
      m.fitBounds([[a, b], [c, d]], { padding: 30, duration: 600 });
      fitted.current = layers.dataset_id;
    }
  }, [layers, ready]);

  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    (m.getSource("tracks") as GeoJSONSource).setData(tracks ?? EMPTY);
  }, [tracks, ready]);

  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    (m.getSource("route") as GeoJSONSource).setData(route ?? EMPTY);
    (m.getSource("heat") as GeoJSONSource).setData(heat ? { type: "FeatureCollection", features: heat.cells.map(([lon, lat, v]) => ({
      type: "Feature", properties: { v }, geometry: { type: "Point", coordinates: [lon, lat] } })) } : EMPTY);
    (m.getSource("whatif") as GeoJSONSource).setData(whatif ? { type: "FeatureCollection", features: whatif.plans.map((p, i) => ({
      type: "Feature", properties: { base: i === 0, label: p.label }, geometry: { type: "LineString", coordinates: p.track } })) } : EMPTY);
  }, [route, heat, whatif, ready]);

  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    m.setLayoutProperty("osm", "visibility", basemap ? "visible" : "none");
  }, [basemap, ready]);

  // dynamic frame
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    const vs = frame?.vessels ?? [];
    (m.getSource("vessels") as GeoJSONSource).setData({ type: "FeatureCollection", features: vs.map((v) => ({
      type: "Feature", geometry: { type: "Point", coordinates: [v.lon, v.lat] },
      properties: { id: v.vessel_id, hdg: v.heading_deg ?? v.cog_deg ?? 0, icon: v.vessel_id === selected ? "sel" : v.is_own_ship ? "own" : "tgt" } })) });
    (m.getSource("hulls") as GeoJSONSource).setData({ type: "FeatureCollection", features: vs.map(hull) });
    (m.getSource("vectors") as GeoJSONSource).setData({ type: "FeatureCollection", features: vs.filter((v) => v.sog_kn && v.cog_deg != null).map((v) => ({
      type: "Feature", properties: { own: v.is_own_ship },
      geometry: { type: "LineString", coordinates: [[v.lon, v.lat], project(v.lat, v.lon, v.cog_deg!, v.sog_kn! * KN * VECTOR_MIN * 60)] } })) });
    const byId = new Map(vs.map((v) => [v.vessel_id, v]));
    (m.getSource("cpa") as GeoJSONSource).setData({ type: "FeatureCollection", features: (frame?.cpa ?? []).filter((c) => c.tcpa_s > 0).flatMap((c) => {
      const o = byId.get(c.own_id), t = byId.get(c.target_id);
      if (!o || !t) return [];
      const po = project(o.lat, o.lon, o.cog_deg ?? 0, (o.sog_kn ?? 0) * KN * c.tcpa_s);
      const pt = project(t.lat, t.lon, t.cog_deg ?? 0, (t.sog_kn ?? 0) * KN * c.tcpa_s);
      return [{ type: "Feature" as const, properties: {}, geometry: { type: "LineString" as const, coordinates: [po, pt] } }];
    }) });
    const own = vs.find((v) => v.is_own_ship) ?? vs[0];
    const key = `frame:${own?.vessel_id}:${frame?.mode}`;
    if (frame && !layers?.bounds && fitted.current !== key && own) {
      m.jumpTo({ center: [own.lon, own.lat], zoom: 13 });
      fitted.current = key;
    }
  }, [frame, selected, ready, layers]);

  return (
    <div className="mapwrap">
      <div ref={el} className="map" />
      {layers?.synthetic && <div className="map-banner">SENTETİK HARİTA · gerçek coğrafya değildir</div>}
      {!layers && <div className="map-banner muted">Resmî harita yok · karaya oturma riski BİLİNMİYOR</div>}
      {frame?.notice && <div className={`notice-banner mode-${frame.mode}`}>{frame.notice}</div>}
      <label className="basemap-toggle" title="Yalnızca görsel bağlam (OpenStreetMap, internet gerekir). Seyir/karaya oturma kontrollerinde KULLANILMAZ.">
        <input type="checkbox" checked={basemap} onChange={(e) => setBasemap(e.target.checked)} /> Çevrimiçi altlık
      </label>
      <div className="legend">
        <div><i className="sw" style={{ background: "#06090d", border: "1px dashed #41607e" }} />Kapsam dışı = BİLİNMİYOR</div>
        <div><i className="sw" style={{ background: "#2a6f8f" }} />Sığ <i className="sw" style={{ background: "#0b2740" }} />Derin</div>
        <div><i className="sw" style={{ background: "#c25bd6" }} />Ayırım bölgesi <i className="sw" style={{ background: "#ffb547" }} />Köprü</div>
        <div><i className="ln" style={{ borderColor: "#3dd6d0" }} />{VECTOR_MIN} dk vektör <i className="ln dash" style={{ borderColor: "#ffb547" }} />CPA hattı</div>
        {route && route.features.length > 0 && <div><i className="ln dash" style={{ borderColor: "#9b8cf0" }} />{String(route.features[0].properties?.label ?? "Rota")}</div>}
        {heat && <div><i className="sw" style={{ background: "linear-gradient(90deg,#1d8f8b,#ffb547,#ff4d5e)" }} />Öngörülen risk alanı ({Math.round(heat.horizon_s / 60)} dk)</div>}
        {whatif && <div><i className="ln dash" style={{ borderColor: "#ffb547" }} />What-if tahmini iz (gerçekleşmedi)</div>}
      </div>
    </div>
  );
}
