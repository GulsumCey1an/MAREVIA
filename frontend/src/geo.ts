// Display-only helpers (safety-critical math lives in the backend).
const R = 6371008.8;
export const KN = 1852 / 3600;

export function project(lat: number, lon: number, cogDeg: number, distM: number): [number, number] {
  const c = (cogDeg * Math.PI) / 180;
  const dLat = (distM * Math.cos(c)) / R;
  const dLon = (distM * Math.sin(c)) / (R * Math.cos((lat * Math.PI) / 180));
  return [lon + (dLon * 180) / Math.PI, lat + (dLat * 180) / Math.PI];
}

export function enu(lat0: number, lon0: number, lat: number, lon: number): [number, number] {
  const x = ((lon - lon0) * Math.PI / 180) * R * Math.cos((lat0 * Math.PI) / 180);
  const y = ((lat - lat0) * Math.PI / 180) * R;
  return [x, y];
}

export const nm = (m: number) => m / 1852;
export const fmt = (v: number | null | undefined, d = 1) => (v == null || Number.isNaN(v) ? "—" : v.toFixed(d));
export function mmss(s: number): string {
  const sign = s < 0 ? "-" : "";
  const a = Math.abs(Math.round(s));
  return `${sign}${Math.floor(a / 60)}:${String(a % 60).padStart(2, "0")}`;
}
export function utcAt(epoch: string | null | undefined, t: number): string {
  if (!epoch) return "—";
  return new Date(new Date(epoch).getTime() + t * 1000).toISOString().slice(11, 19) + "Z";
}
