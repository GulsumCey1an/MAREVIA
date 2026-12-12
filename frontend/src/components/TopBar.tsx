import type { DataOrigin, Health, SessionInfo, VizFrame } from "../api/types";
import { utcAt } from "../geo";
import type { UiMode } from "../ui";

const ORIGIN_LABEL: Record<DataOrigin, [string, string]> = {
  official: ["RESMİ VERİ", "EGETHON resmî AIS kaydı (tarihsel)"], upload: ["YÜKLENEN VERİ", "Kullanıcının yüklediği veri"],
  synthetic: ["SENTETİK VERİ", "Elle hazırlanmış test verisi; gerçek değildir"],
};

export const MODE_LABEL: Record<string, [string, string]> = {
  synthetic_sim: ["SENTETİK SİMÜLASYON", "Kontrollü sentetik senaryo: gemiler ve harita gerçek değildir"],
  historical_replay: ["TARİHSEL REPLAY", "Kayıtlı AIS izleri olduğu gibi oynatılıyor — canlı trafik değildir; AI yalnızca danışman"],
  counterfactual: ["KARŞI-OLGUSAL", "Kendi tanker simüle; diğer gemiler kayıttaki gibi hareket eder ve tepki vermez"],
  official_scenario: ["RESMİ SENARYO", "Resmî yarışma senaryosu: 30 s adımlar, resmî ilerletme fonksiyonu ve resmî harita; trafik dosyadaki kayıtlardır (tepkisiz)"],
};

export function TopBar({ health, healthErr, frame, origins, info, ui, setUi, onHelp, onCenter, extra }: {
  health: Health | null; healthErr: string | null; frame: VizFrame | null; origins: Set<DataOrigin>; info?: SessionInfo | null;
  ui: UiMode; setUi: (u: UiMode) => void; onHelp: () => void; onCenter?: () => void; extra?: [string, string] | null;
}) {
  const mode = info?.mode ?? frame?.mode;
  const ml = mode ? MODE_LABEL[mode] : null;
  const date = info?.meta?.date ? String(info.meta.date) : null;
  return (
    <header className="topbar">
      <div className="brand">
        <svg viewBox="0 0 24 24" width="22" height="22"><path d="M12 2 L19 21 L12 16.5 L5 21 Z" fill="currentColor" /></svg>
        <span className="name">MAREVIA</span>
        <span className="sub">İstanbul Boğazı · Tanker Kaptan Karar Destek</span>
      </div>
      <div className="badges">
        {ml ? <span className={`badge big mode-${mode}`} title={ml[1]}>{ml[0]}</span> : <span className="badge neutral">OTURUM YOK</span>}
        {[...origins].map((o) => <span key={o} className={`badge origin-${o}`} title={ORIGIN_LABEL[o][1]}>{ORIGIN_LABEL[o][0]}</span>)}
        {info && <span className="badge neutral" title={`Oturum: ${info.session_id}`}>{info.title}{date && !info.title.includes(date) ? ` · ${date}` : ""}</span>}
        {info && info.mode !== "historical_replay" && <span className={`badge ${info.ai_enabled ? "ai-on" : "neutral"}`}
          title={info.ai_enabled ? "AI kaptan kendi tankeri yönetiyor" : "Yardımsız temel çizgi: tanker rotayı manevrasız izler"}>AI {info.ai_enabled ? "KONTROLDE" : "KAPALI"}</span>}
        {extra && <span className="badge ai-on" title={extra[1]}>{extra[0]}</span>}
        <span className="badge neutral" title="Yarışma simülasyonu / karar destek prototipi">Sertifikalı seyir sistemi değildir</span>
      </div>
      <div className="status">
        <div className="seg" title="Jüri modu: sade ekran + tek tıkla demo. Gelişmiş mod: tüm paneller ve veri araçları.">
          <button className={ui === "jury" ? "on" : ""} onClick={() => setUi("jury")}>Jüri</button>
          <button className={ui === "advanced" ? "on" : ""} onClick={() => setUi("advanced")}>Gelişmiş</button>
        </div>
        {onCenter && <button className="center-btn" onClick={onCenter} title="Yarışma kriterleri (kanıt matrisi), model karşılaştırma, final teslim ve tekrarlanabilirlik">🏁 Yarışma Merkezi</button>}
        <button onClick={onHelp} title="Tüm düğme, kısaltma, metrik ve durumların Türkçe açıklaması">? Yardım</button>
        <div className="kv"><label>{frame?.origin === "official" ? "KAYIT UTC" : "SİM UTC"}</label><b className="mono">{frame ? utcAt(frame.clock.epoch_utc, frame.t) : "—"}</b></div>
        <div className="kv"><label>BACKEND</label>
          {health ? <b className="ok">● ÇEVRİMİÇİ <span className="dim mono">v{health.version}</span></b>
            : <b className="bad" title={healthErr ?? ""}>● BAĞLANTI YOK</b>}
        </div>
      </div>
    </header>
  );
}
