// CPA/TCPA time series + clickable risk-event timeline for an official run (synchronised with the player step).
// Values come from the run itself: official CPA rows (cpa_<id>.csv definition) and the official separation per step.
import { useMemo } from "react";
import type { OfficialRun } from "../api/types";
import { REASON_TR } from "../official";

type Ev = { i: number; n: number; kind: "coll" | "near" | "shield"; text: string };
const NM = 1852;

export function OfficialTimeline({ run, step, onSeek }: { run: OfficialRun; step: number; onSeek: (i: number) => void }) {
  const d = useMemo(() => {
    const tr = run.trajectory;
    const byTs = new Map<number, { cpa: number; tcpa: number }>();
    for (const c of run.cpa ?? []) {
      if (c.tcpa_sn < 0) continue;
      const b = byTs.get(c.ts);
      if (!b || c.cpa_nm < b.cpa) byTs.set(c.ts, { cpa: c.cpa_nm, tcpa: c.tcpa_sn });
    }
    const cpa: (number | null)[] = [], tcpa: (number | null)[] = [], sep: (number | null)[] = [];
    for (let i = 0; i < tr.length; i++) {
      const ts = run.iz?.[i]?.ts ?? tr[i].ts;
      const b = byTs.get(ts);
      cpa.push(b ? b.cpa : null);
      tcpa.push(b ? b.tcpa / 60 : null);
      const s = tr[i].official_min_sep_m;
      sep.push(s == null ? null : s / NM);
    }
    // events: consecutive steps of the same kind are grouped; first step is the jump target
    const raw: Ev[] = [];
    for (let i = 0; i < tr.length; i++) {
      const s = tr[i].official_min_sep_m, sh = tr[i].shield;
      if (s != null && s < 50) raw.push({ i, n: 1, kind: "coll", text: `ÇARPIŞMA: resmî trafik ${s.toFixed(0)} m (< 50 m)` });
      else if (cpa[i] != null && cpa[i]! < 0.1 && (tcpa[i] ?? 99) <= 10) raw.push({ i, n: 1, kind: "near", text: `Yakın geçiş: CPA ${cpa[i]!.toFixed(2)} nm, TCPA ${tcpa[i]!.toFixed(1)} dk` });
      if (sh?.override) raw.push({ i, n: 1, kind: "shield", text: `Kalkan müdahalesi: ${REASON_TR[sh.reason ?? ""] ?? sh.reason ?? "—"}` });
    }
    const ev: Ev[] = [];
    for (const e of raw) {
      const last = [...ev].reverse().find((x) => x.kind === e.kind);
      if (last && e.i - (last.i + last.n - 1) <= 1) last.n += 1; else ev.push({ ...e });
    }
    return { cpa, tcpa, sep, ev, n: tr.length };
  }, [run]);

  const W = 560, H = 78, P = 26;
  const x = (i: number) => P + ((W - P - 4) * i) / Math.max(1, d.n - 1);
  const path = (v: (number | null)[], max: number, h: number) => {
    let s = "", pen = false;
    v.forEach((y, i) => {
      if (y == null || !isFinite(y)) { pen = false; return; }
      const yy = 4 + (h - 8) * (1 - Math.min(y, max) / max);
      s += `${pen ? "L" : "M"}${x(i).toFixed(1)},${yy.toFixed(1)}`; pen = true;
    });
    return s;
  };
  const click = (e: React.MouseEvent<SVGSVGElement>) => {
    const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
    const px = ((e.clientX - r.left) / r.width) * W;
    onSeek(Math.max(0, Math.min(d.n - 1, Math.round(((px - P) / (W - P - 4)) * (d.n - 1)))));
  };
  const cur = Math.min(step, d.n - 1);
  const yNm = (v: number, max: number) => 4 + (H - 8) * (1 - v / max);
  const evColor = { coll: "#ff4d5e", near: "#ffb547", shield: "#3dd6d0" };
  return (
    <div className="panel off-timeline" data-testid="cpa-timeline">
      <h3>CPA / TCPA zaman serisi <span className="small dim">tıkla = o adıma git · resmî CPA tanımı (2 nm, kayıt ≤ 180 s)</span></h3>
      <svg viewBox={`0 0 ${W} ${H}`} className="ts-chart" onClick={click} role="img" aria-label="CPA ve gerçek ayrım zaman serisi">
        <text x={2} y={10} className="ax">2 nm</text><text x={2} y={H - 4} className="ax">0</text>
        <line x1={P} x2={W} y1={yNm(0.1, 2)} y2={yNm(0.1, 2)} className="thr" />
        {d.ev.filter((e) => e.kind !== "shield").map((e) => <rect key={`${e.kind}${e.i}`} x={x(e.i) - 1} y={0} width={Math.max(2, x(e.i + e.n) - x(e.i))} height={H} fill={evColor[e.kind]} opacity={e.kind === "coll" ? 0.3 : 0.1} />)}
        <path d={path(d.cpa, 2, H)} className="l-cpa" />
        <path d={path(d.sep, 2, H)} className="l-sep" />
        <line x1={x(cur)} x2={x(cur)} y1={0} y2={H} className="cur" />
      </svg>
      <svg viewBox={`0 0 ${W} 46`} className="ts-chart" onClick={click} role="img" aria-label="TCPA zaman serisi">
        <text x={2} y={10} className="ax">20 dk</text><text x={2} y={42} className="ax">0</text>
        <path d={path(d.tcpa, 20, 46)} className="l-tcpa" />
        <line x1={x(cur)} x2={x(cur)} y1={0} y2={46} className="cur" />
      </svg>
      <div className="small ts-legend">
        <span><i className="ln" style={{ borderColor: "#ffb547" }} />en küçük CPA (nm, TCPA ≥ 0)</span>
        <span><i className="ln" style={{ borderColor: "#3dd6d0" }} />gerçek ayrım (nm, resmî trafik konumu)</span>
        <span><i className="ln" style={{ borderColor: "#9b8cf0" }} />o hedefin TCPA'sı (dk)</span>
        <span className="dim">kesikli = 0.1 nm</span>
      </div>
      <div className="ev-list">
        <b className="small">Risk olayları ({d.ev.length})</b>
        {d.ev.length === 0 && <div className="small dim">Bu çalıştırmada risk olayı yok.</div>}
        {d.ev.slice(0, 40).map((e) => (
          <button key={`${e.kind}${e.i}`} className={`ev ev-${e.kind} ${cur >= e.i && cur < e.i + e.n ? "on" : ""}`} onClick={() => onSeek(e.i)}>
            <span className="mono">t={run.trajectory[e.i].t}s</span> {e.text}{e.n > 1 ? ` · ${e.n} adım` : ""}
          </button>
        ))}
      </div>
    </div>
  );
}
