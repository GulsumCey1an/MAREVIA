import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api/client";
import type { DataOrigin, Health, MapLayers, VizFrame } from "./api/types";
import { TopBar } from "./components/TopBar";
import { DatasetPanel } from "./components/DatasetPanel";
import { ScenarioPanel } from "./components/ScenarioPanel";
import { MapView } from "./components/MapView";
import { SimControls } from "./components/SimControls";
import { VesselPanel } from "./components/VesselPanel";
import { RiskPanel } from "./components/RiskPanel";
import { BridgeView } from "./components/BridgeView";

export interface Toast { id: number; kind: "error" | "info"; text: string; }

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthErr, setHealthErr] = useState<string | null>(null);
  const [frame, setFrame] = useState<VizFrame | null>(null);
  const [mapLayers, setMapLayers] = useState<MapLayers | null>(null);
  const [tracks, setTracks] = useState<{ label: string; origin: DataOrigin; fc: GeoJSON.FeatureCollection } | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [tab, setTab] = useState<"data" | "scenario">("scenario");
  const tid = useRef(0);

  const notify = useCallback((kind: Toast["kind"], text: string) => {
    const id = ++tid.current;
    setToasts((t) => [...t.slice(-3), { id, kind, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === "error" ? 8000 : 4000);
  }, []);
  const onError = useCallback((e: unknown) => notify("error", e instanceof ApiError ? `${e.status || "NET"} · ${e.message}` : String(e)), [notify]);

  // health polling
  useEffect(() => {
    let alive = true;
    const tick = () => api.health().then((h) => { if (alive) { setHealth(h); setHealthErr(null); } })
      .catch((e) => { if (alive) { setHealth(null); setHealthErr(e instanceof ApiError ? e.message : String(e)); } });
    tick();
    const h = setInterval(tick, 10000);
    return () => { alive = false; clearInterval(h); };
  }, []);

  // restore an active backend session after a page reload
  useEffect(() => {
    api.health().then(async (h) => {
      if (!h.session) return;
      setFrame(await api.frame());
      if (h.session_map) setMapLayers(await api.mapLayers(h.session_map));
    }).catch(() => { /* health indicator reports connectivity */ });
  }, []);

  // frame polling while running
  const running = frame?.clock.status === "running";
  useEffect(() => {
    if (!running) return;
    let alive = true;
    const h = setInterval(() => {
      api.frame().then((f) => alive && setFrame(f)).catch((e) => { if (alive) onError(e); });
    }, 200);
    return () => { alive = false; clearInterval(h); };
  }, [running, onError]);

  const showMap = useCallback(async (datasetId: string) => {
    try { setMapLayers(await api.mapLayers(datasetId)); } catch (e) { onError(e); }
  }, [onError]);

  const own = frame?.vessels.find((v) => v.is_own_ship) ?? null;
  const sel = frame?.vessels.find((v) => v.vessel_id === selected) ?? own;
  const origins = new Set<DataOrigin>([...(frame ? [frame.origin] : []), ...(mapLayers?.synthetic ? ["synthetic" as const] : []), ...(tracks ? [tracks.origin] : [])]);

  return (
    <div className="shell">
      <TopBar health={health} healthErr={healthErr} frame={frame} origins={origins} />
      <aside className="left panel-col">
        <div className="tabs">
          <button className={tab === "scenario" ? "on" : ""} onClick={() => setTab("scenario")}>Senaryo</button>
          <button className={tab === "data" ? "on" : ""} onClick={() => setTab("data")}>Veri Setleri</button>
        </div>
        {tab === "scenario"
          ? <ScenarioPanel onLoaded={(f, mapDs) => { setFrame(f); setSelected(null); if (mapDs) showMap(mapDs); else setMapLayers(null); notify("info", "Senaryo yüklendi"); }} onError={onError} />
          : <DatasetPanel onShowMap={showMap} onTracks={(label, origin, fc) => setTracks({ label, origin, fc })} onError={onError} notify={notify} />}
      </aside>
      <main className="center">
        <MapView layers={mapLayers} frame={frame} tracks={tracks?.fc ?? null} selected={sel?.vessel_id ?? null} onSelect={setSelected} />
        <SimControls frame={frame} setFrame={setFrame} onError={onError} />
      </main>
      <aside className="right panel-col">
        <BridgeView frame={frame} />
        <VesselPanel vessel={sel ?? null} frame={frame} />
        <RiskPanel frame={frame} onSelect={setSelected} />
      </aside>
      <div className="toasts">
        {toasts.map((t) => <div key={t.id} className={`toast ${t.kind}`}>{t.text}</div>)}
      </div>
    </div>
  );
}
