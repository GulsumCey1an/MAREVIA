// Köprü üstü iç mekânı (ayrı sahne, derinlik temizlenip dünyanın üstüne çizilir): pencere dikmeleri, konsol,
// göstergeler. Göstergeler yalnızca simülasyon karesindeki değerleri gösterir (pruva, SOG, COG, hedefler).
import * as THREE from "three";

export interface InstrumentData {
  hdg: number | null; sog: number | null; cog: number | null; t: string; utc: string;
  targets: { brg: number; rng_m: number; color: string }[]; // gerçek kerteriz (°) ve menzil
  near: string; ai: string; rangeNm: number;
}

export class Cockpit {
  scene = new THREE.Scene();
  cam = new THREE.PerspectiveCamera(62, 1, 0.05, 60);
  private canvas = document.createElement("canvas");
  private tex: THREE.CanvasTexture;
  constructor(halfW: number) {
    const W = Math.max(5, Math.min(halfW, 11)), front = -1.6, back = 5.5, sill = -0.45, head = 1.05, floor = -1.75, ceil = 1.6;
    const frameM = new THREE.MeshStandardMaterial({ color: "#2a2f35", roughness: 0.8 });
    const wallM = new THREE.MeshStandardMaterial({ color: "#c9ccce", roughness: 0.9 });
    const deskM = new THREE.MeshStandardMaterial({ color: "#3a4047", roughness: 0.7 });
    const add = (g: THREE.BufferGeometry, m: THREE.Material, x: number, y: number, z: number, ry = 0) => {
      const o = new THREE.Mesh(g, m); o.position.set(x, y, z); o.rotation.y = ry; this.scene.add(o); return o;
    };
    // ön duvar: alt duvar (sill altı), üst kiriş, dikmeler
    add(new THREE.BoxGeometry(2 * W, sill - floor, 0.2), wallM, 0, (sill + floor) / 2, front);
    add(new THREE.BoxGeometry(2 * W, ceil - head, 0.25), wallM, 0, (head + ceil) / 2, front);
    for (let x = 1.45; x < W; x += 2.3) for (const sx of [-x, x]) add(new THREE.BoxGeometry(0.07, head - sill, 0.12), frameM, sx, (head + sill) / 2, front); // merkez açık
    // yan duvarlar ve arka duvar (pencereli)
    for (const s of [-1, 1]) {
      add(new THREE.BoxGeometry(0.2, sill - floor, back - front), wallM, s * W, (sill + floor) / 2, (back + front) / 2);
      add(new THREE.BoxGeometry(0.25, ceil - head, back - front), wallM, s * W, (head + ceil) / 2, (back + front) / 2);
      for (let z = front; z <= back + 0.01; z += 1.75) add(new THREE.BoxGeometry(0.2, head - sill, 0.14), frameM, s * W, (head + sill) / 2, z);
    }
    add(new THREE.BoxGeometry(2 * W, sill - floor, 0.2), wallM, 0, (sill + floor) / 2, back);
    add(new THREE.BoxGeometry(2 * W, ceil - head, 0.25), wallM, 0, (head + ceil) / 2, back);
    for (let x = -W; x <= W + 0.01; x += 2.2) add(new THREE.BoxGeometry(0.14, head - sill, 0.2), frameM, x, (head + sill) / 2, back);
    add(new THREE.BoxGeometry(2 * W, 0.1, back - front), new THREE.MeshStandardMaterial({ color: "#e6e6e2" }), 0, ceil, (back + front) / 2);
    add(new THREE.BoxGeometry(2 * W, 0.1, back - front), new THREE.MeshStandardMaterial({ color: "#3b3f3a" }), 0, floor, (back + front) / 2);
    // konsol (ön camın önünde)
    add(new THREE.BoxGeometry(3.4, 0.85, 0.75), deskM, 0, floor + 0.85 / 2 + 0.2, -1.05);
    const top = add(new THREE.BoxGeometry(3.4, 0.06, 0.8), deskM, 0, -0.66, -1.05); top.rotation.x = 0.35;
    // gösterge paneli (canvas doku)
    this.canvas.width = 1024; this.canvas.height = 300;
    this.tex = new THREE.CanvasTexture(this.canvas); this.tex.colorSpace = THREE.SRGBColorSpace;
    const panel = add(new THREE.PlaneGeometry(1.7, 0.5), new THREE.MeshBasicMaterial({ map: this.tex, toneMapped: false }), 0, -0.6, -1.1);
    panel.rotation.x = -0.95;
    this.scene.add(new THREE.HemisphereLight("#dfe9f2", "#3a3a36", 1.6));
    const d = new THREE.DirectionalLight("#fff4e0", 1.2); d.position.set(0.5, 1, -1); this.scene.add(d);
  }

  update(d: InstrumentData) {
    const g = this.canvas.getContext("2d")!, W = this.canvas.width, H = this.canvas.height;
    g.fillStyle = "#06090d"; g.fillRect(0, 0, W, H);
    const box = (x: number, w: number) => { g.strokeStyle = "#24313d"; g.lineWidth = 3; g.strokeRect(x + 4, 6, w - 8, H - 12); };
    // 1) pusula (pruva yukarı değil: gerçek kuzey yukarı; ibre pruva)
    box(0, 300);
    const cx = 150, cy = 150, r = 118;
    g.strokeStyle = "#3dd6d0"; g.lineWidth = 2; g.beginPath(); g.arc(cx, cy, r, 0, 2 * Math.PI); g.stroke();
    g.fillStyle = "#8aa0b4"; g.font = "bold 22px monospace"; g.textAlign = "center"; g.textBaseline = "middle";
    for (let a = 0; a < 360; a += 10) {
      const ar = (a * Math.PI) / 180, k = a % 30 === 0 ? 16 : 7;
      g.beginPath(); g.moveTo(cx + Math.sin(ar) * r, cy - Math.cos(ar) * r); g.lineTo(cx + Math.sin(ar) * (r - k), cy - Math.cos(ar) * (r - k)); g.stroke();
      if (a % 90 === 0) g.fillText("KDGB"[a / 90], cx + Math.sin(ar) * (r - 32), cy - Math.cos(ar) * (r - 32));
    }
    if (d.hdg != null) {
      const ar = (d.hdg * Math.PI) / 180;
      g.strokeStyle = "#ffb547"; g.lineWidth = 5; g.beginPath(); g.moveTo(cx, cy); g.lineTo(cx + Math.sin(ar) * (r - 8), cy - Math.cos(ar) * (r - 8)); g.stroke();
    }
    g.fillStyle = "#e8edf2"; g.font = "bold 30px monospace"; g.fillText(d.hdg == null ? "—" : `${d.hdg.toFixed(0).padStart(3, "0")}°`, cx, cy + 48);
    // 2) sayısal göstergeler
    box(300, 400);
    g.textAlign = "left"; g.textBaseline = "alphabetic";
    const row = (y: number, k: string, v: string, c = "#e8edf2") => { g.fillStyle = "#8aa0b4"; g.font = "bold 24px monospace"; g.fillText(k, 322, y); g.fillStyle = c; g.font = "bold 40px monospace"; g.fillText(v, 430, y); };
    row(60, "SOG", d.sog == null ? "—" : `${d.sog.toFixed(1)} kn`);
    row(112, "COG", d.cog == null ? "—" : `${d.cog.toFixed(0)}°`);
    row(164, "T", d.t, "#3dd6d0");
    g.fillStyle = "#8aa0b4"; g.font = "bold 20px monospace";
    g.fillText(d.utc, 322, 200);
    g.fillStyle = "#ffb547"; g.fillText(d.near.slice(0, 32), 322, 236);
    g.fillStyle = "#4fd18b"; g.fillText(d.ai.slice(0, 32), 322, 270);
    // 3) mini radar (pruva yukarı)
    box(700, 324);
    const rx = 862, ry = 150, rr = 128;
    g.fillStyle = "#04140f"; g.beginPath(); g.arc(rx, ry, rr, 0, 2 * Math.PI); g.fill();
    g.strokeStyle = "#1f6b4a"; g.lineWidth = 2;
    for (const k of [1 / 3, 2 / 3, 1]) { g.beginPath(); g.arc(rx, ry, rr * k, 0, 2 * Math.PI); g.stroke(); }
    g.beginPath(); g.moveTo(rx, ry); g.lineTo(rx, ry - rr); g.stroke();
    const scale = rr / (d.rangeNm * 1852);
    for (const t of d.targets) {
      if (t.rng_m > d.rangeNm * 1852) continue;
      const rel = (((t.brg - (d.hdg ?? 0)) % 360) + 360) % 360, ar = (rel * Math.PI) / 180;
      g.fillStyle = t.color; g.beginPath(); g.arc(rx + Math.sin(ar) * t.rng_m * scale, ry - Math.cos(ar) * t.rng_m * scale, 6, 0, 2 * Math.PI); g.fill();
    }
    g.fillStyle = "#3dd6d0"; g.beginPath(); g.moveTo(rx, ry - 9); g.lineTo(rx - 6, ry + 7); g.lineTo(rx + 6, ry + 7); g.fill();
    g.fillStyle = "#4fd18b"; g.font = "bold 18px monospace"; g.fillText(`${d.rangeNm} nm · pruva yukarı`, 712, 290);
    this.tex.needsUpdate = true;
  }

  dispose() {
    this.scene.traverse((o) => { const m = o as THREE.Mesh; m.geometry?.dispose(); (m.material as THREE.Material | undefined)?.dispose?.(); });
    this.tex.dispose();
  }
}
