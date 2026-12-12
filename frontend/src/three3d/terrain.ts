// Kıyı sahnesi. RESMÎ geometri: LNDARE kıyı çizgisi (alçak döşeme), köprü tabliyesi (VERCLR yüksekliğinde),
// sığlık yamaları, nokta engeller. TEMSİLİ (ölçüsüz) görsel: arazi yükseltisi, binalar, ağaçlar, köprü kuleleri/kabloları.
// Tüm temsili öğeler mutlak konumdan türetilen deterministik gürültüyle üretilir (aynı yer → aynı sahne).
import * as THREE from "three";
import type { LocalLand } from "../api/types";

type Poly = { outer: [number, number][]; holes: [number, number][][] };
export const COAST_H = 3.5; // resmî kıyı döşemesi yüksekliği (görsel; veri yükseklik içermez)
const CELL = 50; // arazi ızgarası (m)

// ---------- deterministik gürültü ----------
function hash2(x: number, y: number): number {
  let h = (Math.imul(x | 0, 374761393) + Math.imul(y | 0, 668265263)) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}
function vnoise(x: number, y: number): number {
  const xi = Math.floor(x), yi = Math.floor(y), xf = x - xi, yf = y - yi;
  const u = xf * xf * (3 - 2 * xf), v = yf * yf * (3 - 2 * yf);
  const a = hash2(xi, yi), b = hash2(xi + 1, yi), c = hash2(xi, yi + 1), d = hash2(xi + 1, yi + 1);
  return a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v;
}
function fbm(x: number, y: number): number {
  let s = 0, a = 0.5, f = 1;
  for (let i = 0; i < 4; i++) { s += a * vnoise(x * f, y * f); f *= 2.03; a *= 0.5; }
  return s / 0.9375;
}

function shapeOf(p: Poly): THREE.Shape {
  const s = new THREE.Shape(p.outer.map(([x, y]) => new THREE.Vector2(x, y)));
  for (const h of p.holes) s.holes.push(new THREE.Path(h.map(([x, y]) => new THREE.Vector2(x, y))));
  return s;
}
function slab(polys: Poly[], mat: THREE.Material, depth: number, y: number): THREE.Mesh | null {
  if (!polys.length) return null;
  const g = new THREE.ExtrudeGeometry(polys.map(shapeOf), { depth, bevelEnabled: false });
  g.rotateX(-Math.PI / 2);
  const m = new THREE.Mesh(g, mat);
  m.position.y = y;
  return m;
}

export function disposeGroup(g: THREE.Object3D) {
  g.traverse((o) => {
    const m = o as THREE.Mesh;
    if (m.geometry) m.geometry.dispose();
    const mat = m.material as THREE.Material | THREE.Material[] | undefined;
    if (Array.isArray(mat)) mat.forEach((x) => x.dispose()); else if (mat) { (mat as THREE.SpriteMaterial).map?.dispose(); mat.dispose(); }
  });
  g.clear();
}

export function textSprite(text: string, color: string, bg = "rgba(6,9,13,0.80)"): THREE.Sprite {
  const lines = text.split("\n");
  const c = document.createElement("canvas");
  const g = c.getContext("2d")!;
  g.font = "bold 30px monospace";
  const w = Math.min(1024, Math.ceil(Math.max(...lines.map((l) => g.measureText(l).width)) + 28));
  c.width = w; c.height = 44 * lines.length + 8;
  g.fillStyle = bg; g.fillRect(0, 0, c.width, c.height);
  g.strokeStyle = color; g.lineWidth = 3; g.strokeRect(1.5, 1.5, c.width - 3, c.height - 3);
  g.fillStyle = color; g.font = "bold 30px monospace";
  lines.forEach((l, i) => g.fillText(l, 14, 36 + i * 44));
  const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, depthTest: false, sizeAttenuation: false, fog: false }));
  s.renderOrder = 20;
  s.userData = { text, aspect: c.width / c.height, lines: lines.length };
  return s;
}
/** Ekran-sabit etiket ölçeği (görüntü yüksekliğinin oranı olarak satır yüksekliği). */
export function sizeSprite(s: THREE.Sprite, lineH = 0.045) {
  const n = s.userData.lines as number, a = s.userData.aspect as number;
  s.scale.set(lineH * n * a, lineH * n, 1);
}

// ---------- ana kurucu ----------
export interface SceneryInfo { buildings: number; trees: number; towers: number; landCells: number }

/**
 * @param l   /local yanıtı (yerel ENU, merkez l.lat/l.lon)
 * @param abs merkezin sabit bir referansa göre mutlak ENU ofseti (temsili sahnenin yerden bağımsız tekrar üretimi için)
 */
export function buildScenery(l: LocalLand, abs: [number, number], official: boolean): { group: THREE.Group; info: SceneryInfo } {
  const group = new THREE.Group();
  const R = l.radius_m;
  // ---- RESMÎ kıyı döşemesi (tam kıyı çizgisi) ----
  const coastMat = new THREE.MeshStandardMaterial({ color: official ? "#9a9584" : "#8c8f7c", roughness: 0.95 });
  const coast = slab(l.polygons, coastMat, COAST_H + 1, -1);
  if (coast) { coast.name = "official-coast"; group.add(coast); }

  // ---- kara maskesi (hücre başına) + mesafe dönüşümü ----
  const sx = ((abs[0] % CELL) + CELL) % CELL, sy = ((abs[1] % CELL) + CELL) % CELL;
  const x0 = -R - sx, y0 = -R - sy; // ızgara mutlak 50 m kafesine hizalı
  const N = Math.ceil((2 * R + CELL) / CELL);
  const cv = document.createElement("canvas"); cv.width = N; cv.height = N;
  const g = cv.getContext("2d", { willReadFrequently: true })!;
  g.fillStyle = "#fff";
  for (const p of l.polygons) {
    g.beginPath();
    for (const ring of [p.outer, ...p.holes]) ring.forEach(([x, y], i) => {
      const px = (x - x0) / CELL, py = N - (y - y0) / CELL;
      if (i) g.lineTo(px, py); else g.moveTo(px, py);
    });
    g.closePath(); g.fill("evenodd");
  }
  const img = g.getImageData(0, 0, N, N).data;
  const land = new Uint8Array(N * N); // satır j: güneyden kuzeye
  let landCells = 0;
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const v = img[((N - 1 - j) * N + i) * 4 + 3] > 140 ? 1 : 0;
    land[j * N + i] = v; landCells += v;
  }
  // çamfer mesafe (hücre): pencere dışı kara sayılır (pencere kenarında sahte kıyı oluşmaz)
  const INF = 1e6, dist = new Float32Array(N * N);
  for (let k = 0; k < N * N; k++) dist[k] = land[k] ? INF : 0;
  const at = (i: number, j: number) => (i < 0 || j < 0 || i >= N || j >= N ? INF : dist[j * N + i]);
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const k = j * N + i; if (!dist[k]) continue;
    dist[k] = Math.min(dist[k], at(i - 1, j) + 1, at(i, j - 1) + 1, at(i - 1, j - 1) + 1.414, at(i + 1, j - 1) + 1.414);
  }
  for (let j = N - 1; j >= 0; j--) for (let i = N - 1; i >= 0; i--) {
    const k = j * N + i; if (!dist[k]) continue;
    dist[k] = Math.min(dist[k], at(i + 1, j) + 1, at(i, j + 1) + 1, at(i + 1, j + 1) + 1.414, at(i - 1, j + 1) + 1.414);
  }
  const ax = (x: number) => x + abs[0], ay = (y: number) => y + abs[1];
  const urbanAt = (x: number, y: number) => fbm(ax(x) / 1800, ay(y) / 1800);
  const heightAt = (dm: number, x: number, y: number) => {
    const hills = 35 + 150 * Math.pow(fbm(ax(x) / 2600 + 11, ay(y) / 2600 - 7), 1.6);
    return COAST_H + 0.6 + (1 - Math.exp(-dm / 420)) * hills + 5 * fbm(ax(x) / 260, ay(y) / 260) * Math.min(1, dm / 120);
  };

  // ---- TEMSİLİ arazi ağı ----
  const V = N + 1;
  const pos = new Float32Array(V * V * 3), col = new Float32Array(V * V * 3);
  const cLow = new THREE.Color("#a59c86"), cUrb = new THREE.Color("#b3ab9b"), cGrass = new THREE.Color("#6f8a4f"), cForest = new THREE.Color("#3e5c33"), tmp = new THREE.Color();
  const cellD = (i: number, j: number) => (i < 0 || j < 0 || i >= N || j >= N ? INF : dist[j * N + i]);
  for (let j = 0; j < V; j++) for (let i = 0; i < V; i++) {
    const x = x0 + i * CELL, y = y0 + j * CELL, k = (j * V + i) * 3;
    const dmin = Math.min(cellD(i - 1, j - 1), cellD(i, j - 1), cellD(i - 1, j), cellD(i, j));
    let h: number;
    if (dmin <= 0) { h = -8; tmp.copy(cLow); }
    else {
      const dm = Math.min(dmin, 200) * CELL;
      h = heightAt(dm, x, y);
      const u = urbanAt(x, y), f = fbm(ax(x) / 500 + 3, ay(y) / 500);
      tmp.copy(u > 0.52 ? cUrb : cGrass).lerp(cForest, Math.max(0, Math.min(1, (f - 0.45) * 2.2 + (h - 60) / 200)) * (u > 0.52 ? 0.35 : 1));
      if (dm < 80) tmp.lerp(cLow, 0.6);
      tmp.offsetHSL(0, 0, (hash2(i + Math.round(ax(0) / CELL), j + Math.round(ay(0) / CELL)) - 0.5) * 0.04);
    }
    pos[k] = x; pos[k + 1] = h; pos[k + 2] = -y;
    col[k] = tmp.r; col[k + 1] = tmp.g; col[k + 2] = tmp.b;
  }
  const idx: number[] = [];
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    if (!land[j * N + i] && cellD(i - 1, j) === 0 && cellD(i + 1, j) === 0 && cellD(i, j - 1) === 0 && cellD(i, j + 1) === 0) continue; // açık su
    const a = j * V + i, b = a + 1, c = a + V, d = c + 1;
    idx.push(a, b, d, a, d, c);
  }
  if (idx.length) {
    const tg = new THREE.BufferGeometry();
    tg.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    tg.setAttribute("color", new THREE.BufferAttribute(col, 3));
    tg.setIndex(idx); tg.computeVertexNormals();
    const terrain = new THREE.Mesh(tg, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, flatShading: false }));
    terrain.name = "illustrative-terrain";
    group.add(terrain);
  }

  // ---- TEMSİLİ binalar + ağaçlar (instanced) ----
  const MAXB = 9000, MAXT = 14000;
  const bMesh = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0), new THREE.MeshStandardMaterial({ roughness: 0.85 }), MAXB);
  const rMesh = new THREE.InstancedMesh(new THREE.ConeGeometry(0.72, 1, 4).rotateY(Math.PI / 4).translate(0, 0.5, 0), new THREE.MeshStandardMaterial({ color: "#a4553a", roughness: 0.9 }), MAXB);
  const tMesh = new THREE.InstancedMesh(new THREE.IcosahedronGeometry(1, 0), new THREE.MeshStandardMaterial({ roughness: 1, flatShading: true }), MAXT);
  const M = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), P = new THREE.Vector3(), E = new THREE.Euler();
  const wall = ["#e9e3d6", "#d8cbb4", "#f1ede4", "#cdb79a", "#e4d3b8", "#bfc3c4", "#efe0c8", "#d9c2a6"].map((c) => new THREE.Color(c));
  let nb = 0, nr = 0, nt = 0;
  const gi0 = Math.round((x0 + abs[0]) / CELL), gj0 = Math.round((y0 + abs[1]) / CELL);
  for (let j = 0; j < N; j++) for (let i = 0; i < N; i++) {
    const d = dist[j * N + i];
    if (d < 1.5) continue;
    const gi = gi0 + i, gj = gj0 + j;
    const r1 = hash2(gi * 7 + 1, gj * 13 + 5), r2 = hash2(gi * 3 + 9, gj * 5 + 2), r3 = hash2(gi + 17, gj * 11 + 3);
    const cx = x0 + (i + 0.5) * CELL + (r2 - 0.5) * CELL * 0.5, cy = y0 + (j + 0.5) * CELL + (r3 - 0.5) * CELL * 0.5;
    const dm = Math.min(d, 200) * CELL, h = heightAt(dm, cx, cy), u = urbanAt(cx, cy);
    const coastBand = dm < 260; // kıyı şeridi (yalı/rıhtım yapıları)
    const pB = u > 0.52 ? (coastBand ? 0.75 : 0.45) : coastBand ? 0.3 : 0.05;
    if (r1 < pB && nb < MAXB) {
      const tall = hash2(gi * 31, gj * 17) < (u > 0.62 ? 0.12 : 0.02);
      const w = 10 + r2 * 16, dpt = 9 + r3 * 14, hgt = tall ? 35 + r1 * 70 : 7 + r2 * r3 * 22 + (coastBand ? 2 : 0);
      E.set(0, Math.floor(r3 * 4) * Math.PI / 2 + (r2 - 0.5) * 0.4, 0); Q.setFromEuler(E);
      P.set(cx, h - 6, -cy); S.set(w, hgt + 6, dpt);
      bMesh.setMatrixAt(nb, M.compose(P, Q, S)); bMesh.setColorAt(nb, wall[Math.floor(r1 * 97) % wall.length]); nb++;
      if (!tall && r2 > 0.35) { P.set(cx, h + hgt, -cy); S.set(w * 1.02, 2.5 + r3 * 3, dpt * 1.02); rMesh.setMatrixAt(nr++, M.compose(P, Q, S)); }
      continue;
    }
    const f = fbm((gi * CELL) / 500 + 3, (gj * CELL) / 500);
    const pT = (u > 0.52 ? 0.1 : 0.35) + Math.max(0, f - 0.45) * 1.2;
    if (r2 < pT && nt < MAXT) {
      for (let q = 0; q < 2 && nt < MAXT; q++) {
        const rr = 3.5 + hash2(gi * 5 + q, gj * 7) * 4;
        P.set(cx + (q - 0.5) * 14, h + rr * 1.1, -cy + (r1 - 0.5) * 14); S.set(rr, rr * 1.35, rr); Q.identity();
        tMesh.setMatrixAt(nt, M.compose(P, Q, S));
        tMesh.setColorAt(nt, new THREE.Color().setHSL(0.24 + r3 * 0.07, 0.38, 0.16 + r1 * 0.1)); nt++;
      }
    }
  }
  for (const [m, n] of [[bMesh, nb], [rMesh, nr], [tMesh, nt]] as const) {
    m.count = n; m.instanceMatrix.needsUpdate = true; if (m.instanceColor) m.instanceColor.needsUpdate = true;
    m.computeBoundingSphere(); m.name = "illustrative-scenery";
    if (n) group.add(m); else { m.geometry.dispose(); (m.material as THREE.Material).dispose(); }
  }

  // ---- köprüler ----
  let towers = 0;
  const mainB = l.main_bridges ?? [];
  const deckMat = new THREE.MeshStandardMaterial({ color: "#d9a040", roughness: 0.55, metalness: 0.2 });
  if (l.bridges && !mainB.length) { const m = slab(l.bridges, deckMat, 4, 40); if (m) group.add(m); }
  const landAt = (x: number, y: number) => {
    const i = Math.floor((x - x0) / CELL), j = Math.floor((y - y0) / CELL);
    return i < 0 || j < 0 || i >= N || j >= N ? true : land[j * N + i] === 1;
  };
  for (const mb of mainB) {
    // RESMÎ: tabliye alt yüzü = VERCLR (düşey açıklık)
    const deck = slab(mb.polys, deckMat, 4, mb.verclr_m);
    if (deck) { deck.name = "official-bridge-deck"; group.add(deck); }
    // eksen (PCA)
    const pts = mb.polys.flatMap((p) => p.outer);
    if (pts.length < 3) continue;
    const mx = pts.reduce((s, p) => s + p[0], 0) / pts.length, my = pts.reduce((s, p) => s + p[1], 0) / pts.length;
    let sxx = 0, syy = 0, sxy = 0;
    for (const [x, y] of pts) { sxx += (x - mx) ** 2; syy += (y - my) ** 2; sxy += (x - mx) * (y - my); }
    const th = 0.5 * Math.atan2(2 * sxy, sxx - syy), ux = Math.cos(th), uy = Math.sin(th);
    let smin = Infinity, smax = -Infinity, wmax = 0;
    for (const [x, y] of pts) { const s = (x - mx) * ux + (y - my) * uy, w = Math.abs(-(x - mx) * uy + (y - my) * ux); smin = Math.min(smin, s); smax = Math.max(smax, s); wmax = Math.max(wmax, w); }
    const half = Math.min(Math.max(wmax, 12), 30);
    const label = textSprite(`${mb.ad ?? "Köprü"}\nVERCLR ${mb.verclr_m.toFixed(0)} m (resmî ENC)`, "#ffd38a", "rgba(42,29,6,0.82)");
    sizeSprite(label, 0.03);
    if (mb.verclr_m < 40) { label.position.set(mx, mb.verclr_m + 30, -my); group.add(label); continue; }
    // TEMSİLİ asma köprü kuleleri: eksen boyunca su açıklığının iki ucunda (karada) — yoksa %15 içeride
    let sa = smin + 0.15 * (smax - smin), sb = smax - 0.15 * (smax - smin);
    { const step = 20; let first = NaN, last = NaN;
      for (let s = smin; s <= smax; s += step) if (!landAt(mx + ux * s, my + uy * s)) { if (Number.isNaN(first)) first = s; last = s; }
      if (!Number.isNaN(first) && last - first > 200) { sa = first - 25; sb = last + 25; } }
    const top = mb.verclr_m + Math.max(70, 0.09 * (sb - sa));
    const towerMat = new THREE.MeshStandardMaterial({ color: "#c9c4b8", roughness: 0.7 });
    const cableMat = new THREE.MeshStandardMaterial({ color: "#5b5f66", roughness: 0.5, metalness: 0.5 });
    const P3 = (s: number, w: number, z: number) => new THREE.Vector3(mx + ux * s - uy * w, z, -(my + uy * s + ux * w));
    const Lq = sb - sa;
    for (const s of [sa, sb]) {
      for (const w of [-half, half]) {
        const leg = new THREE.Mesh(new THREE.BoxGeometry(7, top, 7), towerMat);
        leg.position.copy(P3(s, w, top / 2)); leg.rotation.y = th; group.add(leg);
      }
      for (const z of [mb.verclr_m - 6, (mb.verclr_m + top) / 2, top - 4]) {
        const beam = new THREE.Mesh(new THREE.BoxGeometry(5, 5, 2 * half), towerMat);
        beam.position.copy(P3(s, 0, z)); beam.rotation.y = th; group.add(beam);
      }
      towers++;
    }
    const deckTop = mb.verclr_m + 4;
    for (const w of [-half, half]) {
      const curve: THREE.Vector3[] = [];
      const anchorOut = Math.max(250, 0.3 * Lq);
      // kenar açıklık (ankraj → kule), ana açıklık (parabol), kenar açıklık (kule → ankraj)
      for (let k = 0; k <= 8; k++) { const t = k / 8; curve.push(P3(sa - anchorOut * (1 - t), w, deckTop + 2 + (top - deckTop - 2) * t * t)); }
      for (let k = 1; k <= 40; k++) { const t = k / 40, s = sa + Lq * t; curve.push(P3(s, w, deckTop + 3 + (top - deckTop - 3) * (2 * t - 1) ** 2)); }
      for (let k = 1; k <= 8; k++) { const t = k / 8; curve.push(P3(sb + anchorOut * t, w, deckTop + 2 + (top - deckTop - 2) * (1 - t) * (1 - t))); }
      const tube = new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(curve), 160, 1.3, 6), cableMat);
      group.add(tube);
      const hp: number[] = [];
      for (let s = sa + 25; s < sb - 10; s += 25) {
        const t = (s - sa) / Lq, zc = deckTop + 3 + (top - deckTop - 3) * (2 * t - 1) ** 2;
        const a = P3(s, w, zc), b = P3(s, w, deckTop); hp.push(a.x, a.y, a.z, b.x, b.y, b.z);
      }
      const hg = new THREE.BufferGeometry(); hg.setAttribute("position", new THREE.Float32BufferAttribute(hp, 3));
      group.add(new THREE.LineSegments(hg, new THREE.LineBasicMaterial({ color: "#7d838c" })));
    }
    // ana açıklığı tamamlayan temsili tabliye (resmî poligonun dışında kalan kısım; 1 m aşağıda, gri)
    const fill = new THREE.Mesh(new THREE.BoxGeometry(Lq + 60, 3.5, 2 * half), new THREE.MeshStandardMaterial({ color: "#8d8a83", roughness: 0.8 }));
    fill.position.copy(P3((sa + sb) / 2, 0, mb.verclr_m + 1.8)); // alt yüzü VERCLR'nin üstünde kalır fill.rotation.y = th; group.add(fill);
    label.position.copy(P3((sa + sb) / 2, 0, top + 40)); group.add(label);
  }

  // ---- RESMÎ sığlık (DRVAL2 ≤ 10 m) ve nokta engeller ----
  const sh = slab(l.shallow ?? [], new THREE.MeshBasicMaterial({ color: "#e2553f", transparent: true, opacity: 0.4, depthWrite: false }), 0.2, 0.25);
  if (sh) { sh.name = "official-shallow"; sh.userData.overlay = true; group.add(sh); }
  for (const [ox, oy] of l.obstacles ?? []) {
    const cy = new THREE.Mesh(new THREE.CylinderGeometry(8, 8, 12, 16), new THREE.MeshStandardMaterial({ color: "#ff4d5e", emissive: "#5a0a10" }));
    cy.position.set(ox, 6, -oy); cy.userData.overlay = true; group.add(cy);
  }
  return { group, info: { buildings: nb, trees: nt, towers, landCells } };
}
