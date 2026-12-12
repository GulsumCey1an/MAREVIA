// Official-scenario session state machine (lives in App, survives tab switches).
// idle → calculating → loading → ready → playing ⇄ paused → completed ; any → cancelled | error ; reset → idle
// Every async action carries a request id; responses for an older id are ignored (no stale overwrite).
import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "./api/client";
import type { OfficialPolicy, OfficialRun, OfficialScenarioSummary } from "./api/types";

export type Phase = "idle" | "loading" | "calculating" | "ready" | "playing" | "paused" | "completed" | "cancelled" | "error";

export const PHASE_TR: Record<Phase, string> = {
  idle: "HAZIR DEĞİL · simülasyonu başlatın", loading: "SONUÇ YÜKLENİYOR", calculating: "HESAPLANIYOR",
  ready: "HAZIR · oynatmaya basın", playing: "OYNATILIYOR", paused: "DURAKLATILDI", completed: "BİTTİ",
  cancelled: "İPTAL EDİLDİ", error: "HATA",
};

export interface OfficialSession {
  phase: Phase; message: string; progress: string;
  selected: OfficialScenarioSummary | null; policy: OfficialPolicy;
  run: OfficialRun | null; step: number; speed: number;
  select: (s: OfficialScenarioSummary | null) => void; setPolicy: (p: OfficialPolicy) => void;
  start: () => void; cancel: () => void; open: (key: string, policy: OfficialPolicy) => void;
  play: () => void; pause: (why?: string) => void; stop: () => void; reset: () => void;
  stepTo: (k: number) => void; setSpeed: (s: number) => void; runsVersion: number;
}

const JOB_TIMEOUT_MS = 10 * 60 * 1000;
const POLL_MS = 700;

export function useOfficialSession(onError: (e: unknown) => void, notify: (k: "info" | "error", t: string) => void): OfficialSession {
  const [phase, setPhase] = useState<Phase>("idle");
  const [message, setMessage] = useState("Bir senaryo seçin");
  const [progress, setProgress] = useState("");
  const [selected, setSelected] = useState<OfficialScenarioSummary | null>(null);
  const [policy, setPolicyState] = useState<OfficialPolicy>("ai");
  const [run, setRun] = useState<OfficialRun | null>(null);
  const [step, setStep] = useState(0);
  const [speed, setSpeedState] = useState(10);
  const [runsVersion, setRunsVersion] = useState(0);
  const req = useRef(0);
  const job = useRef<string | null>(null);

  const cancelJob = () => { if (job.current) { api.jobCancel(job.current).catch(() => undefined); job.current = null; } };

  const select = useCallback((s: OfficialScenarioSummary | null) => {
    req.current++;                      // drop any pending response for the previous selection
    cancelJob();
    setSelected(s); setRun(null); setStep(0); setProgress("");
    setPhase("idle"); setMessage(s ? `${s.senaryo_id} seçildi · başlangıç konumu gösteriliyor` : "Bir senaryo seçin");
  }, []);

  const setPolicy = useCallback((p: OfficialPolicy) => setPolicyState(p), []);

  const load = useCallback(async (id: number, key: string, p: OfficialPolicy) => {
    setPhase("loading"); setMessage("Sonuç yükleniyor…");
    const r = await api.offGetRun(key, p);
    if (id !== req.current) return;      // stale
    setRun(r); setStep(0); setProgress("");
    setPhase("playing"); setMessage(`${r.scenario.senaryo_id} · sonuç yüklendi, oynatılıyor`);
    setRunsVersion((v) => v + 1);
  }, []);

  const start = useCallback(() => {
    if (!selected) return;
    const id = ++req.current;
    cancelJob();
    const key = selected.key, p = policy;
    setRun(null); setStep(0); setPhase("calculating"); setMessage("Hesaplama başlatıldı"); setProgress("");
    (async () => {
      try {
        let j = await api.offRun(key, p);
        job.current = j.id;
        const t0 = Date.now();
        while (j.status === "running") {
          if (id !== req.current) return;
          if (Date.now() - t0 > JOB_TIMEOUT_MS) { cancelJob(); throw new Error("Hesaplama 10 dakikada bitmedi ve iptal edildi."); }
          setProgress(j.progress || "çalışıyor");
          await new Promise((res) => setTimeout(res, POLL_MS));
          j = await api.job(j.id);
        }
        job.current = null;
        if (id !== req.current) return;
        if (j.status === "cancelled") { setPhase("cancelled"); setMessage("Hesaplama iptal edildi"); return; }
        if (j.status === "error") throw new Error(j.error ?? "bilinmeyen hata");
        notify("info", `Hesaplama bitti (${j.seconds ?? "?"} s) · sonuç oynatıcıya yüklendi`);
        await load(id, key, p);
      } catch (e) {
        if (id !== req.current) return;
        setPhase("error"); setMessage(`Hesaplama başarısız: ${e instanceof Error ? e.message : String(e)}`); onError(e);
      }
    })();
  }, [selected, policy, load, notify, onError]);

  const cancel = useCallback(() => {
    req.current++; cancelJob();
    setPhase("cancelled"); setMessage("Kullanıcı iptal etti"); setProgress("");
  }, []);

  const open = useCallback((key: string, p: OfficialPolicy) => {
    const id = ++req.current;
    cancelJob();
    load(id, key, p).catch((e) => { if (id === req.current) { setPhase("error"); setMessage(`Sonuç açılamadı: ${e instanceof Error ? e.message : e}`); onError(e); } });
  }, [load, onError]);

  const n = run?.trajectory.length ?? 0;
  const play = useCallback(() => {
    if (!run) return;
    if (step >= n - 1) setStep(0);
    setPhase("playing"); setMessage("Oynatılıyor");
  }, [run, step, n]);
  const pause = useCallback((why = "kullanıcı") => { if (run) { setPhase("paused"); setMessage(`Duraklatıldı · ${why}`); } }, [run]);
  const stop = useCallback(() => { if (run) { setStep(0); setPhase("ready"); setMessage("Durduruldu · başa alındı"); } }, [run]);
  const reset = useCallback(() => { select(selected); }, [select, selected]);
  const stepTo = useCallback((k: number) => {
    if (!run) return;
    const kk = Math.max(0, Math.min(n - 1, k));
    setStep(kk);
    if (phase === "playing") { setPhase("paused"); setMessage("Duraklatıldı · elle adım / konum seçimi"); }
    else if (kk >= n - 1) { setPhase("completed"); setMessage(run.status === "completed" ? "Bitti · çıkış enlemine ulaşıldı" : "Bitti · zaman aşımı"); }
    else if (phase === "completed" || phase === "ready") { setPhase("paused"); setMessage("Duraklatıldı"); }
  }, [run, n, phase]);
  const setSpeed = useCallback((s: number) => setSpeedState(s), []);

  // playback clock: one decision step per (adim_sn / speed) seconds
  useEffect(() => {
    if (phase !== "playing" || !run) return;
    const h = setInterval(() => setStep((k) => {
      if (k >= n - 1) {
        setPhase("completed");
        setMessage(run.status === "completed" ? "Bitti · çıkış enlemine ulaşıldı" : "Bitti · zaman aşımı");
        return k;
      }
      return k + 1;
    }), Math.max(30, (run.scenario.adim_sn / speed) * 1000));
    return () => clearInterval(h);
  }, [phase, run, speed, n]);

  return { phase, message, progress, selected, policy, run, step, speed, select, setPolicy, start, cancel, open, play, pause, stop, reset, stepTo, setSpeed, runsVersion };
}
