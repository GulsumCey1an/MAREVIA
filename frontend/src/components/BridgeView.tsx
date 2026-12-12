import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { api } from "../api/client";
import type { LocalLand, RiskLevel, VizFrame } from "../api/types";
import { enu, fmt, mmss, nm } from "../geo";
import { ENC_TR, LEVEL_COLOR, LEVEL_TR } from "../ui";

// SIMULATED 3D bridge view (not a camera feed): targets at true relative ENU position/heading, camera on the own
// bridge. AR-style overlays: risk-coloured hulls, floating labels with CPA/TCPA for risky targets, own predicted
// path on the water, CPA markers, OSM land extruded at a nominal height (visual only; no terrain heights in data).
const EYE_H = 30; // m above waterline (assumed bridge eye height)
const LAND_H = 25; // nominal land extrusion height (visual, not measured)
const BRIDGE_H = 45; // nominal bridge deck height (visual, not measured)
const RANK: Record<string, number> = { critical: 5, high: 4, medium: 3, low: 2, unknown: 1, none: 0 };

function label(text: string, color: string): THREE.Sprite {
  const c = document.createElement("canvas");
  const g = c.getContext("2d")!;
  const lines = text.split("\n");
  c.width = 512; c.height = 64 * lines.length;
  g.fillStyle = "rgba(6,9,13,0.78)"; g.fillRect(0, 0, c.width, c.height);
  g.strokeStyle = color; g.lineWidth = 4; g.strokeRect(2, 2, c.width - 4, c.height - 4);
  g.fillStyle = color; g.font = "bold 34px monospace";
  lines.forEach((l, i) => g.fillText(l, 16, 46 + i * 60));
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: new THREE.CanvasTexture(c), depthTest: false }));
  s.userData.text = text;
  return s;
}

interface Ctx {
  r: THREE.WebGLRenderer; scene: THREE.Scene; cam: THREE.PerspectiveCamera; ships: Map<string, THREE.Mesh>;
  labels: Map<string, THREE.Sprite>; land: THREE.Group; path: THREE.Line; cpaPts: THREE.Group; landCenter: [number, number] | null;
}

export function BridgeView({ frame, tall, official }: { frame: VizFrame | null; tall?: boolean; official?: boolean }) {
  const el = useRef<HTMLDivElement>(null);
  const ctx = useRef<Ctx | null>(null);
  const [land, setLand] = useState<LocalLand | null>(null);
  const [view, setView] = useState<"bow" | "port" | "stbd" | "aft">("bow");
  const fetching = useRef(false);

  useEffect(() => {
    const host = el.current!;
    let r: THREE.WebGLRenderer;
    try { r = new THREE.WebGLRenderer({ antialias: true }); } catch { host.textContent = "WebGL kullanılamıyor"; return; }
    r.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    host.appendChild(r.domElement);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#0d1b2a");
    scene.fog = new THREE.Fog("#0d1b2a", 2500, 9000);
    const cam = new THREE.PerspectiveCamera(60, 1, 1, 20000);
    scene.add(new THREE.HemisphereLight("#9fc6e8", "#0a1622", 1.2));
    const sun = new THREE.DirectionalLight("#ffffff", 0.8); sun.position.set(500, 1000, 300); scene.add(sun);
    const sea = new THREE.Mesh(new THREE.PlaneGeometry(40000, 40000), new THREE.MeshStandardMaterial({ color: "#0e3550", roughness: 0.9 }));
    sea.rotation.x = -Math.PI / 2; scene.add(sea);
    const grid = new THREE.PolarGridHelper(3704, 12, 4, 64, "#2d5878", "#1d3d55"); // rings every 0.5 nm up to 2 nm
    grid.position.y = 0.5; scene.add(grid);
    const landG = new THREE.Group(); scene.add(landG);
    const path = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: "#3dd6d0" }));
    path.position.y = 1; scene.add(path);
    const cpaPts = new THREE.Group(); scene.add(cpaPts);
    ctx.current = { r, scene, cam, ships: new Map(), labels: new Map(), land: landG, path, cpaPts, landCenter: null };
    const resize = () => { const w = host.clientWidth, h = host.clientHeight; r.setSize(w, h); cam.aspect = w / Math.max(h, 1); cam.updateProjectionMatrix(); };
    const ro = new ResizeObserver(resize); ro.observe(host); resize();
    let raf = 0;
    const loop = () => { r.render(scene, cam); raf = requestAnimationFrame(loop); };
    loop();
    return () => { cancelAnimationFrame(raf); ro.disconnect(); r.dispose(); host.innerHTML = ""; ctx.current = null; };
  }, []);

  // Land around the own ship: official ENC (LNDARE + BRIDGE) in the official workspace, otherwise OSM
  const srcKey = official ? "enc" : "osm";
  const srcRef = useRef(srcKey); // refetched when the ship moved > 2 km or the source changed
  const own = frame?.vessels.find((v) => v.is_own_ship) ?? null;
  useEffect(() => {
    const c = ctx.current;
    if (!own || !c || fetching.current || frame?.origin === "synthetic") return;
    const switched = srcRef.current !== srcKey;
    if (land && !switched) { const [dx, dy] = enu(land.lat, land.lon, own.lat, own.lon); if (Math.hypot(dx, dy) < 2000) return; }
    srcRef.current = srcKey;
    fetching.current = true;
    (official ? api.officialLocal(own.lat, own.lon, 7000) : api.basemapLocal(own.lat, own.lon, 7000)).then((l) => {
      setLand(l);
      c.land.clear();
      const add = (polys: LocalLand["polygons"], mat: THREE.Material, h: number, z: number) => {
        for (const p of polys) {
          const shape = new THREE.Shape(p.outer.map(([x, y]) => new THREE.Vector2(x, y)));
          for (const hh of p.holes) shape.holes.push(new THREE.Path(hh.map(([x, y]) => new THREE.Vector2(x, y))));
          const m = new THREE.Mesh(new THREE.ExtrudeGeometry(shape, { depth: h, bevelEnabled: false }), mat);
          m.rotation.x = -Math.PI / 2;
          m.position.y = z;
          c.land.add(m);
        }
      };
      add(l.polygons, new THREE.MeshStandardMaterial({ color: "#2a3a30", roughness: 1 }), LAND_H, 0);
      // bridge decks: thin slab at a nominal deck height (visual only)
      if (l.bridges) add(l.bridges, new THREE.MeshStandardMaterial({ color: "#e08a4a", roughness: 0.6 }), 4, BRIDGE_H);
      c.landCenter = [l.lat, l.lon];
    }).catch(() => { c.land.clear(); setLand(null); /* no land data: open water view */ }).finally(() => { fetching.current = false; });
  }, [own?.lat, own?.lon, frame?.origin, srcKey]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    const c = ctx.current;
    if (!c || !frame || !own) return;
    const ass = new Map((frame.assessments ?? []).map((a) => [a.target_id, a]));
    const seen = new Set<string>();
    for (const v of frame.vessels) {
      seen.add(v.vessel_id);
      let mesh = c.ships.get(v.vessel_id);
      const L = v.dims?.length_m ?? 50, B = v.dims?.beam_m ?? 10;
      const lv: RiskLevel = ass.get(v.vessel_id)?.risk_level ?? "none";
      if (!mesh) {
        mesh = new THREE.Mesh(new THREE.BoxGeometry(B, 12, L), new THREE.MeshStandardMaterial({ color: "#e8edf2" }));
        c.scene.add(mesh); c.ships.set(v.vessel_id, mesh);
      }
      (mesh.material as THREE.MeshStandardMaterial).color.set(v.is_own_ship ? "#3dd6d0" : RANK[lv] >= 2 ? LEVEL_COLOR[lv] : "#c7d3de");
      (mesh.material as THREE.MeshStandardMaterial).emissive.set(RANK[lv] >= 4 ? LEVEL_COLOR[lv] : "#000000");
      const [x, y] = enu(own.lat, own.lon, v.lat, v.lon);
      mesh.position.set(x, 6, -y); // three: -z = north
      mesh.rotation.y = -((v.heading_deg ?? v.cog_deg ?? 0) * Math.PI) / 180;
      mesh.visible = !v.is_own_ship;
      // AR label for medium+ risk targets
      const a = ass.get(v.vessel_id);
      const want = !v.is_own_ship && a && RANK[a.risk_level] >= 3;
      let s = c.labels.get(v.vessel_id);
      if (want) {
        const text = `${v.name ?? v.vessel_id} · ${LEVEL_TR[a!.risk_level]}\nCPA ${fmt(nm(a!.cpa_m), 2)}nm TCPA ${a!.tcpa_s < 0 ? "açılıyor" : mmss(a!.tcpa_s)}`;
        if (!s || s.userData.text !== text) {
          if (s) c.scene.remove(s);
          s = label(text, LEVEL_COLOR[a!.risk_level]);
          c.scene.add(s); c.labels.set(v.vessel_id, s);
        }
        const d = Math.hypot(x, y);
        const k = Math.max(d / 900, 0.25);
        s.scale.set(160 * k, 40 * k, 1);
        s.position.set(x, 40 + 30 * k, -y);
      } else if (s) { c.scene.remove(s); c.labels.delete(v.vessel_id); }
    }
    for (const [id, m] of c.ships) if (!seen.has(id)) { c.scene.remove(m); c.ships.delete(id); }
    for (const [id, s] of c.labels) if (!seen.has(id)) { c.scene.remove(s); c.labels.delete(id); }
    // land offset (polygons are relative to their fetch centre)
    if (c.landCenter) { const [dx, dy] = enu(own.lat, own.lon, c.landCenter[0], c.landCenter[1]); c.land.position.set(dx, 0, -dy); }
    // own predicted path on the water
    const op = (frame.predictions ?? []).find((p) => p.kind === "own");
    c.path.geometry.dispose();
    c.path.geometry = new THREE.BufferGeometry().setFromPoints((op?.pts ?? []).map(([la, lo]) => { const [px, py] = enu(own.lat, own.lon, la, lo); return new THREE.Vector3(px, 0, -py); }));
    // CPA markers (risky targets): small rings where the target will be at TCPA
    c.cpaPts.clear();
    for (const a of frame.assessments ?? []) {
      if (RANK[a.risk_level] < 3 || a.tcpa_s <= 0) continue;
      const t = frame.vessels.find((v) => v.vessel_id === a.target_id);
      if (!t || t.sog_kn == null || t.cog_deg == null) continue;
      const [tx, ty] = enu(own.lat, own.lon, t.lat, t.lon);
      const d = (t.sog_kn * 1852 / 3600) * a.tcpa_s, cr = (t.cog_deg * Math.PI) / 180;
      const ring = new THREE.Mesh(new THREE.RingGeometry(25, 35, 24), new THREE.MeshBasicMaterial({ color: LEVEL_COLOR[a.risk_level], side: THREE.DoubleSide }));
      ring.rotation.x = -Math.PI / 2;
      ring.position.set(tx + Math.sin(cr) * d, 1.5, -(ty + Math.cos(cr) * d));
      c.cpaPts.add(ring);
    }
    const look = { bow: 0, stbd: 90, aft: 180, port: 270 }[view];
    const h = (((own.heading_deg ?? own.cog_deg ?? 0) + look) * Math.PI) / 180;
    const hh = ((own.heading_deg ?? own.cog_deg ?? 0) * Math.PI) / 180;
    const L = own.dims?.length_m ?? 150;
    const bx = -Math.sin(hh) * L * 0.4, bz = Math.cos(hh) * L * 0.4; // bridge ~0.4 L aft of centre
    c.cam.position.set(bx, EYE_H, bz);
    c.cam.lookAt(bx + Math.sin(h) * 1000, EYE_H - 20, bz - Math.cos(h) * 1000);
  }, [frame, view]); // eslint-disable-line react-hooks/exhaustive-deps

  const top = [...(frame?.assessments ?? [])].sort((a, b) => b.risk_score - a.risk_score)[0];
  return (
    <section className="card bridge">
      <h3>3D Köprü Üstü <span className="dim small" title={official ? "Kamera görüntüsü değildir; konumlar resmî simülasyondan, kara ve köprüler resmî ENC haritasından nominal yükseklikle çizilir" : "Kamera görüntüsü değildir; konumlar AIS/simülasyondan, kara OSM'den nominal yükseklikle çizilir"}>SİMÜLE GÖRÜNÜM</span>
        <span className="seg mini">{(["port", "bow", "stbd", "aft"] as const).map((k) => (
          <button key={k} className={view === k ? "on" : ""} onClick={() => setView(k)} title="Bakış yönü">{{ port: "İsk", bow: "Baş", stbd: "Snc", aft: "Kıç" }[k]}</button>))}</span>
      </h3>
      <div className={`bridge-canvas ${tall ? "tall" : ""}`}>
        <div ref={el} className="gl" />
        {!frame && <div className="overlay">Senaryo yüklenince etkinleşir</div>}
        {own && (
          <div className="hud">
            <div>PRUVA <b>{fmt(own.heading_deg ?? own.cog_deg, 0)}°</b> · SOG <b>{fmt(own.sog_kn)}</b> kn</div>
            {top && top.risk_level !== "none" ? (
              <div style={{ color: LEVEL_COLOR[top.risk_level] }}>EN RİSKLİ: {frame?.vessels.find((v) => v.vessel_id === top.target_id)?.name ?? top.target_id}
                {" · "}{ENC_TR[top.encounter] ?? top.encounter} · CPA {fmt(nm(top.cpa_m), 2)} nm</div>
            ) : <div className="dim">Riskli hedef yok</div>}
            <div className="dim">{frame?.origin === "synthetic" ? "Sentetik senaryo: kara çizilmez" : land ? (official ? `Kara/köprü: resmî ENC haritası (LNDARE/BRIDGE), nominal yükseklik ${LAND_H} m / köprü ${BRIDGE_H} m (görsel)` : `Kara: OSM, nominal ${LAND_H} m (ölçüsüz)`) : "Kara verisi yok"} · halkalar 0.5 nm</div>
          </div>
        )}
      </div>
    </section>
  );
}
