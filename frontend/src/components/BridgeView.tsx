import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { api } from "../api/client";
import type { LocalLand, RiskLevel, VizFrame } from "../api/types";
import { enu, fmt, mmss, nm, utcAt } from "../geo";
import { LEVEL_COLOR, LEVEL_TR } from "../ui";
import { Cockpit } from "../three3d/cockpit";
import { makeSea, makeSky, SKY, SUN_DIR } from "../three3d/skysea";
import { freeboard, KIND_TR, kindOf, shipModel, SHIP_MAT, WAKE_MAT, wakeGeom, type ShipKind } from "../three3d/ships";
import { buildScenery, disposeGroup, sizeSprite, textSprite, type SceneryInfo } from "../three3d/terrain";

// SİMÜLE 3D köprü üstü görünümü (kamera görüntüsü değildir). Gemi konum/pruva/boyutları simülasyon karesinden
// (2D harita ile aynı kare, ara değer yok). RESMÎ ENC geometrisi ile TEMSİLİ manzara ayrı tutulur ve HUD'da belirtilir.
const REF: [number, number] = [41.05, 29.03]; // temsili sahne için sabit mutlak referans (yalnız görsel)
const FETCH_R = 10000;
const RANK: Record<string, number> = { critical: 5, high: 4, medium: 3, low: 2, unknown: 1, none: 0 };
type View = "bow" | "port" | "stbd" | "aft";
const VIEW_DEG: Record<View, number> = { bow: 0, stbd: 90, aft: 180, port: 270 };

interface ShipObj { g: THREE.Group; hull: THREE.Mesh; house: THREE.Mesh; wake: THREE.Mesh; ring: THREE.Mesh; key: string }
interface OwnState { hdg: number; L: number; B: number; eyeY: number; bridgeZ: number; fb: number }
interface Ctx {
  r: THREE.WebGLRenderer; scene: THREE.Scene; cam: THREE.PerspectiveCamera; hud: THREE.Scene; cockpit: Cockpit;
  ships: Map<string, ShipObj>; labels: Map<string, THREE.Sprite>; scenery: THREE.Group; overlay: THREE.Group;
  path: THREE.Line; cpaPts: THREE.Group; rings: THREE.Group; landCenter: [number, number] | null;
  seaU: Record<string, THREE.IUniform>; own: OwnState | null;
  look: { yaw: number; pitch: number; az: number; el: number; dist: number; fov: number };
}

/** Risk düzeyi: tavsiye modunda kaptanın değerlendirmesi; resmî modda yalnızca GÖRSEL bant (resmî CPA değeri ile). */
function bandFromCpa(cpa_m: number, tcpa_s: number, range_m: number): RiskLevel {
  if (tcpa_s < 0) return range_m < 926 ? "low" : "none";
  if (cpa_m < 0.25 * 1852 && tcpa_s < 900) return "high";
  if (cpa_m < 0.5 * 1852 && tcpa_s < 1200) return "medium";
  return range_m < 2 * 1852 ? "low" : "none";
}

export function BridgeView({ frame, tall, official }: { frame: VizFrame | null; tall?: boolean; official?: boolean }) {
  const el = useRef<HTMLDivElement>(null);
  const card = useRef<HTMLElement>(null);
  const ctx = useRef<Ctx | null>(null);
  const [land, setLand] = useState<LocalLand | null>(null);
  const [info, setInfo] = useState<SceneryInfo | null>(null);
  const [view, setView] = useState<View>("bow");
  const [mode, setMode] = useState<"cockpit" | "external">("cockpit");
  const [overlay, setOverlay] = useState(true);
  const [legend, setLegend] = useState(false);
  const [fs, setFs] = useState(false);
  const [glErr, setGlErr] = useState<string | null>(null);
  const fetching = useRef(false);
  const modeRef = useRef(mode); modeRef.current = mode;
  const viewRef = useRef(view); viewRef.current = view;

  // ---------- kurulum ----------
  useEffect(() => {
    const host = el.current!;
    let r: THREE.WebGLRenderer;
    try { r = new THREE.WebGLRenderer({ antialias: true, logarithmicDepthBuffer: true, powerPreference: "high-performance" }); }
    catch { setGlErr("WebGL kullanılamıyor (tarayıcı/GPU)"); return; }
    r.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    r.toneMapping = THREE.ACESFilmicToneMapping; r.toneMappingExposure = 0.95;
    r.outputColorSpace = THREE.SRGBColorSpace;
    r.autoClear = false;
    host.appendChild(r.domElement);
    r.domElement.dataset.testid = "bridge-gl";
    const scene = new THREE.Scene();
    scene.background = SKY.fog.clone();
    scene.fog = new THREE.Fog(SKY.fog, 2500, 17000);
    const cam = new THREE.PerspectiveCamera(60, 1, 1.5, 40000);
    scene.add(makeSky());
    scene.add(new THREE.HemisphereLight("#d6e6f5", "#4b4a3c", 1.35));
    const sun = new THREE.DirectionalLight("#fff1dc", 2.4); sun.position.copy(SUN_DIR).multiplyScalar(1000); scene.add(sun);
    const sea = makeSea(); scene.add(sea.mesh);
    const scenery = new THREE.Group(); scene.add(scenery);
    const overlayG = new THREE.Group(); scene.add(overlayG);
    const path = new THREE.Line(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: "#3dd6d0", depthTest: false, transparent: true }));
    path.position.y = 1.5; path.renderOrder = 5; overlayG.add(path);
    const cpaPts = new THREE.Group(); overlayG.add(cpaPts);
    const rings = new THREE.Group(); overlayG.add(rings);
    for (const k of [1, 2, 3, 4]) { // 0.5 nm aralıklı mesafe halkaları
      const rg = new THREE.Mesh(new THREE.RingGeometry(926 * k - 4, 926 * k + 4, 160), new THREE.MeshBasicMaterial({ color: "#3dd6d0", transparent: true, opacity: 0.35, depthWrite: false }));
      rg.rotation.x = -Math.PI / 2; rg.position.y = 0.6; rings.add(rg);
    }
    const hud = new THREE.Scene();
    const cockpit = new Cockpit(10);
    ctx.current = {
      r, scene, cam, hud, cockpit, ships: new Map(), labels: new Map(), scenery, overlay: overlayG, path, cpaPts, rings, landCenter: null,
      seaU: sea.uniforms, own: null, look: { yaw: 0, pitch: -4, az: 160, el: 14, dist: 0, fov: 60 },
    };
    const resize = () => {
      const w = host.clientWidth, h = host.clientHeight; r.setSize(w, h);
      for (const c of [cam, cockpit.cam]) { c.aspect = w / Math.max(h, 1); c.updateProjectionMatrix(); }
    };
    const ro = new ResizeObserver(resize); ro.observe(host); resize();
    // fare: kokpitte bakış (sürükle), dış görünümde yörünge; tekerlek: yakınlaştırma; çift tık: sıfırla
    let drag: { x: number; y: number } | null = null;
    const down = (e: PointerEvent) => { drag = { x: e.clientX, y: e.clientY }; host.setPointerCapture(e.pointerId); };
    const move = (e: PointerEvent) => {
      const c = ctx.current; if (!drag || !c) return;
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag = { x: e.clientX, y: e.clientY };
      if (modeRef.current === "cockpit") { c.look.yaw -= dx * 0.2; c.look.pitch = Math.max(-40, Math.min(30, c.look.pitch + dy * 0.15)); }
      else { c.look.az -= dx * 0.3; c.look.el = Math.max(3, Math.min(80, c.look.el + dy * 0.2)); }
    };
    const up = () => { drag = null; };
    const wheel = (e: WheelEvent) => {
      const c = ctx.current; if (!c) return; e.preventDefault();
      if (modeRef.current === "cockpit") c.look.fov = Math.max(20, Math.min(75, c.look.fov + Math.sign(e.deltaY) * 4));
      else c.look.dist = Math.max(0.3, Math.min(12, (c.look.dist || 2.2) * (e.deltaY > 0 ? 1.12 : 0.89)));
    };
    const dbl = () => { const c = ctx.current; if (c) Object.assign(c.look, { yaw: 0, pitch: -4, az: 160, el: 14, dist: 0, fov: 60 }); };
    host.addEventListener("pointerdown", down); host.addEventListener("pointermove", move);
    host.addEventListener("pointerup", up); host.addEventListener("pointercancel", up);
    host.addEventListener("wheel", wheel, { passive: false }); host.addEventListener("dblclick", dbl);

    const qShip = new THREE.Quaternion(), qLook = new THREE.Quaternion(), eY = new THREE.Vector3(0, 1, 0), E = new THREE.Euler(0, 0, 0, "YXZ");
    const v = new THREE.Vector3();
    const t0 = performance.now();
    let raf = 0;
    const loop = () => {
      raf = requestAnimationFrame(loop);
      const c = ctx.current; if (!c) return;
      c.seaU.uTime.value = (performance.now() - t0) / 1000;
      const o = c.own;
      const cockpitOn = modeRef.current === "cockpit" && !!o;
      if (o) {
        qShip.setFromAxisAngle(eY, (-o.hdg * Math.PI) / 180);
        if (cockpitOn) {
          E.set((c.look.pitch * Math.PI) / 180, (-(VIEW_DEG[viewRef.current] + c.look.yaw) * Math.PI) / 180, 0); qLook.setFromEuler(E);
          v.set(0, o.eyeY, o.bridgeZ + 1.6).applyQuaternion(qShip);
          cam.position.copy(v); cam.quaternion.copy(qShip).multiply(qLook);
          cockpit.cam.quaternion.copy(qLook); cockpit.cam.position.set(0, 0, 0);
        } else {
          const d = (c.look.dist || 2.2) * Math.max(o.L, 60), az = ((c.look.az + VIEW_DEG[viewRef.current]) * Math.PI) / 180, el = (c.look.el * Math.PI) / 180;
          v.set(Math.sin(az) * Math.cos(el) * d, Math.sin(el) * d + o.fb, Math.cos(az) * Math.cos(el) * d).applyQuaternion(qShip);
          cam.position.copy(v); cam.lookAt(0, o.fb + 8, 0);
        }
        const own = c.ships.get("__own__") ?? [...c.ships.values()].find((s) => s.g.userData.own);
        if (own) own.house.visible = !cockpitOn;
      } else { cam.position.set(0, 30, 0); cam.lookAt(0, 25, -1000); }
      if (cam.fov !== c.look.fov) { cam.fov = c.look.fov; cockpit.cam.fov = c.look.fov; cam.updateProjectionMatrix(); cockpit.cam.updateProjectionMatrix(); }
      // etiket ayıklama: ekranda çakışan etiketleri yukarı kaydır (yalnız görsel yerleşim)
      if (c.labels.size > 1) {
        cam.updateMatrixWorld(); const P = cam.projectionMatrix.elements, placed: number[][] = [];
        const labs = [...c.labels.values()].map((s) => { s.center.set(0.5, 0.5); v.copy(s.position).project(cam); return { s, x: v.x, y: v.y, z: v.z, w: s.scale.x * P[0], h: s.scale.y * P[5] }; })
          .filter((l) => l.z < 1).sort((a, b) => a.y - b.y);
        for (const l of labs) {
          let k = 0;
          while (k < 8 && placed.some(([x, y, w, h]) => Math.abs(l.x - x) < (l.w + w) / 2 && Math.abs(l.y + k * l.h - y) < (l.h + h) / 2 * 0.98)) k++;
          l.s.center.set(0.5, 0.5 - k); placed.push([l.x, l.y + k * l.h, l.w, l.h]);
        }
      }
      r.clear();
      r.render(scene, cam);
      if (cockpitOn) { r.clearDepth(); r.render(cockpit.scene, cockpit.cam); }
      r.clearDepth(); r.render(hud, cam);
    };
    loop();
    const onFs = () => setFs(document.fullscreenElement === card.current);
    document.addEventListener("fullscreenchange", onFs);
    return () => {
      cancelAnimationFrame(raf); ro.disconnect(); document.removeEventListener("fullscreenchange", onFs);
      host.removeEventListener("pointerdown", down); host.removeEventListener("pointermove", move);
      host.removeEventListener("pointerup", up); host.removeEventListener("pointercancel", up);
      host.removeEventListener("wheel", wheel); host.removeEventListener("dblclick", dbl);
      disposeGroup(scenery); cockpit.dispose(); r.dispose(); host.innerHTML = ""; ctx.current = null;
    };
  }, []);

  // ---------- kara / köprüler (resmî ENC veya OSM) ----------
  const srcKey = official ? "enc" : "osm";
  const srcRef = useRef(srcKey);
  const own = frame?.vessels.find((v) => v.is_own_ship) ?? null;
  useEffect(() => {
    const c = ctx.current;
    if (!own || !c || fetching.current) return;
    if (frame?.origin === "synthetic") { if (c.landCenter) { disposeGroup(c.scenery); c.landCenter = null; setLand(null); setInfo(null); } return; }
    const switched = srcRef.current !== srcKey;
    if (land && !switched) { const [dx, dy] = enu(land.lat, land.lon, own.lat, own.lon); if (Math.hypot(dx, dy) < 3000) return; }
    srcRef.current = srcKey;
    fetching.current = true;
    (official ? api.officialLocal(own.lat, own.lon, FETCH_R) : api.basemapLocal(own.lat, own.lon, FETCH_R)).then((l) => {
      const cc = ctx.current; if (!cc) return;
      const built = buildScenery(l, enu(REF[0], REF[1], l.lat, l.lon), !!official);
      disposeGroup(cc.scenery);
      cc.scenery.add(built.group);
      cc.landCenter = [l.lat, l.lon];
      const o = frame?.vessels.find((v) => v.is_own_ship);
      if (o) { const [dx, dy] = enu(o.lat, o.lon, l.lat, l.lon); cc.scenery.position.set(dx, 0, -dy); }
      setLand(l); setInfo(built.info);
    }).catch(() => { const cc = ctx.current; if (cc) { disposeGroup(cc.scenery); cc.landCenter = null; } setLand(null); setInfo(null); })
      .finally(() => { fetching.current = false; });
  }, [own?.lat, own?.lon, frame?.origin, srcKey]); // eslint-disable-line react-hooks/exhaustive-deps

  // ---------- kare → sahne ----------
  const levels = new Map<string, { lv: RiskLevel; cpa: number; tcpa: number; range: number }>();
  if (frame) {
    if (frame.assessments?.length) for (const a of frame.assessments) levels.set(a.target_id, { lv: a.risk_level, cpa: a.cpa_m, tcpa: a.tcpa_s, range: a.range_m });
    else for (const k of frame.cpa) levels.set(k.target_id, { lv: bandFromCpa(k.cpa_m, k.tcpa_s, k.range_m), cpa: k.cpa_m, tcpa: k.tcpa_s, range: k.range_m });
  }
  const advisory = !!frame?.assessments?.length;
  useEffect(() => {
    const c = ctx.current;
    if (!c || !frame || !own) return;
    const seen = new Set<string>();
    const ownHdg = own.heading_deg ?? own.cog_deg ?? 0;
    // etiket kalabalığını önle: en önemli 6 hedef (risk düzeyi, sonra CPA/menzil)
    const labelIds = new Set([...levels.entries()].filter(([, l]) => RANK[l.lv] >= 3 || l.range < 1.5 * 1852)
      .sort((a, b) => RANK[b[1].lv] - RANK[a[1].lv] || a[1].cpa - b[1].cpa || a[1].range - b[1].range).slice(0, 6).map(([k]) => k));
    for (const v of frame.vessels) {
      const id = v.is_own_ship ? "__own__" : v.vessel_id;
      seen.add(id);
      const kind: ShipKind = v.is_own_ship ? "tanker" : kindOf(v.ship_type);
      const L = v.dims?.length_m ?? (v.is_own_ship ? 180 : 40), B = v.dims?.beam_m ?? Math.max(4, L / 6.5);
      const model = shipModel(kind, L, B, v.is_own_ship);
      const key = `${kind}|${L.toFixed(0)}|${B.toFixed(0)}`;
      let s = c.ships.get(id);
      if (!s || s.key !== key) {
        if (s) c.scene.remove(s.g);
        const g = new THREE.Group();
        const hull = new THREE.Mesh(model.hull, SHIP_MAT), house = new THREE.Mesh(model.house, SHIP_MAT);
        const wake = new THREE.Mesh(wakeGeom(), WAKE_MAT); wake.position.set(0, 0.35, L / 2);
        const ring = new THREE.Mesh(new THREE.RingGeometry(0.62, 0.72, 48), new THREE.MeshBasicMaterial({ color: "#ffffff", transparent: true, opacity: 0.8, depthWrite: false, side: THREE.DoubleSide }));
        ring.rotation.x = -Math.PI / 2; ring.position.y = 0.8; ring.scale.setScalar(Math.max(L, 40));
        g.add(hull, house, wake, ring);
        g.userData = { own: v.is_own_ship, kind };
        c.scene.add(g);
        s = { g, hull, house, wake, ring, key };
        c.ships.set(id, s);
      }
      const [x, y] = enu(own.lat, own.lon, v.lat, v.lon);
      s.g.position.set(x, 0, -y);
      s.g.rotation.y = -((v.heading_deg ?? v.cog_deg ?? 0) * Math.PI) / 180;
      const sog = Math.max(0, v.sog_kn ?? 0);
      s.wake.visible = sog > 0.8;
      s.wake.scale.set(B, 1, Math.min(6 * L, 25 * sog + L * 0.4));
      const lv = levels.get(v.vessel_id);
      const showRing = overlay && !v.is_own_ship && !!lv && RANK[lv.lv] >= 3;
      s.ring.visible = showRing;
      if (showRing) (s.ring.material as THREE.MeshBasicMaterial).color.set(LEVEL_COLOR[lv!.lv]);
      if (v.is_own_ship) c.own = { hdg: ownHdg, L, B, eyeY: model.eyeY, bridgeZ: model.bridgeZ, fb: freeboard(L) };
      // AR etiketi
      let lab = c.labels.get(id);
      const want = overlay && !v.is_own_ship && lv && labelIds.has(v.vessel_id);
      if (want) {
        const tn = v.dims?.length_m ? `${KIND_TR[kind]} ${v.dims.length_m.toFixed(0)} m` : KIND_TR[kind];
        const text = `${v.name ?? v.vessel_id} · ${tn}\nCPA ${fmt(nm(lv!.cpa), 2)} nm · TCPA ${lv!.tcpa < 0 ? "açılıyor" : mmss(lv!.tcpa)}`;
        const color = RANK[lv!.lv] >= 2 ? LEVEL_COLOR[lv!.lv] : "#c7d3de";
        if (!lab || lab.userData.text !== text || lab.userData.color !== color) {
          if (lab) { c.hud.remove(lab); lab.material.map?.dispose(); lab.material.dispose(); }
          lab = textSprite(text, color); lab.userData.color = color; sizeSprite(lab, 0.026);
          c.hud.add(lab); c.labels.set(id, lab);
        }
        lab.position.set(x, Math.max(30, L * 0.25) + 25, -y);
      } else if (lab) { c.hud.remove(lab); lab.material.map?.dispose(); lab.material.dispose(); c.labels.delete(id); }
    }
    for (const [id, s] of c.ships) if (!seen.has(id)) { c.scene.remove(s.g); (s.ring.material as THREE.Material).dispose(); s.ring.geometry.dispose(); s.wake.geometry.dispose(); c.ships.delete(id); }
    for (const [id, s] of c.labels) if (!seen.has(id)) { c.hud.remove(s); s.material.map?.dispose(); s.material.dispose(); c.labels.delete(id); }
    // kara ofseti (poligonlar kendi çekim merkezine göre)
    if (c.landCenter) { const [dx, dy] = enu(own.lat, own.lon, c.landCenter[0], c.landCenter[1]); c.scenery.position.set(dx, 0, -dy); }
    // dalga deseni dünyaya sabit
    const [ax, ay] = enu(REF[0], REF[1], own.lat, own.lon); (c.seaU.uOff.value as THREE.Vector2).set(ax, -ay);
    // öngörülen rota + CPA işaretleri + halkalar
    c.overlay.visible = overlay;
    c.scenery.traverse((o) => { if (o.userData.overlay) o.visible = overlay; });
    const op = (frame.predictions ?? []).find((p) => p.kind === "own");
    c.path.geometry.dispose();
    c.path.geometry = new THREE.BufferGeometry().setFromPoints((op?.pts ?? []).map(([la, lo]) => { const [px, py] = enu(own.lat, own.lon, la, lo); return new THREE.Vector3(px, 0, -py); }));
    disposeGroup(c.cpaPts);
    for (const [tid, lv] of levels) {
      if (RANK[lv.lv] < 3 || lv.tcpa <= 0) continue;
      const t = frame.vessels.find((v) => v.vessel_id === tid);
      if (!t || t.sog_kn == null || t.cog_deg == null) continue;
      const [tx, ty] = enu(own.lat, own.lon, t.lat, t.lon);
      const d = (t.sog_kn * 1852 / 3600) * lv.tcpa, cr = (t.cog_deg * Math.PI) / 180;
      const ring = new THREE.Mesh(new THREE.RingGeometry(25, 35, 24), new THREE.MeshBasicMaterial({ color: LEVEL_COLOR[lv.lv], side: THREE.DoubleSide, depthWrite: false }));
      ring.rotation.x = -Math.PI / 2;
      ring.position.set(tx + Math.sin(cr) * d, 1.5, -(ty + Math.cos(cr) * d));
      c.cpaPts.add(ring);
    }
    // kokpit göstergeleri (aynı kare)
    const tg = frame.vessels.filter((v) => !v.is_own_ship).map((v) => {
      const [x, y] = enu(own.lat, own.lon, v.lat, v.lon), lv = levels.get(v.vessel_id);
      return { brg: ((Math.atan2(x, y) * 180) / Math.PI + 360) % 360, rng_m: Math.hypot(x, y), color: lv && RANK[lv.lv] >= 2 ? LEVEL_COLOR[lv.lv] : "#c7d3de" };
    });
    const nearest = [...levels.entries()].filter(([, l]) => l.tcpa >= 0).sort((a, b) => a[1].cpa - b[1].cpa)[0];
    c.cockpit.update({
      hdg: own.heading_deg ?? own.cog_deg ?? null, sog: own.sog_kn ?? null, cog: own.cog_deg ?? null,
      t: mmss(frame.t), utc: utcAt(frame.clock?.epoch_utc, frame.t),
      targets: tg, rangeNm: 3,
      near: nearest ? `EN YAKIN CPA ${fmt(nm(nearest[1].cpa), 2)} nm` : "Yaklaşan hedef yok",
      ai: frame.captain ? `KAPTAN: ${frame.captain.action ?? ""}` : official ? "Resmî senaryo · yapay zekâ kaptanı" : "",
    });
  }, [frame, overlay]); // eslint-disable-line react-hooks/exhaustive-deps

  const toggleFs = () => {
    if (document.fullscreenElement) void document.exitFullscreen();
    else void card.current?.requestFullscreen?.().catch(() => setGlErr("Tam ekran izni verilmedi"));
  };
  const top = [...levels.entries()].filter(([, l]) => RANK[l.lv] >= 2).sort((a, b) => RANK[b[1].lv] - RANK[a[1].lv] || a[1].cpa - b[1].cpa)[0];
  const encNote = official
    ? "RESMÎ (ENC): kıyı çizgisi (LNDARE), ana köprü tabliyesi ölçülmüş VERCLR yüksekliğinde, sığlık (DRVAL2 ≤ 10 m, kırmızı), nokta engeller"
    : "Kıyı: OpenStreetMap (deniz haritası değildir; derinlik bilinmiyor)";
  return (
    <section className={`card bridge ${fs ? "fs" : ""}`} ref={card} data-testid="bridge3d">
      <h3>3D Köprü Üstü <span className="dim small" title="Kamera görüntüsü değildir; konumlar simülasyon karesinden, kıyı ve köprüler haritadan">SİMÜLE GÖRÜNÜM</span>
        <span className="seg mini">{(["port", "bow", "stbd", "aft"] as const).map((k) => (
          <button key={k} className={view === k ? "on" : ""} onClick={() => setView(k)} title="Bakış yönü">{{ port: "İsk", bow: "Baş", stbd: "Snc", aft: "Kıç" }[k]}</button>))}</span>
        <span className="seg mini">
          <button className={mode === "cockpit" ? "on" : ""} onClick={() => setMode("cockpit")} title="Köprü üstünden birinci şahıs görünüm">Kokpit</button>
          <button className={mode === "external" ? "on" : ""} onClick={() => setMode("external")} title="Gemiyi dışarıdan izle (sürükle: döndür, tekerlek: uzaklık)">Dış</button>
        </span>
        <span className="seg mini">
          <button className={overlay ? "on" : ""} onClick={() => setOverlay(!overlay)} title="Risk katmanı: etiketler, CPA işaretleri, öngörülen rota, mesafe halkaları, sığlık">Risk</button>
          <button className={legend ? "on" : ""} onClick={() => setLegend(!legend)} title="Kaynak açıklaması">ⓘ</button>
          <button onClick={toggleFs} title="Tam ekran (Esc ile çık)" data-testid="bridge-fs">{fs ? "⤡" : "⛶"}</button>
        </span>
      </h3>
      <div className={`bridge-canvas ${tall ? "tall" : ""}`}>
        <div ref={el} className="gl" />
        {glErr && <div className="overlay">{glErr}</div>}
        {!frame && !glErr && <div className="overlay">Senaryo yüklenince etkinleşir</div>}
        {own && (
          <div className="hud">
            <div>PRUVA <b>{fmt(own.heading_deg ?? own.cog_deg, 0)}°</b> · SOG <b>{fmt(own.sog_kn)}</b> kn · T {frame ? mmss(frame.t) : "—"}</div>
            {top ? (
              <div style={{ color: LEVEL_COLOR[top[1].lv] }}>{advisory ? "EN RİSKLİ" : "EN YAKIN YAKLAŞMA"}: {frame?.vessels.find((v) => v.vessel_id === top[0])?.name ?? top[0]}
                {" · "}CPA {fmt(nm(top[1].cpa), 2)} nm{advisory ? ` · ${LEVEL_TR[top[1].lv]}` : ""}</div>
            ) : <div className="dim">Yakın/yaklaşan hedef yok</div>}
          </div>
        )}
        {own && (legend ? (
          <div className="hud legend3d">
            {frame?.origin === "synthetic" ? <div>Sentetik senaryo: kara çizilmez</div> : land ? <div><b className="ok">●</b> {encNote}</div> : <div className="dim">Kara verisi yükleniyor / yok</div>}
            <div><b className="warn">●</b> TEMSİLİ (ölçüsüz): arazi yükseltisi, binalar ({info?.buildings ?? 0}), ağaçlar ({info?.trees ?? 0}), köprü kuleleri/kabloları ({info?.towers ?? 0}), gemi biçimleri</div>
            <div className="dim">Gemi konum/pruva/boy/en ve tip: simülasyon karesi (2D harita ile aynı kare){advisory ? "" : " · risk renkleri resmî CPA/TCPA değerinden görsel bant (≤0.25 / ≤0.5 nm), puanlama değildir"} · sürükle: bak/döndür · tekerlek: yakınlaştır · çift tık: sıfırla</div>
          </div>
        ) : (
          <div className="hud legend3d" data-testid="legend3d-short">
            <div><b className="ok">●</b> {official ? "RESMÎ ENC: kıyı, köprü tabliyesi (VERCLR), sığlık" : "Kıyı: OSM"} · <b className="warn">●</b> TEMSİLİ: arazi, bina, ağaç, kule/kablo, gemi biçimi · ⓘ ayrıntı</div>
          </div>
        ))}
      </div>
    </section>
  );
}
