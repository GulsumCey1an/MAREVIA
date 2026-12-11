import { useState } from "react";
import { api } from "../api/client";
import type { SessionInfo, VizFrame } from "../api/types";
import { mmss } from "../geo";

const SPEEDS = [1, 5, 10, 30, 60];

export function SimControls({ frame, setFrame, onError, info, setInfo, heatOn, onHeat }: {
  frame: VizFrame | null; setFrame: (f: VizFrame) => void; onError: (e: unknown) => void;
  info: SessionInfo | null; setInfo: (s: SessionInfo) => void; heatOn: boolean; onHeat: () => void;
}) {
  const [speed, setSpeed] = useState(10);
  const [busy, setBusy] = useState(false);
  const c = frame?.clock;
  const disabled = !frame || busy;
  const running = c?.status === "running";

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    try { await fn(); setFrame(await api.frame()); } catch (e) { onError(e); } finally { setBusy(false); }
  };

  return (
    <div className="simbar">
      <div className="btns">
        {running
          ? <button disabled={disabled} onClick={() => act(api.pause)} title="Duraklat">❚❚</button>
          : <button className="primary" disabled={disabled || c?.status === "finished"} onClick={() => act(() => api.play(speed))} title="Oynat">▶</button>}
        {[1, 10, 60].map((n) => (
          <button key={n} disabled={disabled || running || c?.status === "finished"} onClick={() => act(() => api.step(n))}>+{n}s</button>
        ))}
        <button disabled={disabled} onClick={() => act(api.reset)} title="Sıfırla">⟲</button>
        {info && info.mode !== "historical_replay" && (
          <button className={info.ai_enabled ? "primary" : ""} disabled={disabled}
            title={info.ai_enabled ? "AI kaptan kontrolde — kapatınca yardımsız temel çizgi (rotayı manevrasız izler)" : "Yardımsız — AI kaptanı devreye al"}
            onClick={() => act(async () => setInfo(await api.setAi(!info.ai_enabled)))}>AI {info.ai_enabled ? "AÇIK" : "KAPALI"}</button>
        )}
        {info?.mode === "historical_replay" && <span className="tag tag-partial" title="Kayıtlı gemi bu önerileri izlemedi">AI DANIŞMAN</span>}
        <button className={heatOn ? "primary" : ""} disabled={disabled} onClick={onHeat} title="Önümüzdeki 5 dk için öngörülen trafik risk alanı (olasılık değil)">Risk alanı</button>
        <select value={speed} disabled={disabled} onChange={(e) => { const v = Number(e.target.value); setSpeed(v); if (running) act(async () => { await api.pause(); await api.play(v); }); }}>
          {SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}
        </select>
      </div>
      <div className="timeline">
        <div className="track"><div className="fill" style={{ width: c ? `${(100 * c.t) / c.duration_s}%` : "0%" }} /></div>
        <span className="mono">{c ? `${mmss(c.t)} / ${mmss(c.duration_s)}` : "senaryo yüklenmedi"}</span>
        <span className={`status-pill ${c?.status ?? "idle"}`} title="Oynatma durumu">{({ idle: "BOŞTA", ready: "HAZIR", running: "OYNATILIYOR", paused: "DURAKLATILDI", finished: "BİTTİ" } as Record<string, string>)[c?.status ?? "idle"]}</span>
        {c?.note && <span className="small dim" title="Durumun nedeni">{c.note}</span>}
      </div>
    </div>
  );
}
