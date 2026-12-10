import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api/client";
import type { DataOrigin, Health, Heatmap, MapLayers, SessionInfo, VizFrame, WhatIf } from "./api/types";
import { TopBar } from "./components/TopBar";
import { DatasetPanel } from "./components/DatasetPanel";
import { ScenarioPanel } from "./components/ScenarioPanel";
import { RealDataPanel } from "./components/RealDataPanel";
import { QualityPanel } from "./components/QualityPanel";
import { MapView } from "./components/MapView";
import { SimControls } from "./components/SimControls";
import { VesselPanel } from "./components/VesselPanel";
import { RiskPanel } from "./components/RiskPanel";
import { BridgeView } from "./components/BridgeView";
import { CaptainPanel } from "./components/CaptainPanel";
import { AnalysisPanel } from "./components/AnalysisPanel";

export interface Toast { id: number; kind: "error" | "info"; text: string; }
type LeftTab = "scenario" | "real" | "quality" | "data";

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [healthErr, setHealthErr] = useState<string | null>(null);
  const [frame, setFrame] = useState<VizFrame | null>(null);
  const [info, setInfo] = useState<SessionInfo | null>(null);
  const [mapLayers, setMapLayers] = useState<MapLayers | null>(null);
  const [tracks, setTracks] = useState<{ label: string; origin: DataOrigin; fc: GeoJSON.FeatureCollection } | null>(null);
  const [route, setRoute] = useState<GeoJSON.FeatureCollection | null>(null);
  const [heatOn, setHeatOn] = useState(false);
  const [heat, setHeat] = useState<Heatmap | null>(null);
  const [whatif, setWhatif] = useState<WhatIf | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [tab, setTab] = useState<LeftTab>("scenario");
  const [drawer, setDrawer] = useState(true);
  const tid = useRef(0);

  const notify = useCallback((kind: Toast["kind"], text: string) => {
    const id = ++tid.current;
    setToasts((t) => [...t.slice(-3), { id, kind, text }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), kind === "error" ? 9000 : 4000);
  }, []);
  const onError = useCallback((e: unknown) => notify("error", e instanceof ApiError ? `${e.status || "AĞ"} · ${e.message}` : String(e instanceof Error ? e.message : e)), [notify]);

  // health polling
  useEffect(() => {
    let alive = true;
    const tick = () => api.health().then((h) => { if (alive) { setHealth(h); setHealthErr(null); } })
      .catch((e) => { if (alive) { setHealth(null); setHealthErr(e instanceof ApiError ? e.message : String(e)); } });
    tick();
    const h = setInterval(tick, 10000);
    return () => { alive = false; clearInterval(h); };
  }, []);

  const sessionLoaded = useCallback(async () => {
    try {
      const [i, r] = await Promise.all([api.info(), api.route()]);
      setInfo(i); setRoute(r); setWhatif(null); setHeat(null);
    } catch (e) { onError(e); }
  }, [onError]);

  // restore an active backend session after a page reload
  useEffect(() => {
    api.health().then(async (h) => {
      if (!h.session) return;
      setFrame(await api.frame());
      await sessionLoaded();
      if (h.session_map) setMapLayers(await api.mapLayers(h.session_map));
    }).catch(() => { /* health indicator reports connectivity */ });
  }, [sessionLoaded]);

  // frame polling while running
  const running = frame?.clock.status === "running";
  useEffect(() => {
    if (!running) return;
    let alive = true;
    const h = setInterval(() => {
      api.frame().then((f) => alive && setFrame(f)).catch((e) => { if (alive) onError(e); });
    }, 250);
    return () => { alive = false; clearInterval(h); };
  }, [running, onError]);

  // predicted risk field follows the simulation (throttled)
  const tBucket = frame ? Math.floor(frame.t / 15) : -1;
  useEffect(() => {
    if (!heatOn || !frame) { setHeat(null); return; }
    api.heatmap().then(setHeat).catch(onError);
  }, [heatOn, tBucket, info?.session_id]); // eslint-disable-line react-hooks/exhaustive-deps

  const showMap = useCallback(async (datasetId: string) => {
    try { setMapLayers(await api.mapLayers(datasetId)); } catch (e) { onError(e); }
  }, [onError]);

  const own = frame?.vessels.find((v) => v.is_own_ship) ?? null;
  const sel = frame?.vessels.find((v) => v.vessel_id === selected) ?? own;
  const origins = new Set<DataOrigin>([...(frame ? [frame.origin] : []), ...(mapLayers?.synthetic ? ["synthetic" as const] : []), ...(tracks ? [tracks.origin] : [])]);
  const TABS: [LeftTab, string, string][] = [
    ["scenario", "Sentetik", "Kontrollü sentetik senaryolar (gerçek coğrafya değil)"],
    ["real", "Gerçek AIS", "Resmî tarihsel AIS: tarih ve tanker seçimi, replay"],
    ["quality", "Kalite", "Resmî veri kalite panosu"],
    ["data", "Veri", "Veri setleri, şema, normalize"],
  ];

  return (
    <div className="shell">
      <TopBar health={health} healthErr={healthErr} frame={frame} origins={origins} info={info} />
      <aside className="left panel-col">
        <div className="tabs">
          {TABS.map(([k, l, tip]) => <button key={k} className={tab === k ? "on" : ""} title={tip} onClick={() => setTab(k)}>{l}</button>)}
        </div>
        {tab === "scenario" && <ScenarioPanel onError={onError}
          onLoaded={(f, mapDs) => { setFrame(f); setSelected(null); sessionLoaded(); if (mapDs) showMap(mapDs); else setMapLayers(null); notify("info", "Senaryo yüklendi"); }} />}
        {tab === "real" && <RealDataPanel onError={onError} notify={notify}
          onLoaded={(f, s) => { setFrame(f); setInfo(s); setSelected(null); setMapLayers(null); setTracks(null); sessionLoaded();
            notify("info", s.mode === "historical_replay" ? "Tarihsel replay yüklendi (canlı trafik değildir)" : "Karşı-olgusal simülasyon yüklendi"); }} />}
        {tab === "quality" && <QualityPanel onError={onError} />}
        {tab === "data" && <DatasetPanel onShowMap={showMap} onTracks={(label, origin, fc) => setTracks({ label, origin, fc })} onError={onError} notify={notify} />}
      </aside>
      <main className="center">
        <MapView layers={mapLayers} frame={frame} tracks={tracks?.fc ?? null} selected={sel?.vessel_id ?? null} onSelect={setSelected}
          route={route} heat={heat} whatif={whatif} />
        <SimControls frame={frame} setFrame={setFrame} onError={onError} info={info} setInfo={setInfo} heatOn={heatOn} onHeat={() => setHeatOn((x) => !x)} />
        <div className={`drawer ${drawer ? "open" : ""}`}>
          <button className="drawer-toggle" onClick={() => setDrawer((x) => !x)}>{drawer ? "▾ Analiz" : "▴ Analiz"}</button>
          {drawer && <AnalysisPanel frame={frame} info={info} onWhatIf={setWhatif} onError={onError} />}
        </div>
      </main>
      <aside className="right panel-col">
        <BridgeView frame={frame} />
        <CaptainPanel frame={frame} />
        <VesselPanel vessel={sel ?? null} frame={frame} />
        <RiskPanel frame={frame} onSelect={setSelected} />
      </aside>
      <div className="toasts">
        {toasts.map((t) => <div key={t.id} className={`toast ${t.kind}`}>{t.text}</div>)}
      </div>
    </div>
  );
}
