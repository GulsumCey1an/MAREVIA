import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import type { DataOrigin, DatasetInfo, SchemaReport, ValidationReport } from "../api/types";

const fmtSize = (b: number) => (b > 1e9 ? `${(b / 1e9).toFixed(2)} GB` : b > 1e6 ? `${(b / 1e6).toFixed(1)} MB` : `${(b / 1e3).toFixed(1)} KB`);
const isMap = (p: string) => /\.geojson$|map|harita|chart/i.test(p);

export function DatasetPanel({ onShowMap, onTracks, onError, notify }: {
  onShowMap: (ds: string) => void;
  onTracks: (label: string, origin: DataOrigin, fc: GeoJSON.FeatureCollection) => void;
  onError: (e: unknown) => void;
  notify: (k: "info" | "error", t: string) => void;
}) {
  const [list, setList] = useState<DatasetInfo[] | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [schema, setSchema] = useState<SchemaReport | null>(null);
  const [report, setReport] = useState<ValidationReport | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const [normalized, setNormalized] = useState<Set<string>>(new Set());
  const fileRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(() => api.datasets().then(setList).catch(onError), [onError]);
  useEffect(() => { refresh(); }, [refresh]);

  const run = async (key: string, fn: () => Promise<void>) => {
    setBusy(key);
    try { await fn(); } catch (e) { onError(e); } finally { setBusy(null); }
  };

  const upload = async (f: File) => {
    setProgress(0);
    try {
      const ds = await api.upload(f, setProgress);
      notify("info", `Yüklendi: ${ds.dataset_id}`);
      await refresh();
    } catch (e) { onError(e); } finally { setProgress(null); if (fileRef.current) fileRef.current.value = ""; }
  };

  return (
    <div className="panel-body">
      <div className="upload">
        <input ref={fileRef} type="file" accept=".json,.jsonl,.ndjson,.geojson,.gz,.zip" disabled={progress !== null}
          onChange={(e) => e.target.files?.[0] && upload(e.target.files[0])} />
        {progress !== null && <div className="bar"><div style={{ width: `${Math.round(progress * 100)}%` }} /></div>}
        <p className="hint">Resmî veriler: <code>data/official/&lt;sürüm&gt;/</code> klasörüne kopyalayın; resmî günlük AIS dosyaları “Gerçek AIS” sekmesinden içe aktarılır. Ham dosyalar değiştirilmez.</p>
      </div>
      {list === null && <div className="loading">Veri setleri yükleniyor…</div>}
      {list?.length === 0 && <div className="empty">Veri seti bulunamadı.</div>}
      {list?.map((d) => (
        <section key={d.dataset_id} className="ds">
          <header>
            <span className={`badge origin-${d.origin}`}>{d.origin.toUpperCase()}</span>
            <b>{d.version}</b>
            <span className="dim mono" title={d.provenance.sha256}>#{d.provenance.sha256.slice(0, 8)}</span>
          </header>
          {d.provenance.note && <p className="note">{d.provenance.note}</p>}
          <ul>
            {d.files.map((f) => {
              const k = `${d.dataset_id}/${f.rel_path}`;
              return (
                <li key={k}>
                  <div className="fname"><span>{f.rel_path}</span><span className="dim">{fmtSize(f.size_bytes)}</span></div>
                  <div className="actions">
                    <button disabled={!!busy} onClick={() => run(k + "s", async () => { setReport(null); setSchema(await api.schema(d.dataset_id, f.rel_path)); })}>
                      {busy === k + "s" ? "…" : "Şema"}</button>
                    {isMap(f.rel_path)
                      ? <button disabled={!!busy} onClick={() => onShowMap(d.dataset_id)}>Haritada göster</button>
                      : <>
                        <button disabled={!!busy} onClick={() => run(k + "n", async () => { setSchema(null); setReport(await api.normalize(d.dataset_id, f.rel_path)); setNormalized((x) => new Set(x).add(k)); })}>
                          {busy === k + "n" ? "İşleniyor…" : "Normalize et"}</button>
                        <button disabled={!!busy || !normalized.has(k)} title={normalized.has(k) ? "Normalize edilmiş izleri haritada göster" : "Önce “Normalize et”"} onClick={() => run(k + "t", async () => onTracks(f.rel_path, d.origin, await api.tracks(d.dataset_id, f.rel_path)))}>
                          {busy === k + "t" ? "…" : "İzler"}</button>
                      </>}
                  </div>
                </li>
              );
            })}
          </ul>
        </section>
      ))}
      {schema && (
        <section className="report">
          <header><b>Şema · {schema.file}</b><button className="x" onClick={() => setSchema(null)}>×</button></header>
          <dl>
            <dt>Düzen</dt><dd>{schema.layout}{schema.list_key ? ` [${schema.list_key}]` : ""}</dd>
            <dt>Rol tahmini</dt><dd>{schema.role_guess}</dd>
            <dt>Örneklem</dt><dd>{schema.sampled} kayıt · {schema.fields.length} alan</dd>
          </dl>
          <table><thead><tr><th>Kanonik</th><th>Kaynak alan</th><th>Güven</th></tr></thead><tbody>
            {Object.entries(schema.proposed_mapping).map(([c, src]) => (
              <tr key={c}><td>{c}</td><td className="mono">{src}</td><td>{schema.mapping_confidence[c]?.toFixed(1)}</td></tr>))}
          </tbody></table>
          {schema.notes.map((n) => <p key={n} className="warn">{n}</p>)}
        </section>
      )}
      {report && (
        <section className="report">
          <header><b>Doğrulama · {report.file}</b><button className="x" onClick={() => setReport(null)}>×</button></header>
          <dl>
            <dt>Girdi / Çıktı</dt><dd>{report.rows_in} / {report.rows_out}</dd>
            <dt>Atılan</dt><dd>{Object.entries(report.dropped).map(([k, v]) => `${k}: ${v}`).join(", ") || "0"}</dd>
            <dt>Kopya</dt><dd>{report.duplicates_removed}</dd>
            <dt>Geçersiz MMSI</dt><dd>{report.invalid_mmsi} (işaretlendi)</dd>
            <dt>Sentinel→boş</dt><dd>{Object.entries(report.sentinel_nulls).filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`).join(", ") || "0"}</dd>
            <dt>Gemi</dt><dd>{report.unique_mmsi}</dd>
            <dt>Zaman</dt><dd className="mono">{report.time_start?.slice(0, 19)} → {report.time_end?.slice(0, 19)}</dd>
            <dt>Dönüşümler</dt><dd>{report.transforms.join(", ")}</dd>
          </dl>
        </section>
      )}
    </div>
  );
}
