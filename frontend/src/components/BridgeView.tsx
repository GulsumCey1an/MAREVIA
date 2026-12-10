import { useEffect, useRef } from "react";
import * as THREE from "three";
import type { VizFrame } from "../api/types";
import { enu } from "../geo";

// Foundation 3D bridge view: targets placed at true relative ENU position/heading, camera on own bridge.
// Full AR overlays, terrain and bridge structures arrive in P3.
const EYE_H = 30; // m above waterline

export function BridgeView({ frame }: { frame: VizFrame | null }) {
  const el = useRef<HTMLDivElement>(null);
  const ctx = useRef<{ r: THREE.WebGLRenderer; scene: THREE.Scene; cam: THREE.PerspectiveCamera; ships: Map<string, THREE.Mesh> } | null>(null);

  useEffect(() => {
    const host = el.current!;
    let r: THREE.WebGLRenderer;
    try { r = new THREE.WebGLRenderer({ antialias: true }); } catch { host.textContent = "WebGL kullanılamıyor"; return; }
    r.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    host.appendChild(r.domElement);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#0d1b2a");
    scene.fog = new THREE.Fog("#0d1b2a", 2000, 9000);
    const cam = new THREE.PerspectiveCamera(55, 1, 1, 20000);
    cam.position.set(0, EYE_H, 0); cam.lookAt(0, EYE_H - 20, -1000);
    scene.add(new THREE.HemisphereLight("#9fc6e8", "#0a1622", 1.2));
    const sun = new THREE.DirectionalLight("#ffffff", 0.8); sun.position.set(500, 1000, 300); scene.add(sun);
    const sea = new THREE.Mesh(new THREE.PlaneGeometry(40000, 40000), new THREE.MeshStandardMaterial({ color: "#0e3550", roughness: 0.9 }));
    sea.rotation.x = -Math.PI / 2; scene.add(sea);
    const grid = new THREE.PolarGridHelper(3704, 12, 4, 64, "#2d5878", "#1d3d55"); // 2 nm rings
    grid.position.y = 0.5; scene.add(grid);
    ctx.current = { r, scene, cam, ships: new Map() };
    const resize = () => { const w = host.clientWidth, h = host.clientHeight; r.setSize(w, h); cam.aspect = w / Math.max(h, 1); cam.updateProjectionMatrix(); };
    const ro = new ResizeObserver(resize); ro.observe(host); resize();
    let raf = 0;
    const loop = () => { r.render(scene, cam); raf = requestAnimationFrame(loop); };
    loop();
    return () => { cancelAnimationFrame(raf); ro.disconnect(); r.dispose(); host.innerHTML = ""; ctx.current = null; };
  }, []);

  useEffect(() => {
    const c = ctx.current;
    if (!c || !frame) return;
    const own = frame.vessels.find((v) => v.is_own_ship);
    if (!own) return;
    const seen = new Set<string>();
    for (const v of frame.vessels) {
      seen.add(v.vessel_id);
      let mesh = c.ships.get(v.vessel_id);
      const L = v.dims?.length_m ?? 50, B = v.dims?.beam_m ?? 10;
      if (!mesh) {
        mesh = new THREE.Mesh(new THREE.BoxGeometry(B, 12, L), new THREE.MeshStandardMaterial({ color: v.is_own_ship ? "#3dd6d0" : "#e8edf2" }));
        c.scene.add(mesh); c.ships.set(v.vessel_id, mesh);
      }
      const [x, y] = enu(own.lat, own.lon, v.lat, v.lon);
      mesh.position.set(x, 6, -y); // three: -z = north
      mesh.rotation.y = -((v.heading_deg ?? v.cog_deg ?? 0) * Math.PI) / 180;
      mesh.visible = !v.is_own_ship;
    }
    for (const [id, m] of c.ships) if (!seen.has(id)) { c.scene.remove(m); c.ships.delete(id); }
    const h = ((own.heading_deg ?? own.cog_deg ?? 0) * Math.PI) / 180;
    const L = own.dims?.length_m ?? 150;
    // eye on bridge (aft, ~0.4 L behind centre), looking along heading
    const bx = -Math.sin(h) * L * 0.4, bz = Math.cos(h) * L * 0.4;
    c.cam.position.set(bx, EYE_H, bz);
    c.cam.lookAt(bx + Math.sin(h) * 1000, EYE_H - 20, bz - Math.cos(h) * 1000);
  }, [frame]);

  return (
    <section className="card bridge">
      <h3>3D Köprü Üstü <span className="dim small">temel görünüm · AR katmanları P3</span></h3>
      <div className="bridge-canvas">
        <div ref={el} className="gl" />
        {!frame && <div className="overlay">Senaryo yüklenince etkinleşir</div>}
      </div>
    </section>
  );
}
