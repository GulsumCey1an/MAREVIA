import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { DemoStep, ScenarioEntry, SessionInfo, VizFrame } from "../api/types";

// One-click reproducible jury demonstration: fixed steps (synthetic regression scenarios + one real transit).
export function JuryPanel({ onLoaded, onFrame, onError, info }: {
  onLoaded: (f: VizFrame, s: SessionInfo | null, mapDs: string | null) => void; onFrame: (f: VizFrame) => void;
  onError: (e: unknown) => void; info: SessionInfo | null;
}) {
  const [steps, setSteps] = useState<DemoStep[] | null>(null);
  const [scen, setScen] = useState<ScenarioEntry[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [speed, setSpeed] = useState(10);

  useEffect(() => {
    api.demoPlan().then((p) => setSteps(p.steps)).catch((e) => { setSteps([]); onError(e); });
    api.scenarios().then(setScen).catch(() => setScen([]));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const run = async (st: DemoStep) => {
    setBusy(st.id);
    try {
      if (st.kind === "synthetic") {
        const sc = scen.find((s) => s.origin === "synthetic" && s.status === "ok" && s.scenario_id.endsWith(`/${st.scenario_hint}`));
        if (!sc) throw new Error(`Sentetik senaryo ${st.scenario_hint} bulunamadı`);
        const r = await api.load(sc.scenario_id, st.ai ?? true);
        onLoaded(r.frame, null, r.map_dataset_id);
      } else {
        const r = await api.replay({ dataset_id: st.dataset_id!, date: st.date!, track_id: st.track_id!, mode: st.kind, ai_enabled: true });
        onLoaded(r.frame, r.session, null);
      }
      await api.play(speed);
      onFrame(await api.frame());
    } catch (e) { onError(e); } finally { setBusy(null); }
  };

  return (
    <div className="panel-body">
      <h3>Jüri demosu</h3>
      <p className="hint">Her adım tek tıkla yüklenir ve {speed}× hızda oynar. Adımlar deterministiktir: aynı tıklama her seferinde aynı sonucu verir.</p>
      <label className="lbl">Oynatma hızı</label>
      <div className="seg">{[5, 10, 30].map((s) => <button key={s} className={speed === s ? "on" : ""} onClick={() => setSpeed(s)}>{s}×</button>)}</div>
      {steps === null && <div className="loading">Demo planı alınıyor…</div>}
      {steps?.map((st, i) => {
        const active = info && ((st.kind === "synthetic" && info.mode === "synthetic_sim" && info.session_id.endsWith(`/${st.scenario_hint}`)) ||
          (st.kind !== "synthetic" && info.mode === st.kind && String(info.meta?.track_id) === String(st.track_id)));
        return (
          <div key={st.id} className={`demo-step ${active ? "active" : ""}`}>
            <div className="row-between"><b>{i + 1}. {st.title}</b>
              <span className={`badge mode-${st.kind === "synthetic" ? "synthetic_sim" : st.kind}`}>
                {st.kind === "synthetic" ? "SENTETİK" : st.kind === "historical_replay" ? "TARİHSEL" : "KARŞI-OLGUSAL"}</span></div>
            <div className="small">{st.say}</div>
            {st.date && <div className="dim small mono">{st.date} · tanker #{st.track_id}</div>}
            <button className="primary" disabled={!!busy} onClick={() => run(st)}>{busy === st.id ? "Yükleniyor…" : active ? "Yeniden başlat" : "Başlat"}</button>
          </div>
        );
      })}
      {steps && steps.length < 4 && <p className="warn">Resmî veri içe aktarılmamış: gerçek AIS adımları gizlendi (Gerçek AIS sekmesinden içe aktarın).</p>}
      <p className="hint">Gösterilecekler: kaptan panelindeki karar + gerekçe + reddedilen seçenekler, CPA/TCPA tablosu, 3D köprü üstü,
        harita katmanları ve alttaki Analiz bölmesinde “AI vs yardımsız” karşılaştırması. Ayrıntılı senaryo: JURY_DEMO_TR.md</p>
    </div>
  );
}
