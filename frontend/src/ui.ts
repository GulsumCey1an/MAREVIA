// UI state shared between the map, layer panel and jury/advanced modes (display only).
import type { RiskLevel } from "./api/types";

export type UiMode = "jury" | "advanced";

export interface LayerVis {
  coast: boolean; labels: boolean; marks: boolean; online: boolean; route: boolean; corridor: boolean; predictions: boolean;
  cpa: boolean; cpaAll: boolean; vectors: boolean; anomalies: boolean; dim: boolean; follow: boolean; tracks: boolean; domain: boolean;
}

export const DEFAULT_VIS: LayerVis = {
  coast: true, labels: true, marks: true, online: false, route: true, corridor: true, predictions: true,
  cpa: true, cpaAll: false, vectors: true, anomalies: true, dim: true, follow: false, tracks: true, domain: true,
};

export const LEVEL_COLOR: Record<RiskLevel, string> = {
  critical: "#ff4d5e", high: "#ff7a45", medium: "#ffb547", low: "#4fd18b", none: "#8aa0b4", unknown: "#b08cff",
};
export const LEVEL_TR: Record<RiskLevel, string> = {
  critical: "KRİTİK", high: "YÜKSEK", medium: "ORTA", low: "DÜŞÜK", none: "YOK", unknown: "BİLİNMİYOR",
};
export const QUALITY_TR: Record<string, string> = {
  measured: "ölçülmüş (AIS kaydı)", interpolated: "iki AIS kaydı arasında doğrusal ara değer", stale: "eski/boşluk tahmini (belirsiz)",
  simulated: "simülasyon",
};
export const ENC_TR: Record<string, string> = {
  head_on: "Baş başa", crossing_give_way: "Kesişme · yol ver", crossing_stand_on: "Kesişme · yol hakkı", overtaking: "Yetişen (biz)",
  overtaken: "Yetişilen (biz)", stationary: "Durağan", unknown: "Bilinmiyor", none: "Risk dışı",
};
export const SAFETY_TR: Record<string, [string, string]> = {
  clear: ["GÜVENLİ SEÇENEK VAR", "Seçilen planda öngörü ufku boyunca domen ihlali/temas öngörülmüyor (garanti değildir)."],
  marginal: ["SINIRDA", "Domen ihlali öngörülüyor veya plan bilinmeyen sulara çıkıyor; güvenli geçiş kanıtlanamıyor."],
  no_safe_option: ["GÜVENLİ SEÇENEK YOK", "Değerlendirilen hiçbir manevra kritik sınırın dışında kalmıyor; operatör kararı gerekir."],
  no_risk: ["RİSK YOK", "Menzilde çatışma riski taşıyan hedef yok."],
  unknown: ["BİLİNMİYOR", "Kendi gemi verisi eksik."],
};
