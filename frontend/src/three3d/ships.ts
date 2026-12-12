// Prosedürel gemi modelleri: gerçek boy/en (AIS/senaryo) ile ölçeklenir, AIS gemi tipine göre biçimlenir.
// Yerel eksen: x = sancak, y = yukarı, −z = baş (pruva). Modeller temsilidir; boyut ve konum veridendir.
import * as THREE from "three";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

export type ShipKind = "tanker" | "cargo" | "passenger" | "tug" | "fishing" | "pleasure" | "generic";
export const KIND_TR: Record<ShipKind, string> = {
  tanker: "Tanker", cargo: "Yük gemisi", passenger: "Yolcu/feribot", tug: "Römorkör/hizmet", fishing: "Balıkçı", pleasure: "Gezi/yelkenli", generic: "Tip bilinmiyor",
};

export function kindOf(t: number | null | undefined): ShipKind {
  if (t == null) return "generic";
  if (t >= 80 && t <= 89) return "tanker";
  if (t >= 70 && t <= 79) return "cargo";
  if (t >= 60 && t <= 69) return "passenger";
  if (t === 31 || t === 32 || t === 52 || t === 50 || t === 51 || t === 53 || t === 54 || t === 55) return "tug";
  if (t === 30) return "fishing";
  if (t === 36 || t === 37) return "pleasure";
  return "generic";
}

const clamp = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
export function freeboard(L: number) { return clamp(0.045 * L, 1.0, 13); }
export function houseHeight(kind: ShipKind, L: number) {
  return kind === "passenger" ? clamp(0.09 * L, 3, 16) : kind === "tug" || kind === "fishing" || kind === "pleasure" ? clamp(0.12 * L, 2.2, 6) : clamp(0.075 * L, 3, 18);
}

type Part = THREE.BufferGeometry;
const COL = new THREE.Color();
function paint(g: THREE.BufferGeometry, color: string): Part {
  const ng = (g.index ? g.toNonIndexed() : g);
  ng.deleteAttribute("uv");
  COL.set(color);
  const n = ng.getAttribute("position").count, c = new Float32Array(n * 3);
  for (let i = 0; i < n; i++) { c[i * 3] = COL.r; c[i * 3 + 1] = COL.g; c[i * 3 + 2] = COL.b; }
  ng.setAttribute("color", new THREE.BufferAttribute(c, 3));
  return ng;
}
function box(w: number, h: number, l: number, x: number, y: number, z: number, color: string): Part {
  return paint(new THREE.BoxGeometry(w, h, l).translate(x, y + h / 2, z), color);
}
function cyl(r: number, h: number, x: number, y: number, z: number, color: string, seg = 10): Part {
  return paint(new THREE.CylinderGeometry(r, r, h, seg).translate(x, y + h / 2, z), color);
}
/** Plan görünüşte sivri baş, küt kıç; yükseklik boyunca ekstrüzyon (y = y0 … y0+h). */
function hullPlan(L: number, B: number, y0: number, h: number, color: string, bowFrac = 0.18, inset = 0): Part {
  const b = B / 2 - inset, l2 = L / 2 - inset;
  const s = new THREE.Shape();
  s.moveTo(-b * 0.86, -l2); s.lineTo(b * 0.86, -l2);
  s.quadraticCurveTo(b, -l2, b, -l2 + 0.06 * L);
  s.lineTo(b, l2 - bowFrac * L);
  s.quadraticCurveTo(b, l2 - bowFrac * 0.25 * L, 0, l2);
  s.quadraticCurveTo(-b, l2 - bowFrac * 0.25 * L, -b, l2 - bowFrac * L);
  s.lineTo(-b, -l2 + 0.06 * L);
  s.quadraticCurveTo(-b, -l2, -b * 0.86, -l2);
  const g = new THREE.ExtrudeGeometry(s, { depth: h, bevelEnabled: false, curveSegments: 6 });
  g.rotateX(-Math.PI / 2); // şekil v (ileri) → −z ; derinlik → +y
  g.translate(0, y0, 0);
  return paint(g, color);
}

export interface ShipModel { hull: THREE.BufferGeometry; house: THREE.BufferGeometry; bridgeZ: number; eyeY: number; houseHalfW: number }
const cache = new Map<string, ShipModel>();

/** Gemi modeli (önbellekli). bridgeZ: köprü üstü ön camının z'si (yerel), eyeY: göz yüksekliği. */
export function shipModel(kind: ShipKind, Lraw: number, Braw: number, own = false): ShipModel {
  const L = clamp(Lraw, 6, 420), B = clamp(Braw, 2, 70);
  const key = `${kind}|${L.toFixed(0)}|${B.toFixed(0)}|${own ? 1 : 0}`;
  const hit = cache.get(key);
  if (hit) return hit;
  const fb = freeboard(L), hh = houseHeight(kind, L);
  const hull: Part[] = [], house: Part[] = [];
  const hullC = { tanker: "#2b2d33", cargo: "#1f3b63", passenger: "#f2f2ee", tug: "#b8322c", fishing: "#2f5d8a", pleasure: "#f4f4f2", generic: "#3e4650" }[kind];
  const deckC = kind === "tanker" ? "#7a3a2e" : kind === "cargo" ? "#5c3a30" : "#8a8a84";
  // gövde: su hattı bandı + borda + güverte
  hull.push(hullPlan(L, B, -1.5, 1.6, kind === "passenger" || kind === "pleasure" ? "#1d3550" : "#8f2a22"));
  hull.push(hullPlan(L, B, 0.1, fb - 0.1, hullC));
  hull.push(hullPlan(L, B, fb, 0.35, deckC, 0.18, Math.min(0.6, B * 0.04)));
  const sternZ = L / 2; // kıç (+z)
  let bridgeZ = 0, houseLen = 0, houseW = 0, houseY = fb;
  if (kind === "tanker" || kind === "cargo" || kind === "generic") {
    houseLen = clamp(0.09 * L, 5, 32); houseW = B * 0.78;
    const hz = sternZ - 0.085 * L - houseLen / 2;
    const levels = Math.max(2, Math.round(hh / 2.8));
    for (let k = 0; k < levels; k++) {
      const w = houseW * (1 - 0.04 * k), lz = houseLen * (1 - 0.05 * k);
      house.push(box(w, hh / levels - 0.15, lz, 0, fb + (k * hh) / levels, hz, k === levels - 1 ? "#e9ecef" : "#f4f5f2"));
      house.push(box(w + 0.3, 0.25, lz + 0.3, 0, fb + ((k + 1) * hh) / levels - 0.35, hz, "#b9bec4"));
    }
    // köprü üstü camları (koyu bant) + kanatlar
    house.push(box(houseW * 0.96 + 0.1, 1.3, houseLen * 0.8 + 0.1, 0, fb + hh - 2.1, hz, "#1b2733"));
    house.push(box(B * 0.98, 0.5, 3.2, 0, fb + hh - 2.9, hz - houseLen / 2 + 1.8, "#e9ecef"));
    // baca + direk
    house.push(box(houseW * 0.28, hh * 0.45, houseLen * 0.35, 0, fb + hh, hz + houseLen * 0.25, kind === "tanker" ? "#c7402f" : "#2a2f36"));
    house.push(cyl(0.35, hh * 0.5, 0, fb + hh, hz - houseLen * 0.15, "#d0d4d8", 6));
    bridgeZ = hz - houseLen / 2; houseY = fb;
  }
  if (kind === "tanker") {
    // pruva kasarası, boru köprüsü, manifold, vinç
    hull.push(box(B * 0.7, 2.6, 0.08 * L, 0, fb, -L / 2 + 0.12 * L, deckC));
    const z0 = bridgeZ - 2, z1 = -L / 2 + 0.17 * L;
    hull.push(box(1.6, 1.1, z0 - z1, 0, fb + 0.4, (z0 + z1) / 2, "#c8c2b2"));
    for (const x of [-1.6, 1.6]) hull.push(box(0.5, 0.5, z0 - z1, x, fb + 0.4, (z0 + z1) / 2, "#9aa0a6"));
    hull.push(box(B * 0.84, 1.6, 4, 0, fb + 0.35, (z0 + z1) / 2, "#c9c3b4"));
    for (let k = 1; k < 6; k++) hull.push(box(B * 0.55, 0.45, 1.4, 0, fb + 0.35, z1 + ((z0 - z1) * k) / 6, "#a24433"));
    hull.push(cyl(0.6, 9, B * 0.3, fb, (z0 + z1) / 2 + 6, "#d9b44a", 6));
  } else if (kind === "cargo") {
    const z0 = bridgeZ - 3, z1 = -L / 2 + 0.14 * L, bays = Math.max(2, Math.floor((z0 - z1) / 13));
    const cc = ["#b8442f", "#2d6aa3", "#c99a2e", "#3c8a5a", "#7d3e8f", "#9ea3a8", "#2b8a8a"];
    for (let k = 0; k < bays; k++) {
      const tiers = 2 + ((k * 7) % 3);
      hull.push(box(B * 0.88, 2.6 * tiers, (z0 - z1) / bays - 0.8, 0, fb + 0.2, z1 + ((k + 0.5) * (z0 - z1)) / bays, cc[(k * 3) % cc.length]));
    }
    hull.push(box(B * 0.7, 2.4, 0.07 * L, 0, fb, -L / 2 + 0.1 * L, deckC));
  } else if (kind === "passenger") {
    // feribot/yolcu: uzun çok katlı üst yapı, köprü üstü önde
    houseLen = 0.72 * L; houseW = B * 0.9;
    const hz = 0.04 * L, levels = Math.max(1, Math.round(hh / 2.6));
    for (let k = 0; k < levels; k++) {
      const lz = houseLen * (1 - 0.08 * k);
      house.push(box(houseW * (1 - 0.03 * k), hh / levels - 0.1, lz, 0, fb + (k * hh) / levels, hz + 0.03 * L * k, "#f7f7f3"));
      house.push(box(houseW * (1 - 0.03 * k) + 0.08, 0.9, lz * 0.96, 0, fb + (k * hh) / levels + 0.6, hz + 0.03 * L * k, "#22313f"));
    }
    house.push(box(houseW * 0.25, hh * 0.35, L * 0.06, 0, fb + hh, hz + houseLen * 0.2, "#e2463a"));
    bridgeZ = hz - houseLen / 2;
  } else {
    // römorkör / balıkçı / gezi / küçük: orta kabin
    houseLen = clamp(0.3 * L, 2, 14); houseW = B * 0.62;
    const hz = kind === "fishing" ? 0.1 * L : -0.05 * L;
    house.push(box(houseW, hh, houseLen, 0, fb, hz, kind === "tug" ? "#f1efe8" : "#eeeeea"));
    house.push(box(houseW + 0.05, Math.min(1, hh * 0.3), houseLen * 0.8, 0, fb + hh * 0.55, hz, "#1b2733"));
    if (kind === "pleasure") house.push(cyl(0.12, clamp(L * 1.2, 4, 25), 0, fb, hz - houseLen * 0.4, "#d8d8d8", 5));
    if (kind === "tug") house.push(box(houseW * 0.35, hh * 0.6, houseLen * 0.25, 0, fb + hh, hz + houseLen * 0.2, "#202428"));
    bridgeZ = hz - houseLen / 2;
  }
  const m: ShipModel = {
    hull: mergeGeometries(hull)!, house: mergeGeometries(house.length ? house : [box(0.01, 0.01, 0.01, 0, 0, 0, "#000")])!,
    bridgeZ, eyeY: houseY + hh - 1.3, houseHalfW: (houseW || B * 0.6) / 2,
  };
  m.hull.computeBoundingSphere(); m.house.computeBoundingSphere();
  cache.set(key, m);
  return m;
}

export const SHIP_MAT = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.6, metalness: 0.08 });

/** Dümen suyu (köpük izi): gemi arkasında hıza göre uzayan yarı saydam üçgen. */
export const WAKE_MAT = new THREE.MeshBasicMaterial({ color: "#e8f3f7", transparent: true, opacity: 0.38, depthWrite: false });
export function wakeGeom(): THREE.BufferGeometry {
  const g = new THREE.BufferGeometry();
  // birim: genişlik 1 (kıçta), uzunluk 1 (+z yönünde, kıçtan geriye)
  g.setAttribute("position", new THREE.Float32BufferAttribute([-0.5, 0, 0, 0.5, 0, 0, 1.6, 0, 1, -0.5, 0, 0, 1.6, 0, 1, -1.6, 0, 1], 3));
  return g;
}
