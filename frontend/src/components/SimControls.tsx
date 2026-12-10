import { useState } from "react";
import { api } from "../api/client";
import type { VizFrame } from "../api/types";
import { mmss } from "../geo";

const SPEEDS = [1, 5, 10, 30, 60];

export function SimControls({ frame, setFrame, onError }: {
  frame: VizFrame | null; setFrame: (f: VizFrame) => void; onError: (e: unknown) => void;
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
        <select value={speed} disabled={disabled} onChange={(e) => { const v = Number(e.target.value); setSpeed(v); if (running) act(async () => { await api.pause(); await api.play(v); }); }}>
          {SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}
        </select>
      </div>
      <div className="timeline">
        <div className="track"><div className="fill" style={{ width: c ? `${(100 * c.t) / c.duration_s}%` : "0%" }} /></div>
        <span className="mono">{c ? `${mmss(c.t)} / ${mmss(c.duration_s)}` : "senaryo yüklenmedi"}</span>
        <span className={`status-pill ${c?.status ?? "idle"}`}>{(c?.status ?? "idle").toUpperCase()}</span>
      </div>
    </div>
  );
}
