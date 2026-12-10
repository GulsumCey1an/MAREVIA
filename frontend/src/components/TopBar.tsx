import type { DataOrigin, Health, SessionInfo, VizFrame } from "../api/types";
import { utcAt } from "../geo";

const ORIGIN_LABEL: Record<DataOrigin, string> = { official: "RESMİ VERİ", upload: "YÜKLENEN VERİ", synthetic: "SENTETİK VERİ" };

const MODE_LABEL: Record<string, [string, string]> = {
  synthetic_sim: ["SENTETİK SİMÜLASYON", "Kontrollü sentetik senaryo"],
  historical_replay: ["TARİHSEL REPLAY", "Kayıtlı AIS izleri oynatılıyor — canlı trafik değildir"],
  counterfactual: ["KARŞI-OLGUSAL", "Kendi tanker simüle; diğer gemiler kayıttaki gibi hareket eder ve tepki vermez"],
};

export function TopBar({ health, healthErr, frame, origins, info }: {
  health: Health | null; healthErr: string | null; frame: VizFrame | null; origins: Set<DataOrigin>; info?: SessionInfo | null;
}) {
  const mode = frame?.mode ? MODE_LABEL[frame.mode] : null;
  return (
    <header className="topbar">
      <div className="brand">
        <svg viewBox="0 0 24 24" width="22" height="22"><path d="M12 2 L19 21 L12 16.5 L5 21 Z" fill="currentColor" /></svg>
        <span className="name">MAREVIA</span>
        <span className="sub">İstanbul Boğazı · Tanker Kaptan Karar Destek</span>
      </div>
      <div className="badges">
        {[...origins].map((o) => <span key={o} className={`badge origin-${o}`}>{ORIGIN_LABEL[o]}</span>)}
        {mode && <span className={`badge mode-${frame?.mode}`} title={mode[1]}>{mode[0]}</span>}
        {info && <span className="badge neutral" title={info.session_id}>{info.title}</span>}
        <span className="badge neutral">Sertifikalı seyir sistemi değildir</span>
      </div>
      <div className="status">
        <div className="kv"><label>{frame?.origin === "official" ? "KAYIT UTC" : "SİM UTC"}</label><b className="mono">{frame ? utcAt(frame.clock.epoch_utc, frame.t) : "—"}</b></div>
        <div className="kv"><label>BACKEND</label>
          {health ? <b className="ok">● ÇEVRİMİÇİ <span className="dim mono">v{health.version}</span></b>
            : <b className="bad" title={healthErr ?? ""}>● BAĞLANTI YOK</b>}
        </div>
      </div>
    </header>
  );
}
