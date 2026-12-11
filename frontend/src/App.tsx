import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api/client";
import type { AnomalyEvent, DataOrigin, Health, Heatmap, MapLayers, SessionInfo, VizFrame, WhatIf } from "./api/types";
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
import { HelpPanel } from "./components/HelpPanel";
import { JuryPanel } from "./components/JuryPanel";
import { AnomalyPanel } from "./components/AnomalyPanel";
import { VersionsPanel } from "./components/VersionsPanel";
import { OfficialPanel } from "./components/OfficialPanel";
import { OfficialDecision, OfficialPlayer } from "./components/OfficialDecision";
import { officialFrame, POLICY_TR, runTracks } from "./official";
import type { OfficialRun } from "./api/types";
import { DEFAULT_VIS, type LayerVis, type UiMode } from "./ui";

export interface Toast { id: number; kind: "error" | "info"; text: string; }
type LeftTab = "official" | "jury" | "scenario" | "real" | "anomaly" | "quality" | "data";

const LS_UI = "marevia.ui";
const LS_VIS = "marevia.vis";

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
  const [anoms, setAnoms] = useState<AnomalyEvent[] | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [ui, setUiState] = useState<UiMode>(() => (localStorage.getItem(LS_UI) as UiMode) || "jury");
  const [vis, setVisState] = useState<LayerVis>(() => { try { return { ...DEFAULT_VIS, ...JSON.parse(localStorage.getItem(LS_VIS) ?? "{}") }; } catch { return DEFAULT_VIS; } });
  const [tab, setTab] = useState<LeftTab>("official");
  const [drawer, setDrawer] = useState(ui !== "jury");
  const [help, setHelp] = useState(false);
  const tid = useRef(0);
  // official scenario playback (client-side stepping through a finished backend run; all values from the backend)
  const [off, setOff] = useState<OfficialRun | null>(null);
  const [offStep, setOffStep] = useState(0);
  const [offPlaying, setOffPlaying] = useState(false);
  const [offSpeed, setOffSpeed] = useState(10);
  const [offPause, setOffPause] = useState("DURAKLATILDI · yeni yüklendi");
  const [offLayers, setOffLayers] = useState<MapLayers | null>(null);
  const [offAxis, setOffAxis] = useState<GeoJSON.FeatureCollection | null>(null);

  const setUi = (u: UiMode) => {
    setUiState(u); localStorage.setItem(LS_UI, u);
    if (u === "jury") { setDrawer(false); if (!["official", "jury", "real", "anomaly"].includes(tab)) setTab("official"); }
  };
  const setVis = (v: LayerVis) => { setVisState(v); localStorage.setItem(LS_VIS, JSON.stringify(v)); };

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

  // one entry point for every session load: resets all per-session UI state so indicators never go stale
  const loaded = useCallback((f: VizFrame, s: SessionInfo | null, mapDs: string | null) => {
    setFrame(f); setSelected(null); setTracks(null); setWhatif(null); setHeat(null);
    setOff(null); setOffPlaying(false);
    if (s) setInfo(s);
    sessionLoaded();
    if (mapDs) showMap(mapDs); else setMapLayers(null);
    if (f.origin !== "official") setAnoms(null);
    notify("info", f.mode === "historical_replay" ? "Tarihsel replay yüklendi (canlı trafik değildir)"
      : f.mode === "counterfactual" ? "Karşı-olgusal simülasyon yüklendi" : "Sentetik senaryo yüklendi");
  }, [sessionLoaded, showMap, notify]);

  const openOfficial = useCallback(async (r: OfficialRun) => {
    setOff(r); setOffStep(0); setOffPlaying(false); setOffPause("DURAKLATILDI · yeni yüklendi"); setSelected(null); setWhatif(null); setHeat(null); setHeatOn(false);
    try {
      if (!offLayers) setOffLayers(await api.offMapLayers());
      if (!offAxis) { const a = await api.offAxis(); setOffAxis({ type: "FeatureCollection", features: [{ ...a, properties: { ...a.properties, kind: "route" } }] }); }
    } catch (e) { onError(e); }
  }, [offLayers, offAxis, onError]);
  // explicit playback clock: one step per (adim_sn / speed) seconds; pause reasons are shown
  useEffect(() => {
    if (!off || !offPlaying) return;
    const n = off.trajectory.length;
    const h = setInterval(() => setOffStep((k) => {
      if (k >= n - 1) { setOffPlaying(false); setOffPause(`BİTTİ · ${off.status === "completed" ? "çıkışa ulaşıldı" : "zaman aşımı"}`); return k; }
      return k + 1;
    }), Math.max(30, (off.scenario.adim_sn / offSpeed) * 1000));
    return () => clearInterval(h);
  }, [off, offPlaying, offSpeed]);
  const setPlaying = (b: boolean) => { setOffPlaying(b); if (!b) setOffPause("DURAKLATILDI · kullanıcı"); };
  const stepTo = (k: number) => { setOffStep(k); if (offPlaying) { setOffPlaying(false); setOffPause("DURAKLATILDI · elle adım"); } };
  const offFrame = off ? officialFrame(off, offStep) : null;
  const viewFrame = offFrame ?? frame;

  const own = viewFrame?.vessels.find((v) => v.is_own_ship) ?? null;
  const sel = viewFrame?.vessels.find((v) => v.vessel_id === selected) ?? own;
  const origins = new Set<DataOrigin>([...(viewFrame ? [viewFrame.origin] : []), ...(mapLayers?.synthetic ? ["synthetic" as const] : []), ...(tracks ? [tracks.origin] : [])]);
  const jury = ui === "jury";
  const TABS: [LeftTab, string, string][] = jury
    ? [["official", "Resmî Senaryolar", "Resmî yarışma senaryoları: eğitilmiş AI, yardımsız temel çizgi, kayıtlı iz"],
      ["jury", "Jüri demosu", "Tek tıkla tekrarlanabilir gösterim adımları"], ["real", "Gerçek AIS", "Resmî tarihsel AIS: tarih ve tanker seçimi"],
      ["anomaly", "Anomali", "Kural tabanlı AIS anomali tespiti (bonus)"]]
    : [["official", "Resmî Senaryolar", "Resmî yarışma senaryoları: eğitilmiş AI, yardımsız temel çizgi, kayıtlı iz"],
      ["scenario", "Sentetik", "Kontrollü sentetik senaryolar (gerçek coğrafya değil)"],
      ["real", "Gerçek AIS", "Resmî tarihsel AIS: tarih ve tanker seçimi, replay"],
      ["anomaly", "Anomali", "Kural tabanlı AIS anomali tespiti (bonus)"],
      ["quality", "Kalite", "Resmî veri kalite panosu ve harita hizalama doğrulaması"],
      ["data", "Veri", "Veri sürümleri, uyumluluk, şema, normalize"],
      ["jury", "Demo", "Jüri demo adımları"]];

  return (
    <div className={`shell ${jury ? "jury" : ""}`}>
      <TopBar health={health} healthErr={healthErr} frame={viewFrame} origins={origins} info={off ? null : info}
        extra={off ? [`${off.scenario.senaryo_id} · ${POLICY_TR[off.policy][0]}${off.model ? ` · ${off.model.name}` : ""}`, POLICY_TR[off.policy][1]] : null} ui={ui} setUi={setUi} onHelp={() => setHelp(true)} />
      <aside className="left panel-col">
        <div className="tabs">
          {TABS.map(([k, l, tip]) => <button key={k} className={tab === k ? "on" : ""} title={tip} onClick={() => setTab(k)}>{l}</button>)}
        </div>
        {tab === "official" && <OfficialPanel onRun={openOfficial} onError={onError} notify={notify} active={off} />}
        {tab === "jury" && <JuryPanel info={info} onError={onError} onLoaded={loaded} onFrame={setFrame} />}
        {tab === "scenario" && <ScenarioPanel onError={onError} onLoaded={(f, mapDs) => loaded(f, null, mapDs)} />}
        {tab === "real" && <RealDataPanel onError={onError} notify={notify} info={info} onLoaded={(f, s) => loaded(f, s, null)} />}
        {tab === "anomaly" && <AnomalyPanel info={info} onShow={setAnoms} onError={onError} />}
        {tab === "quality" && <QualityPanel onError={onError} />}
        {tab === "data" && (<>
          <VersionsPanel onError={onError} />
          <DatasetPanel onShowMap={showMap} onTracks={(label, origin, fc) => setTracks({ label, origin, fc })} onError={onError} notify={notify} />
        </>)}
      </aside>
      <main className="center">
        <MapView layers={off ? offLayers : mapLayers} frame={viewFrame} tracks={off ? runTracks(off, offStep) : tracks?.fc ?? null} selected={selected} onSelect={setSelected}
          route={off ? offAxis : route} heat={off ? null : heat} whatif={off ? null : whatif} anomalies={anoms} vis={vis} setVis={setVis} compact={jury} />
        {off ? <OfficialPlayer run={off} step={offStep} setStep={stepTo} playing={offPlaying} setPlaying={setPlaying} speed={offSpeed} setSpeed={setOffSpeed} pause={offPause} />
          : <SimControls frame={frame} setFrame={setFrame} onError={onError} info={info} setInfo={setInfo} heatOn={heatOn} onHeat={() => setHeatOn((x) => !x)} />}
        <div className={`drawer ${drawer ? "open" : ""}`}>
          <button className="drawer-toggle" onClick={() => setDrawer((x) => !x)} title="Zaman çizelgesi, AI vs yardımsız karşılaştırma, what-if, denetim izi, parametreler, rapor">
            {drawer ? "▾ Analiz" : "▴ Analiz"}</button>
          {drawer && !off && <AnalysisPanel frame={frame} info={info} onWhatIf={setWhatif} onError={onError} />}
        </div>
      </main>
      <aside className="right panel-col">
        <BridgeView frame={viewFrame} tall={jury} />
        {off ? <OfficialDecision run={off} step={offStep} /> : <CaptainPanel frame={frame} simple={jury} />}
        {!jury && <VesselPanel vessel={sel ?? null} frame={viewFrame} />}
        <RiskPanel frame={viewFrame} onSelect={setSelected} selected={selected} limit={jury ? 6 : undefined} />
      </aside>
      {help && <HelpPanel onClose={() => setHelp(false)} />}
      <div className="toasts">
        {toasts.map((t) => <div key={t.id} className={`toast ${t.kind}`}>{t.text}</div>)}
      </div>
    </div>
  );
}
