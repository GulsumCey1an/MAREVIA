import { useEffect, useState } from "react";
import { api } from "../api/client";
import type { VersionInfo } from "../api/types";

const ST: Record<string, [string, string]> = {
  compatible: ["UYUMLU", "tag-complete"], compatible_with_extras: ["UYUMLU + EK ALAN", "tag-partial"],
  needs_adapter: ["ADAPTÖR GEREKLİ", "tag-none"], no_json: ["JSON YOK", "tag-none"],
};

// Versioned official dataset discovery + compatibility report (future v1.1 readiness; nothing is assumed).
export function VersionsPanel({ onError }: { onError: (e: unknown) => void }) {
  const [v, setV] = useState<VersionInfo[] | null>(null);
  const load = () => { setV(null); api.versions().then(setV).catch((e) => { setV([]); onError(e); }); };
  useEffect(load, []); // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <div className="panel-body">
      <div className="row-between"><h3>Resmî veri sürümleri</h3><button onClick={load}>Tara</button></div>
      <p className="hint">Yeni sürüm (ör. v1.1) <code>data/official/&lt;sürüm&gt;/</code> altına konunca burada görünür. Şema ölçülerek v1.0 belgeli
        şemasıyla karşılaştırılır; uyumsuzsa içe aktarma reddedilir ve adaptör gerektiği raporlanır (format tahmin edilmez).</p>
      {v === null && <div className="loading">Taranıyor…</div>}
      {v?.map((x) => {
        const c = x.compatibility;
        const [lbl, cls] = ST[c.status] ?? [c.status, "tag-none"];
        return (
          <div key={x.version} className="ds">
            <div className="row-between"><b className="mono">{x.version}</b><span className={`tag ${cls}`}>{lbl}</span></div>
            <div className="dim small mono">{x.files} dosya · {(x.bytes / 1e9).toFixed(2)} GB · {Object.entries(x.kinds).map(([k, n]) => `${k}:${n}`).join(" ")}</div>
            {x.ingest && <div className="small">İçe aktarılan gün: <b>{x.ingest.days}</b> · bekleyen dosya: <b>{x.ingest.pending_files}</b></div>}
            {c.missing && Object.values(c.missing).some((a) => a.length) && <div className="warn">Eksik zorunlu alan: {Object.entries(c.missing).filter(([, a]) => a.length).map(([k, a]) => `${k}: ${a.join(", ")}`).join(" · ")}</div>}
            {c.extra && Object.values(c.extra).some((a) => a.length) && <div className="small">Ek alanlar (korunur, şimdilik kullanılmaz): {Object.entries(c.extra).filter(([, a]) => a.length).map(([k, a]) => `${k}: ${a.join(", ")}`).join(" · ")}</div>}
            {c.notes.map((n, i) => <div key={i} className="small dim">{n}</div>)}
            {c.errors?.map((e, i) => <div key={i} className="warn">{e.file}: {e.error}</div>)}
            {x.non_json.length > 0 && <div className="small">Diğer dosyalar: {x.non_json.map((f) => `${f.file} → ${f.adapter === "needs_adapter" ? "adaptör gerekli" : f.adapter}`).join(" · ")}</div>}
          </div>
        );
      })}
    </div>
  );
}
