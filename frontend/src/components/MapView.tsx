import { useEffect, useRef, useState } from "react";
import {
  AttributionControl, Map as MLMap, Marker, NavigationControl, Popup, ScaleControl, setWorkerUrl,
  type GeoJSONSource, type MapLayerMouseEvent, type StyleSpecification,
} from "maplibre-gl";
import type { AnomalyEvent, Heatmap, MapLayers, RiskLevel, TargetAssessment, VesselState, VizFrame, WhatIf } from "../api/types";
import { api } from "../api/client";
import { fmt, KN, mmss, nm, project } from "../geo";
import { ENC_TR, LEVEL_COLOR, LEVEL_TR, QUALITY_TR, type LayerVis } from "../ui";
// Bundle MapLibre's module worker (and its shared chunk) locally: offline, no CDN.
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";

setWorkerUrl(workerUrl);

// Air-gapped style: no remote tiles, glyphs, sprites or fonts. The illustrative basemap (OSM coastline, bundled in
// the backend) and the OFFICIAL ENC competition map (when an official scenario is shown) are local vector layers.
// Only the official map is used for grounding checks.
const STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: "bg", type: "background", paint: { "background-color": "#06090d" } }],
};
const EMPTY: GeoJSON.FeatureCollection = { type: "FeatureCollection", features: [] };
const MAP_LAYERS = ["coverage", "depth", "shallow", "land", "tss_lane", "tss_separation", "bridge", "obstacle", "tss_arrow", "axis"] as const;
// Resmî ENC derinlik bantları (DRVAL1, m) — 0–10 m sığlık ayrıca kırmızı tonla vurgulanır
export const DEPTH_BANDS: [number, string, string][] = [[10, "#4f9fc0", "10–20 m"], [20, "#2f7ea3", "20–50 m"], [50, "#1d5f82", "50–100 m"], [100, "#123f5c", "100–200 m"]];
const VECTOR_MIN = 6;
const LEVELS: RiskLevel[] = ["critical", "high", "medium", "low", "none", "unknown"];
const RANK: Record<string, number> = { critical: 5, high: 4, medium: 3, low: 2, unknown: 1, none: 0 };
const SEV_COLOR: Record<string, string> = { high: "#ff4d5e", medium: "#ffb547", low: "#6fb7ff" };

// Mühendislik güvenlik alanı (RESMÎ DEĞİL; yasal mesafe değil). Gövde merkezinden: ileri L/2 + max(L/2, 1 dk yol),
// geri 0.75 L, yanlar B/2 + max(B, L/4). Aynı tanım backend/tools/govde_tani.py içindedir.
function domainRect(v: VesselState): GeoJSON.Feature | null {
  const L = v.dims?.length_m, B = v.dims?.beam_m;
  if (!L || !B) return null;
  const h = v.heading_deg ?? v.cog_deg ?? 0;
  const fwd = L / 2 + Math.max(L / 2, 60 * (v.sog_kn ?? 0) * KN), aft = 0.75 * L, side = B / 2 + Math.max(B, L / 4);
  const pts: [number, number][] = [[side, fwd], [side, -aft], [-side, -aft], [-side, fwd]];
  const ring = pts.map(([x, y]) => project(v.lat, v.lon, (Math.atan2(x, y) * 180) / Math.PI + h, Math.hypot(x, y)));
  ring.push(ring[0]);
  return { type: "Feature", geometry: { type: "Polygon", coordinates: [ring] }, properties: { own: v.is_own_ship } };
}

function hull(v: VesselState, level: string, dim: boolean): GeoJSON.Feature {
  const L = v.dims?.length_m ?? 50, B = v.dims?.beam_m ?? 10;
  const h = v.heading_deg ?? v.cog_deg ?? 0;
  const pts: [number, number][] = [[0, L / 2], [B / 2, L / 4], [B / 2, -L / 2], [-B / 2, -L / 2], [-B / 2, L / 4]];
  const ring = pts.map(([x, y]) => project(v.lat, v.lon, (Math.atan2(x, y) * 180) / Math.PI + h, Math.hypot(x, y)));
  ring.push(ring[0]);
  return { type: "Feature", geometry: { type: "Polygon", coordinates: [ring] }, properties: { id: v.vessel_id, own: v.is_own_ship, level, dim } };
}

function circle(lat: number, lon: number, r: number, n = 18): [number, number][] {
  const out: [number, number][] = [];
  for (let i = 0; i <= n; i++) out.push(project(lat, lon, (360 * i) / n, r));
  return out;
}

function arrowImage(color: string, ring = false): ImageData {
  const s = 40, c = document.createElement("canvas");
  c.width = c.height = s;
  const g = c.getContext("2d")!;
  if (ring) { g.strokeStyle = color; g.lineWidth = 2; g.beginPath(); g.arc(20, 20, 18, 0, Math.PI * 2); g.stroke(); }
  g.fillStyle = color; g.strokeStyle = "#06090d"; g.lineWidth = 2;
  g.beginPath(); g.moveTo(20, 6); g.lineTo(30, 33); g.lineTo(20, 27); g.lineTo(10, 33); g.closePath(); g.fill(); g.stroke();
  return g.getImageData(0, 0, s, s);
}

function tipHtml(v: VesselState, a: TargetAssessment | undefined): string {
  const q = v.quality ? QUALITY_TR[v.quality] ?? v.quality : "—";
  const lvl = a ? `<span style="color:${LEVEL_COLOR[a.risk_level]}">${LEVEL_TR[a.risk_level]}</span> (${a.risk_score.toFixed(2)})` : (v.is_own_ship ? "—" : "değerlendirme menzili dışında");
  const rows: [string, string][] = [
    ["Tip / sınıf", `${v.ship_type ?? "—"} · ${v.ship_class ?? "—"}`],
    ["Boy × en", `${fmt(v.dims?.length_m, 0)} × ${fmt(v.dims?.beam_m, 0)} m`],
    ["SOG · COG · Pruva", `${fmt(v.sog_kn)} kn · ${fmt(v.cog_deg, 0)}° · ${fmt(v.heading_deg, 0)}°`],
    ["Veri", `${q}${v.age_s ? ` · ${Math.round(v.age_s)} sn` : ""}`],
  ];
  if (a) {
    rows.push(["Durum", ENC_TR[a.encounter] ?? a.encounter], ["Risk", lvl],
      ["CPA · TCPA", `${fmt(nm(a.cpa_m), 2)} nm · ${a.tcpa_s < 0 ? "açılıyor" : mmss(a.tcpa_s)}`]);
    if (a.predicted_min_dist_m != null) rows.push(["Rota boyunca en yakın", `${Math.round(a.predicted_min_dist_m)} m @ ${mmss(a.predicted_t_min_s ?? 0)}`]);
    if (a.note) rows.push(["Not", a.note]);
  }
  const title = v.is_own_ship ? `KENDİ TANKER · ${v.name ?? v.vessel_id}` : (v.name ?? v.vessel_id);
  return `<div class="tip"><b>${title}</b><table>${rows.map(([k, x]) => `<tr><td>${k}</td><td>${x}</td></tr>`).join("")}</table>
    <div class="dim">Tıklayınca seçilir</div></div>`;
}

export function MapView({ layers, frame, tracks, selected, onSelect, route, heat, whatif, anomalies, vis, setVis, compact }: {
  layers: MapLayers | null; frame: VizFrame | null; tracks: GeoJSON.FeatureCollection | null;
  selected: string | null; onSelect: (id: string) => void;
  route?: GeoJSON.FeatureCollection | null; heat?: Heatmap | null; whatif?: WhatIf | null;
  anomalies?: AnomalyEvent[] | null; vis: LayerVis; setVis: (v: LayerVis) => void; compact?: boolean;
}) {
  const el = useRef<HTMLDivElement>(null);
  const map = useRef<MLMap | null>(null);
  const [ready, setReady] = useState(false);
  const [bmState, setBmState] = useState<"loading" | "ok" | "missing">("loading");
  const [panel, setPanel] = useState(false); void compact;
  const [legendOpen, setLegendOpen] = useState(() => window.innerHeight >= 900);
  const encLabels = useRef<Marker[]>([]);
  const attrib = useRef<AttributionControl | null>(null);
  const officialMap = layers?.dataset_id === "official_enc";
  const fitted = useRef<string | null>(null);
  const labels = useRef<{ m: Marker; minZ: number }[]>([]);
  const ownMarker = useRef<Marker | null>(null);
  const popup = useRef<Popup | null>(null);
  const tipData = useRef<{ vs: Map<string, VesselState>; ass: Map<string, TargetAssessment> }>({ vs: new Map(), ass: new Map() });
  const anomData = useRef<Map<number, AnomalyEvent>>(new Map());

  useEffect(() => {
    const m = new MLMap({ container: el.current!, style: STYLE, center: [29.05, 41.1], zoom: 11, attributionControl: false });
    m.addControl(new NavigationControl({ visualizePitch: true }), "top-right");
    m.addControl(new ScaleControl({ unit: "nautical" }), "bottom-left");
    attrib.current = new AttributionControl({ compact: true, customAttribution: "Kıyı: © OpenStreetMap katkıcıları (ODbL) · görsel altlık, seyir haritası değildir" });
    m.addControl(attrib.current, "bottom-right");
    popup.current = new Popup({ closeButton: false, closeOnClick: false, offset: 14, maxWidth: "320px", className: "vtip" });
    m.on("load", () => {
      for (const l of MAP_LAYERS) m.addSource(`map-${l}`, { type: "geojson", data: EMPTY });
      for (const s of ["bm-land", "bm-bridge", "bm-mark", "tracks", "hulls", "domain", "vessels", "ownpt", "vectors", "cpa", "route", "heat", "whatif",
        "pred-line", "pred-unc", "anom"]) m.addSource(s, { type: "geojson", data: EMPTY });
      m.addImage("own", arrowImage("#3dd6d0", true));
      m.addImage("tss", arrowImage("#b9a9ff"));
      m.addImage("sel", arrowImage("#ffb547", true));
      for (const l of LEVELS) m.addImage(`t-${l}`, arrowImage(LEVEL_COLOR[l]));
      // geographic basemap (visual): water tint + land
      m.addLayer({ id: "bm-water", type: "background", paint: { "background-color": "#081a2b", "background-opacity": 0 } });
      m.addLayer({ id: "bm-land", type: "fill", source: "bm-land", paint: { "fill-color": "#18201d" } });
      m.addLayer({ id: "bm-coast", type: "line", source: "bm-land", paint: { "line-color": "#4d6352", "line-width": 1 } });
      m.addLayer({ id: "bm-bridge", type: "line", source: "bm-bridge", paint: { "line-color": "#ffb547", "line-width": 2.5, "line-opacity": 0.8 } });
      m.addLayer({ id: "bm-mark", type: "circle", source: "bm-mark", minzoom: 11.5, paint: {
        "circle-radius": 3, "circle-color": ["match", ["get", "kind"], "light_major", "#ffe08a", "light_minor", "#ffe08a", "#ff8fa0"],
        "circle-stroke-color": "#06090d", "circle-stroke-width": 1 } });
      m.addLayer({ id: "coverage-fill", type: "fill", source: "map-coverage", paint: { "fill-color": "#0b1a2a" } });
      m.addLayer({ id: "coverage-line", type: "line", source: "map-coverage", paint: { "line-color": "#41607e", "line-dasharray": [3, 3], "line-width": 1 } });
      m.addLayer({ id: "depth-fill", type: "fill", source: "map-depth", filter: ["==", ["geometry-type"], "Polygon"], paint: {
        "fill-color": ["step", ["coalesce", ["get", "depth_m"], 0], "#4f9fc0", 10, "#4f9fc0", 20, "#2f7ea3", 50, "#1d5f82", 100, "#123f5c"] } });
      m.addLayer({ id: "depth-line", type: "line", source: "map-depth", paint: { "line-color": "#8cc7e0", "line-width": 0.4, "line-opacity": 0.35 } });
      m.addLayer({ id: "shallow-fill", type: "fill", source: "map-shallow", filter: ["==", ["geometry-type"], "Polygon"], paint: { "fill-color": "#e2553f", "fill-opacity": 0.55 } });
      m.addLayer({ id: "shallow-line", type: "line", source: "map-shallow", paint: { "line-color": "#ff8a6b", "line-width": 1.2, "line-opacity": 0.95 } });
      m.addLayer({ id: "land-fill", type: "fill", source: "map-land", paint: { "fill-color": "#4a5a3f" } });
      m.addLayer({ id: "land-line", type: "line", source: "map-land", paint: { "line-color": "#c9d6b0", "line-width": 1.2 } });
      m.addLayer({ id: "axis-line", type: "line", source: "map-axis", paint: { "line-color": "#f2f5f7", "line-width": 1.2, "line-opacity": 0.6, "line-dasharray": [4, 3] } });
      m.addLayer({ id: "tss-fill", type: "fill", source: "map-tss_lane", paint: { "fill-color": "#7d6bd6", "fill-opacity": 0.08 } });
      m.addLayer({ id: "tss-line", type: "line", source: "map-tss_lane", paint: { "line-color": "#9b8cf0", "line-width": 1, "line-dasharray": [6, 4] } });
      m.addLayer({ id: "sep-fill", type: "fill", source: "map-tss_separation", paint: { "fill-color": "#c25bd6", "fill-opacity": 0.35 } });
      m.addLayer({ id: "bridge-fill", type: "fill", source: "map-bridge", filter: ["==", ["geometry-type"], "Polygon"], paint: { "fill-color": "#ffb547", "fill-opacity": 0.45 } });
      m.addLayer({ id: "bridge-outline", type: "line", source: "map-bridge", filter: ["==", ["geometry-type"], "Polygon"], paint: { "line-color": "#ffd38a", "line-width": 1.5 } });
      m.addLayer({ id: "bridge-line", type: "line", source: "map-bridge", filter: ["==", ["geometry-type"], "LineString"], paint: { "line-color": "#ffb547", "line-width": 3, "line-opacity": 0.85 } });
      m.addLayer({ id: "obstacle-fill", type: "fill", source: "map-obstacle", filter: ["==", ["geometry-type"], "Polygon"], paint: { "fill-color": "#ff4d5e", "fill-opacity": 0.8 } });
      m.addLayer({ id: "obstacle-pt", type: "circle", source: "map-obstacle", filter: ["==", ["geometry-type"], "Point"], paint: {
        "circle-radius": 5, "circle-color": "#ff4d5e", "circle-stroke-color": "#ffffff", "circle-stroke-width": 1.5 } });
      m.addLayer({ id: "tss-arrow", type: "symbol", source: "map-tss_arrow", layout: { "icon-image": "tss", "icon-size": 0.55,
        "icon-rotate": ["get", "orient"], "icon-rotation-alignment": "map", "icon-allow-overlap": true } });
      m.addLayer({ id: "heat", type: "circle", source: "heat", paint: {
        "circle-radius": ["interpolate", ["exponential", 2], ["zoom"], 10, 2, 13, 12, 15, 45],
        "circle-color": ["interpolate", ["linear"], ["get", "v"], 0.05, "#1d8f8b", 0.4, "#ffb547", 0.8, "#ff4d5e"],
        "circle-opacity": ["*", 0.5, ["get", "v"]], "circle-blur": 0.8 } });
      m.addLayer({ id: "corridor", type: "fill", source: "route", filter: ["==", ["get", "kind"], "corridor"], paint: { "fill-color": "#3dd6d0", "fill-opacity": 0.07 } });
      m.addLayer({ id: "corridor-line", type: "line", source: "route", filter: ["==", ["get", "kind"], "corridor"], paint: { "line-color": "#3dd6d0", "line-opacity": 0.35, "line-width": 1, "line-dasharray": [2, 3] } });
      m.addLayer({ id: "route", type: "line", source: "route", filter: ["==", ["get", "kind"], "route"], paint: { "line-color": "#9b8cf0", "line-width": 2, "line-opacity": 0.7, "line-dasharray": [4, 2] } });
      m.addLayer({ id: "whatif", type: "line", source: "whatif", paint: {
        "line-color": ["case", ["get", "base"], "#c7d3de", "#ffb547"], "line-width": 2, "line-dasharray": [1.5, 1.5] } });
      m.addLayer({ id: "tracks", type: "line", source: "tracks", paint: {
        "line-color": ["match", ["get", "kind"], "done", "#3dd6d0", "pred", "#ffb547", "#6fb7ff"],
        "line-opacity": ["match", ["get", "kind"], "planned", 0.35, 0.9], "line-width": ["match", ["get", "kind"], "done", 2.4, "pred", 2, 1.2] } });
      m.addLayer({ id: "pred-unc", type: "fill", source: "pred-unc", paint: { "fill-color": ["get", "color"], "fill-opacity": 0.07 } });
      m.addLayer({ id: "pred-unc-line", type: "line", source: "pred-unc", paint: { "line-color": ["get", "color"], "line-opacity": 0.25, "line-width": 0.8 } });
      m.addLayer({ id: "pred-line", type: "line", source: "pred-line", paint: { "line-color": ["get", "color"], "line-width": 1.6, "line-opacity": 0.85, "line-dasharray": [1, 1.5] } });
      m.addLayer({ id: "cpa", type: "line", source: "cpa", paint: { "line-color": ["get", "color"], "line-width": 1.6, "line-dasharray": [2, 2] } });
      m.addLayer({ id: "cpa-pt", type: "circle", source: "cpa", filter: ["==", ["geometry-type"], "Point"], paint: { "circle-radius": 3, "circle-color": ["get", "color"] } });
      m.addLayer({ id: "vectors", type: "line", source: "vectors", paint: { "line-color": ["case", ["get", "own"], "#3dd6d0", ["get", "color"]], "line-width": 1.5,
        "line-opacity": ["case", ["get", "dim"], 0.25, 0.9] } });
      m.addLayer({ id: "anom", type: "circle", source: "anom", paint: { "circle-radius": 6, "circle-color": "rgba(0,0,0,0)",
        "circle-stroke-color": ["get", "color"], "circle-stroke-width": 2 } });
      m.addLayer({ id: "own-halo", type: "circle", source: "ownpt", paint: { "circle-radius": 26, "circle-color": "#3dd6d0", "circle-opacity": 0.12,
        "circle-stroke-color": "#3dd6d0", "circle-stroke-width": 2, "circle-stroke-opacity": 0.9 } });
      m.addLayer({ id: "domain", type: "line", source: "domain", minzoom: 12, paint: { "line-color": ["case", ["get", "own"], "#3dd6d0", "#c7d3de"],
        "line-width": 1.3, "line-dasharray": [3, 2], "line-opacity": 0.85 } });
      m.addLayer({ id: "hulls", type: "fill", source: "hulls", minzoom: 12, paint: {
        "fill-color": ["case", ["get", "own"], "#3dd6d0", ["match", ["get", "level"], "critical", LEVEL_COLOR.critical, "high", LEVEL_COLOR.high,
          "medium", LEVEL_COLOR.medium, "low", LEVEL_COLOR.low, "unknown", LEVEL_COLOR.unknown, "#c7d3de"]],
        "fill-opacity": ["case", ["get", "dim"], 0.3, 0.9] } });
      m.addLayer({ id: "vessels", type: "symbol", source: "vessels", maxzoom: 13, layout: {
        "icon-image": ["get", "icon"], "icon-rotate": ["get", "hdg"], "icon-rotation-alignment": "map", "icon-allow-overlap": true,
        "icon-size": ["case", ["get", "own"], 0.9, ["get", "big"], 0.75, 0.6], "symbol-sort-key": ["get", "rank"] },
        paint: { "icon-opacity": ["case", ["get", "dim"], 0.3, 1] } });
      const pick = (e: MapLayerMouseEvent) => { const id = e.features?.[0]?.properties?.id; if (id) onSelect(String(id)); };
      for (const l of ["vessels", "hulls"]) {
        m.on("click", l, pick);
        m.on("mousemove", l, (e: MapLayerMouseEvent) => {
          m.getCanvas().style.cursor = "pointer";
          const id = String(e.features?.[0]?.properties?.id ?? "");
          const v = tipData.current.vs.get(id);
          if (v) popup.current!.setLngLat([v.lon, v.lat]).setHTML(tipHtml(v, tipData.current.ass.get(id))).addTo(m);
        });
        m.on("mouseleave", l, () => { m.getCanvas().style.cursor = ""; popup.current!.remove(); });
      }
      m.on("click", "anom", (e: MapLayerMouseEvent) => {
        const a = anomData.current.get(Number(e.features?.[0]?.properties?.k));
        if (!a || a.lat == null || a.lon == null) return;
        new Popup({ offset: 10, maxWidth: "320px", className: "vtip" }).setLngLat([a.lon, a.lat]).setHTML(
          `<div class="tip"><b>ANOMALİ · ${a.type}</b><div>${a.rule}</div><div class="mono">#${a.track_id} · ${a.detail}</div>
           <div class="dim">${a.t_start ? new Date(a.t_start * 1000).toISOString().slice(11, 19) : "—"}Z · kural tabanlı, olasılık değil</div></div>`).addTo(m);
      });
      m.on("mouseenter", "anom", () => (m.getCanvas().style.cursor = "pointer"));
      m.on("mouseleave", "anom", () => (m.getCanvas().style.cursor = ""));
      const zoomLabels = () => { const z = m.getZoom(); for (const l of labels.current) l.m.getElement().style.display = z >= l.minZ ? "" : "none"; };
      m.on("zoomend", zoomLabels);
      // offline geographic basemap from the backend (bundled OSM extract)
      api.basemap().then((fc) => {
        const land = fc.features.filter((f) => f.properties?.layer === "land");
        (m.getSource("bm-land") as GeoJSONSource).setData({ type: "FeatureCollection", features: land });
        (m.getSource("bm-bridge") as GeoJSONSource).setData({ type: "FeatureCollection", features: fc.features.filter((f) => f.properties?.layer === "bridge") });
        (m.getSource("bm-mark") as GeoJSONSource).setData({ type: "FeatureCollection", features: fc.features.filter((f) => f.properties?.layer === "seamark") });
        for (const f of fc.features) {
          const p = f.properties ?? {};
          if (p.layer !== "place" && p.layer !== "bridge") continue;
          let ll: [number, number];
          if (f.geometry.type === "Point") ll = f.geometry.coordinates as [number, number];
          else if (f.geometry.type === "LineString") { const c = f.geometry.coordinates; ll = c[Math.floor(c.length / 2)] as [number, number]; }
          else if (f.geometry.type === "MultiLineString") { const c = f.geometry.coordinates[0]; ll = c[Math.floor(c.length / 2)] as [number, number]; }
          else continue;
          const e = document.createElement("div");
          e.className = p.layer === "bridge" ? "maplabel bridge osm" : `maplabel ${p.place}`;
          e.textContent = p.layer === "bridge" ? `⌇ ${p.name}` : String(p.name);
          const minZ = p.layer === "bridge" ? 11 : p.place === "city" ? 9 : p.place === "town" ? 10.5 : p.place === "village" ? 12 : 13.5;
          labels.current.push({ m: new Marker({ element: e }).setLngLat(ll).addTo(m), minZ });
        }
        zoomLabels();
        m.setPaintProperty("bm-water", "background-opacity", 1);
        setBmState("ok");
      }).catch(() => setBmState("missing"));
      setReady(true);
    });
    map.current = m;
    return () => { for (const l of labels.current) l.m.remove(); labels.current = []; m.remove(); map.current = null; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // layer visibility
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    const set = (ids: string[], on: boolean) => ids.forEach((id) => m.getLayer(id) && m.setLayoutProperty(id, "visibility", on ? "visible" : "none"));
    // never draw the OSM coastline under a SYNTHETIC map, nor in the official workspace (competition data only)
    const noOsm = !!layers?.synthetic || layers?.dataset_id === "official_enc";
    const coast = vis.coast && !noOsm;
    set(["bm-water", "bm-land", "bm-coast"], coast);
    set(["bm-bridge", "bm-mark"], vis.marks && !noOsm);
    set(["route"], vis.route);
    set(["corridor", "corridor-line"], vis.corridor);
    set(["pred-line", "pred-unc", "pred-unc-line"], vis.predictions);
    set(["cpa", "cpa-pt"], vis.cpa);
    set(["vectors"], vis.vectors);
    set(["anom"], vis.anomalies);
    set(["tracks"], vis.tracks);
    // Yer adları (OSM, ODbL) resmî modda da gösterilebilir: yalnız görsel yönlendirme; model girdisine ve güvenlik
    // hesaplarına girmez. OSM köprü adları resmî modda gizli (ENC köprü etiketleri kullanılır).
    const lab = vis.labels && (coast || layers?.dataset_id === "official_enc");
    for (const l of labels.current) {
      const el = l.m.getElement();
      el.style.visibility = lab && !(noOsm && el.classList.contains("osm")) ? "" : "hidden";
    }
  }, [vis, ready, layers?.synthetic, layers?.dataset_id, bmState]);

  // OSM attribution only while the OSM basemap is shown (official workspace = competition data only)
  useEffect(() => {
    const m = map.current, a = attrib.current;
    if (!m || !a) return;
    const want = !layers?.synthetic && (!officialMap || vis.labels);   // ODbL: yer adları görünürken atıf zorunlu
    if (want && !m.hasControl(a)) m.addControl(a, "bottom-right");
    if (!want && m.hasControl(a)) m.removeControl(a);
  }, [officialMap, layers?.synthetic, ready, vis.labels]);

  // static map layers (synthetic/official chart)
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    for (const l of MAP_LAYERS) (m.getSource(`map-${l}`) as GeoJSONSource).setData(layers?.layers[l] ?? EMPTY);
    // köprü VERCLR etiketleri (yalnızca haritada VERCLR değeri olan köprüler)
    for (const mk of encLabels.current) mk.remove();
    encLabels.current = [];
    for (const f of layers?.layers.bridge?.features ?? []) {
      const et = f.properties?.etiket;
      if (!et || f.geometry.type !== "Polygon") continue;
      const ring = (f.geometry as GeoJSON.Polygon).coordinates[0];
      const lon = ring.reduce((a, c) => a + c[0], 0) / ring.length, lat = ring.reduce((a, c) => a + c[1], 0) / ring.length;
      const e = document.createElement("div");
      e.className = "maplabel bridge enc"; e.textContent = `⌇ ${String(et).split(" (düşey")[0]}`;
      e.title = "Resmî ENC BRIDGE nesnesi. VERCLR = düşey açıklık (m), köprünün toplam yüksekliği değildir. Ad, poligonun konumuna göre eşlendi (ENC'de ad alanı yok). Köprü ayağı geometrisi haritada yok. Tankerin hava çekimi pakette yok: uygunluk değerlendirilemez.";
      encLabels.current.push(new Marker({ element: e }).setLngLat([lon, lat]).addTo(m));
    }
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
    anomData.current = new Map((anomalies ?? []).map((a, k) => [k, a]));
    (m.getSource("anom") as GeoJSONSource).setData({ type: "FeatureCollection", features: (anomalies ?? []).flatMap((a, k) =>
      a.lat == null || a.lon == null ? [] : [{ type: "Feature" as const, properties: { k, color: SEV_COLOR[a.severity] ?? "#6fb7ff" },
        geometry: { type: "Point" as const, coordinates: [a.lon, a.lat] } }]) });
  }, [anomalies, ready]);

  // dynamic frame
  useEffect(() => {
    const m = map.current;
    if (!m || !ready) return;
    const vs = frame?.vessels ?? [];
    const ass = new Map((frame?.assessments ?? []).map((a) => [a.target_id, a]));
    tipData.current = { vs: new Map(vs.map((v) => [v.vessel_id, v])), ass };
    const own = vs.find((v) => v.is_own_ship) ?? null;
    const levelOf = (v: VesselState) => (v.is_own_ship ? "own" : ass.get(v.vessel_id)?.risk_level ?? "none");
    const dimOf = (v: VesselState) => vis.dim && !v.is_own_ship && v.vessel_id !== selected && RANK[levelOf(v)] <= 1;
    (m.getSource("vessels") as GeoJSONSource).setData({ type: "FeatureCollection", features: vs.map((v) => {
      const lv = levelOf(v);
      return { type: "Feature", geometry: { type: "Point", coordinates: [v.lon, v.lat] },
        properties: { id: v.vessel_id, hdg: v.heading_deg ?? v.cog_deg ?? 0, own: v.is_own_ship, dim: dimOf(v), big: RANK[lv] >= 3,
          rank: v.is_own_ship ? 100 : RANK[lv] ?? 0, icon: v.vessel_id === selected && !v.is_own_ship ? "sel" : v.is_own_ship ? "own" : `t-${lv}` } };
    }) });
    (m.getSource("ownpt") as GeoJSONSource).setData(own ? { type: "FeatureCollection", features: [{ type: "Feature", properties: {},
      geometry: { type: "Point", coordinates: [own.lon, own.lat] } }] } : EMPTY);
    (m.getSource("hulls") as GeoJSONSource).setData({ type: "FeatureCollection", features: vs.map((v) => hull(v, levelOf(v), dimOf(v))) });
    // güvenlik alanı: kendi gemi + yakın (≤ 1 nm) boyutu bilinen hedefler; kalabalığı azaltmak için uzaktakiler çizilmez
    const near = (v: VesselState) => v.is_own_ship || (!!own && Math.hypot((v.lat - own.lat) * 111320, (v.lon - own.lon) * 111320 * Math.cos((own.lat * Math.PI) / 180)) < 1852);
    (m.getSource("domain") as GeoJSONSource).setData({ type: "FeatureCollection", features: vis.domain ? vs.filter(near).map(domainRect).filter((f): f is GeoJSON.Feature => !!f) : [] });
    (m.getSource("vectors") as GeoJSONSource).setData({ type: "FeatureCollection", features: vs.filter((v) => v.sog_kn && v.cog_deg != null).map((v) => ({
      type: "Feature", properties: { own: v.is_own_ship, dim: dimOf(v), color: LEVEL_COLOR[(levelOf(v) as RiskLevel)] ?? "#c7d3de" },
      geometry: { type: "LineString", coordinates: [[v.lon, v.lat], project(v.lat, v.lon, v.cog_deg!, v.sog_kn! * KN * VECTOR_MIN * 60)] } })) });
    // CPA lines: only risky targets (medium+) unless "all" is chosen; at most 6, highest risk first
    const byId = tipData.current.vs;
    const cpaRows = (frame?.assessments ?? []).filter((a) => a.tcpa_s > 0 && (vis.cpaAll || RANK[a.risk_level] >= 3))
      .sort((a, b) => b.risk_score - a.risk_score).slice(0, vis.cpaAll ? 30 : 6);
    (m.getSource("cpa") as GeoJSONSource).setData({ type: "FeatureCollection", features: cpaRows.flatMap((a) => {
      const t = byId.get(a.target_id);
      if (!own || !t) return [];
      const po = project(own.lat, own.lon, own.cog_deg ?? own.heading_deg ?? 0, (own.sog_kn ?? 0) * KN * a.tcpa_s);
      const pt = project(t.lat, t.lon, t.cog_deg ?? 0, (t.sog_kn ?? 0) * KN * a.tcpa_s);
      const color = LEVEL_COLOR[a.risk_level];
      return [{ type: "Feature" as const, properties: { color }, geometry: { type: "LineString" as const, coordinates: [po, pt] } },
        { type: "Feature" as const, properties: { color }, geometry: { type: "Point" as const, coordinates: po } },
        { type: "Feature" as const, properties: { color }, geometry: { type: "Point" as const, coordinates: pt } }];
    }) });
    // predictions + assumed uncertainty (circles every 2 min)
    const preds = frame?.predictions ?? [];
    (m.getSource("pred-line") as GeoJSONSource).setData({ type: "FeatureCollection", features: preds.map((p) => ({
      type: "Feature", properties: { color: p.kind === "own" ? "#3dd6d0" : LEVEL_COLOR[p.level ?? "none"] },
      geometry: { type: "LineString", coordinates: p.pts.map(([la, lo]) => [lo, la]) } })) });
    (m.getSource("pred-unc") as GeoJSONSource).setData({ type: "FeatureCollection", features: preds.flatMap((p) =>
      p.pts.filter(([, , tau]) => tau > 0 && tau % 120 === 0).map(([la, lo, , r]) => ({ type: "Feature" as const,
        properties: { color: p.kind === "own" ? "#3dd6d0" : LEVEL_COLOR[p.level ?? "none"] },
        geometry: { type: "Polygon" as const, coordinates: [circle(la, lo, r)] } }))) });
    // own label + camera
    if (own) {
      if (!ownMarker.current) {
        const e = document.createElement("div");
        e.className = "own-label";
        ownMarker.current = new Marker({ element: e, anchor: "left", offset: [22, 0] }).setLngLat([own.lon, own.lat]).addTo(m);
      }
      ownMarker.current.getElement().textContent = `KENDİ TANKER · ${own.name ?? own.vessel_id}`;
      ownMarker.current.setLngLat([own.lon, own.lat]);
      if (vis.follow) m.easeTo({ center: [own.lon, own.lat], duration: 250 });
    } else if (ownMarker.current) { ownMarker.current.remove(); ownMarker.current = null; }
    const key = `frame:${own?.vessel_id}:${frame?.mode}`;
    if (frame && !layers?.bounds && fitted.current !== key && own) {
      m.jumpTo({ center: [own.lon, own.lat], zoom: 13 });
      fitted.current = key;
    }
  }, [frame, selected, ready, layers, vis]);

  const fitRoute = () => {
    const m = map.current;
    const ln = route?.features.find((f) => f.properties?.kind === "route");
    if (!m || !ln || ln.geometry.type !== "LineString") return;
    const c = ln.geometry.coordinates as [number, number][];
    const xs = c.map((p) => p[0]), ys = c.map((p) => p[1]);
    m.fitBounds([[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]], { padding: 50, duration: 700 });
  };
  const gotoOwn = () => {
    const own = frame?.vessels.find((v) => v.is_own_ship);
    if (own && map.current) map.current.flyTo({ center: [own.lon, own.lat], zoom: 14, duration: 700 });
  };
  const T = (k: keyof LayerVis, label: string, tip: string) => (
    <label className="chk" title={tip}><input type="checkbox" checked={vis[k]} onChange={(e) => setVis({ ...vis, [k]: e.target.checked })} />{label}</label>);

  return (
    <div className="mapwrap">
      <div ref={el} className="map" />
      {layers?.synthetic && <div className="map-banner">SENTETİK HARİTA · gerçek coğrafya değildir (gerçek kıyı çizgisi gizlendi)</div>}
      {!layers && <div className="map-banner muted" title="OSM kıyı çizgisi yalnızca kara temasını gösterir; derinlik, sığlık ve iskele/engel verisi yoktur">
        {bmState === "ok" ? "Görsel kıyı altlığı (OSM) · resmî seyir haritası değil · derinlik BİLİNMİYOR" : bmState === "missing" ? "Kıyı altlığı yok · karaya oturma riski BİLİNMİYOR" : "Kıyı altlığı yükleniyor…"}</div>}
      {layers?.dataset_id === "official_enc" && <div className="map-banner muted enc-banner" title="Resmî yarışma haritası (ENC tabanlı simülasyon haritası, 1:22.000). Karaya oturma metriği bu haritayla resmî yardımcı (HaritaKontrol) üzerinden hesaplanır. Resmî modda OSM ve çevrim içi servis kullanılmaz.">
        RESMİ ENC HARİTASI 1:22.000 · <span style={{ color: "#e08a4a" }}>turuncu</span> = resmî karaya oturma alanı (kara / DRVAL2 ≤ 10 m) · mor = trafik ayırım · kesikli = kapsam sınırı · yalnız yarışma verisi</div>}
      {frame?.notice && <div className={`notice-banner mode-${frame.mode}`}>{frame.notice}</div>}
      <div className="mapctl">
        <div className="mapctl-btns">
          <button className={vis.follow ? "primary" : ""} disabled={!frame} onClick={() => setVis({ ...vis, follow: !vis.follow })}
            title="Kendi tankeri her karede ekranın ortasında tutar">◎ Takip</button>
          <button disabled={!frame} onClick={gotoOwn} title="Kendi tankere yakınlaş">⌖ Gemiye git</button>
          <button disabled={!route?.features.length} onClick={fitRoute} title="Tüm rotayı ekrana sığdır">⤢ Rotayı sığdır</button>
          <button onClick={() => setPanel((x) => !x)} title="Harita katmanlarını aç/kapat">☰ Katmanlar</button>
        </div>
        {panel && (
          <div className="layers">
            <b className="lbl">COĞRAFYA</b>
            {T("coast", "Kıyı çizgisi / kara", "OpenStreetMap kıyı çizgisi (çevrimdışı paket). Görsel amaçlı; derinlik içermez.")}
            {T("labels", "Yer adları", "OSM yer adları (yakınlaştıkça mahalle adları görünür)")}
            {T("marks", "Köprü ve deniz işaretleri", "OSM köprüleri (turuncu) ve fener/şamandıra noktaları")}
            <b className="lbl">SEYİR</b>
            {T("route", "Rota / geçiş planı", "Gerçek veride kayıtlı iz geçiş planı olarak kullanılır")}
            {T("corridor", "Emniyet koridoru", "Kayıtlı geçişin ±200 m çevresi. Dışı haritasız ve BİLİNMİYOR; içi de sertifikalı güvenli değildir")}
            {T("predictions", "Tahmini iz + belirsizlik", "10 dk'lık tahmin; halkalar 2 dk aralıklı varsayılan konum belirsizliği")}
            {T("cpa", "CPA hatları (riskli)", "En yakın geçiş anındaki iki konumu birleştirir; yalnız ORTA ve üstü riskli en fazla 6 hedef")}
            {T("cpaAll", "Tüm CPA hatları", "Risk seviyesinden bağımsız tüm yaklaşan hedefler (kalabalık olabilir)")}
            {T("vectors", `${VECTOR_MIN} dk hız vektörleri`, `Her geminin ${VECTOR_MIN} dakika sonraki konumunu gösteren çizgi (sabit rota/hız)`)}
            {T("domain", "Dikdörtgen güvenlik alanı", "Gövde (dolu) gerçek boy × genişlikte, pruva yönüne döndürülmüş. Kesikli dikdörtgen = mühendislik güvenlik alanı: ileri L/2+max(L/2, 1 dk yol), geri 0,75L, yanlar B/2+max(B, L/4). Resmî 50 m çarpışma kuralı DEĞİLDİR; yasal mesafe iddiası yoktur. Anten ofseti veride yok: referans = gövde merkezi.")}
            {T("dim", "İlgisiz hedefleri soluklaştır", "Risk taşımayan hedefler soluk çizilir")}
            {T("anomalies", "Anomaliler", "Kural tabanlı AIS anomalileri (Anomali sekmesinden yüklenir)")}
            {T("tracks", "Yüklenen izler", "Veri sekmesinden gösterilen AIS izleri")}
          </div>
        )}
      </div>
      <button className={`legend-toggle ${legendOpen ? "open" : ""}`} onClick={() => setLegendOpen((x) => !x)} title="Harita lejantını aç/kapat">
        {legendOpen ? "Lejant ▾" : "Lejant ▸"}</button>
      {legendOpen && <div className="legend">
        <div><i className="sw ring" style={{ borderColor: "#3dd6d0" }} />Kendi tanker <i className="sw" style={{ background: "#ffb547" }} />Seçili hedef</div>
        {vis.domain && <div title="Yakınlaştırınca (zoom ≥ 12) gemiler gerçek boy × genişlikte gövde olarak çizilir"><i className="ln dash" style={{ borderColor: "#3dd6d0" }} />Güvenlik alanı (mühendislik, resmî değil) · dolu şekil = gerçek ölçekli gövde</div>}
        {officialMap && <>
          <div className="legend-h">Resmî ENC haritası (1:22.000)</div>
          <div><i className="sw" style={{ background: "#4a5a3f", border: "1px solid #c9d6b0" }} />Kara (LNDARE) <i className="sw" style={{ background: "#e2553f" }} />Derinlik 0–10 m = karaya oturma</div>
          <div>{DEPTH_BANDS.map(([, c, l]) => <span key={l}><i className="sw" style={{ background: c }} />{l} </span>)}</div>
          <div><i className="sw" style={{ background: "#ffb547" }} />Köprü (BRIDGE, VERCLR m) <i className="sw" style={{ background: "#ff4d5e", borderRadius: 8 }} />Sabit engel (LNDARE nokta)</div>
          <div><i className="ln dash" style={{ borderColor: "#9b8cf0" }} />Trafik şeridi (TSSLPT) · ▲ ORIENT yönü <i className="sw" style={{ background: "#c25bd6" }} />Ayırım bölgesi</div>
          <div><i className="ln dash" style={{ borderColor: "#f2f5f7" }} />Referans eksen (s, e) <i className="ln dash" style={{ borderColor: "#41607e" }} />Harita kapsamı</div>
        </>}
        <div>{(["critical", "high", "medium", "low", "none"] as RiskLevel[]).map((l) => <span key={l}><i className="sw" style={{ background: LEVEL_COLOR[l] }} />{LEVEL_TR[l]} </span>)}</div>
        <div><i className="ln" style={{ borderColor: "#3dd6d0" }} />{VECTOR_MIN} dk vektör <i className="ln dash" style={{ borderColor: "#ffb547" }} />CPA hattı</div>
        {vis.predictions && <div><i className="ln dash" style={{ borderColor: "#3dd6d0" }} />Tahmini iz · halkalar = belirsizlik (varsayım)</div>}
        {route && route.features.length > 0 && <div><i className="ln dash" style={{ borderColor: "#9b8cf0" }} />{String(route.features[0].properties?.label ?? "Rota")}</div>}
        {heat && <div><i className="sw" style={{ background: "linear-gradient(90deg,#1d8f8b,#ffb547,#ff4d5e)" }} />Öngörülen risk alanı ({Math.round(heat.horizon_s / 60)} dk)</div>}
        {whatif && <div><i className="ln dash" style={{ borderColor: "#ffb547" }} />What-if tahmini iz (gerçekleşmedi)</div>}
        {anomalies && anomalies.length > 0 && vis.anomalies && <div><i className="sw ring" style={{ borderColor: "#ff4d5e" }} />Anomali (yüksek/orta/düşük)</div>}
      </div>}
    </div>
  );
}
