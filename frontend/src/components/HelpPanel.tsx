// Turkish beginner-friendly glossary of every screen element, abbreviation, status and metric.
const SECTIONS: [string, [string, string][]][] = [
  ["Resmî Senaryolar (yarışma)", [
    ["RESMİ SENARYO", "Organizasyonun senaryo dosyası çalıştırılır: karar aralığı (adim_sn, 30 s), fizik limitleri, bitiş ve CPA ayarları dosyadan okunur. Tanker resmî ilerletme fonksiyonu (bogaz.py · ilerlet) ile hareket eder. Trafik dosyadaki kayıtlardır ve tepki vermez; her adımda yalnızca o ana kadar gelmiş kayıtlar kullanılır."],
    ["Eğitilmiş AI", "Rota ve hız kararlarını, resmî geçiş verisinden (kesilmiş geçişler + günlük AIS trafiği) eğitilmiş yerel bir makine öğrenmesi modeli üretir (gradyan artırmalı karar ağaçları / benzeri). Harici yapay zekâ servisi (Claude, ChatGPT vb.) çalışma anında KULLANILMAZ; sistem internetsiz çalışır."],
    ["Güvenlik kalkanı", "Modelin önerisini denetler ve yalnızca kısıtlar: (1) resmî çarpışma kuralı — resmî trafik konumuna 50 m'den yakın geçiş yasaktır; kalkan buna 30 m mühendislik payı ekleyip 4 adım (2 dk) ileriye bakar; (2) resmî yasak alan (kara veya DRVAL2 ≤ 10 m) ve kapsam dışı 300 s ileri yuvarlanarak denetlenir. Öneri uygunsuzsa ona en yakın uygun seçenek uygulanır ve 'müdahale' olarak gerekçesiyle kaydedilir. Ham model kararı ile uygulanan karar ayrı gösterilir. Uzun ufuklu trafik payı (eğitim AIS'inden ölçülen kritik mesafe) yalnız UYARIdır."],
    ["Yardımsız temel çizgi", "Resmî temel çizgi tanımı: hedef hız 9.1 kn, rota = eksen yönü − atan(e / 300 m) (eksene geri dönüş), fizik limitleri uygulanır, trafik farkındalığı yoktur. Kriter 1–3 puanları bu temel çizginin hatasına göre normalize edilir."],
    ["Kayıtlı iz", "Senaryodaki gerçek geminin kaydı (gercek_iz). Yalnızca değerlendirme içindir; karar verirken asla kullanılmaz ve final senaryolarda bulunmayabilir."],
    ["Karaya oturma (resmî)", "Resmî yardımcı HaritaKontrol: ardışık iki nokta arasındaki adım çizgisi kara alanına (LNDARE) ya da DRVAL2 ≤ 10 m derinlik alanına değerse karaya oturma sayılır. Uç noktalar değil tüm adım çizgisi kontrol edilir."],
    ["Resmî puan", "Kriter 1–3 için: puan = 5 × max(0, 1 − hata / max(temel_hata, taban)); taban 25 m, 30 s, 0.2 kn; 100 m ızgara, ilk varış. Çarpışma (< 50 m), karaya oturma, fiziksel ihlal veya çıkışa ulaşamama o senaryoda 1–3'ü geçersiz kılar. Ekranda gösterilen değerler YEREL TAHMİNDİR; resmî kontrol.py ve jüri puanı yerine geçmez. Ayrıntı: Yarışma Merkezi."],
    ["Risk 1.00", "Sezgisel risk skorunun üst sınırıdır: hedef, kritik mesafenin (emniyet domeni yarıçapının yarısı) içinde demektir. %100 çatışma olasılığı DEĞİLDİR."],
    ["Doğrusal CPA ↔ Rota-CPA ↔ Plan min. mesafesi", "Doğrusal CPA: iki gemi şimdiki rota/hızını korursa. Rota-CPA: kendi gemi geçiş planını kıvrımlarıyla izlerse. Plan min. mesafesi / kalkan payı: seçilen eylemle ufuk boyunca öngörülen en küçük mesafe. Tanımları farklıdır; birbirinin yerine kullanılamaz. Gerçek ayrım (değerlendirme) ise tam kayıttan sonradan hesaplanır."],
    ["Güvenli seçenek yok", "Değerlendirilen hiçbir manevra ufuk boyunca kritik sınırın dışında kalmıyor. Sistem en az kötü seçeneği uygular ve bunu açıkça söyler; operatör kararı gerekir."],
    ["Çarpışma (resmî)", "T anında, her trafik gemisinin [T−180 s, T] aralığındaki son kaydı resmî ilerlet ile T'ye taşınır; tankere 50 m'den yakınsa çarpışma sayılır. Sonuçlar tablosundaki 'Çarpışma' sütunu bu tanımla hesaplanır."],
    ["CPA/TCPA zaman serisi", "Sağ paneldeki grafik: her adımda en küçük CPA (TCPA ≥ 0), resmî trafik konumuna gerçek ayrım ve o hedefin TCPA'sı. Grafiğe veya risk olayına tıklamak oynatıcıyı o adıma götürür."],
    ["Yarışma Merkezi", "Üst çubuktaki düğme: 20 kriterlik kanıt matrisi, açık senaryo yerel tahminleri ve s/e grafikleri, model karşılaştırma, final teslim durumu ve tekrarlanabilirlik (model SHA-256, tohum, veri sürümü)."],
    ["Veri göstergeleri", "Kendi gemi verisi, hedef verisi ve harita kapsamından türetilen göstergeler. Kalibre edilmemiştir; bir olasılık değildir."],
  ]],
  ["Modlar", [
    ["SENTETİK SİMÜLASYON", "Elle hazırlanmış kontrollü senaryo. Gemiler ve harita gerçek değildir; algoritmaları güvenle denemek için kullanılır."],
    ["TARİHSEL REPLAY", "Resmî AIS kaydı olduğu gibi oynatılır. Hiçbir gemi simüle edilmez. AI kaptan yalnızca DANIŞMANDIR: gerçek gemi bu önerileri hiç almamıştır."],
    ["KARŞI-OLGUSAL", "Seçilen tanker, kayıttaki başlangıç durumundan itibaren SİMÜLE edilir (AI açık ya da kapalı). Diğer gemiler kayıttaki gibi hareket eder ve simüle tankere TEPKİ VERMEZ."],
    ["Jüri modu / Gelişmiş mod", "Jüri modu sadeleştirilmiş ekran ve tek tıkla demo adımları sunar. Gelişmiş mod tüm panelleri, parametreleri ve veri araçlarını açar."],
  ]],
  ["Kısaltmalar", [
    ["AIS", "Otomatik Tanımlama Sistemi: gemilerin konum, hız ve rota yayınları."],
    ["CPA", "En yakın geçiş mesafesi (Closest Point of Approach): iki gemi rota/hızını korursa birbirine en çok ne kadar yaklaşır."],
    ["TCPA", "En yakın geçişe kalan süre. Negatif ise gemiler uzaklaşıyordur ('açılıyor')."],
    ["Rota boyunca en yakın", "CPA'nın rota-farkında sürümü: kendi tanker geçiş planını (kıvrımlar dâhil) izlerken hedefe en çok ne kadar yaklaşacağı. Risk skoru planı olan oturumlarda bunu kullanır."],
    ["SOG / COG", "Yere göre hız (knot) / yere göre rota (derece). Akıntıda pruva yönünden farklı olabilir."],
    ["Pruva (HDG)", "Geminin baş tarafının baktığı yön."],
    ["ROT", "Dönüş hızı (derece/dakika)."],
    ["XTE", "Rotadan yanal sapma (metre); + sancak tarafı."],
    ["COLREG", "Denizde Çatışmayı Önleme Tüzüğü. K9 dar kanal, K13 yetişme, K14 baş başa, K15 kesişme, K16 yol veren, K17 yol hakkı olan, K8 kaçınma eylemi."],
    ["nm / kn", "Deniz mili (1852 m) / knot (deniz mili/saat)."],
    ["UKC", "Omurga altı boşluk; resmî derinlik verisi olmadığı için hesaplanamaz (BİLİNMİYOR)."],
  ]],
  ["Risk ve durumlar", [
    ["Risk skoru 0–1", "CPA, TCPA, mesafe ve emniyet domeninden türetilen sezgisel gösterge. OLASILIK DEĞİLDİR."],
    ["Seviyeler", "KRİTİK ≥0.8 · YÜKSEK ≥0.5 · ORTA ≥0.25 · DÜŞÜK >0 · YOK = 0 · BİLİNMİYOR = veri eksik."],
    ["Emniyet domeni", "Kendi geminin etrafındaki elips (baş/kıç/sancak/iskele, gemi boyu cinsinden). İndeks <1 = başka gemi domenin içinde."],
    ["GÜVENLİ SEÇENEK VAR", "Seçilen planda öngörü ufku boyunca domen ihlali, temas veya kara öngörülmüyor. Garanti değildir."],
    ["SINIRDA", "Domen ihlali öngörülüyor veya plan bilinmeyen sulara çıkıyor."],
    ["GÜVENLİ SEÇENEK YOK", "Değerlendirilen hiçbir manevra kritik sınırın dışında kalmıyor; karar operatöre/kılavuz kaptana bırakılmalı."],
    ["Veri kalitesi", "ölçülmüş = AIS kaydı · ara değer = iki kayıt arası doğrusal · eski = boşluk tahmini veya donmuş son konum (belirsiz, çarpışma sayılmaz)."],
    ["Güven %", "Veri kalitesi, harita kapsamı ve model varsayımlarından türetilir; doğruluk iddiası değildir."],
  ]],
  ["Harita", [
    ["Kıyı çizgisi", "OpenStreetMap'ten alınmış, çevrimdışı paketlenmiş görsel altlık. Kara = kesin tehlike; su = derinlik BİLİNMİYOR (güvenli sayılmaz)."],
    ["Emniyet koridoru", "Kayıtlı geçişin ±200 m çevresi. Dışı haritasız ve bilinmiyor; kaptan oraya çıkmayı cezalandırır."],
    ["Tahmini iz + halkalar", "10 dakikalık tahmin. Halkalar varsayılan konum belirsizliğidir (taban 10 m + rota ±5°, hız ±0.5 kn)."],
    ["CPA hattı", "En yakın geçiş anında iki geminin konumlarını birleştirir. Kalabalığı önlemek için yalnız riskli hedefler gösterilir."],
    ["Renkler", "Turkuaz halka = kendi tanker · turuncu = seçili hedef · kırmızı/turuncu/sarı/yeşil = risk seviyesi · soluk = ilgisiz hedef."],
    ["Risk alanı", "Önümüzdeki 5 dk için her ızgara noktasında öngörülen trafik riski (olasılık değil)."],
    ["Anomaliler", "Kural tabanlı AIS anomalileri: konum sıçraması, AIS sessizliği, hız sınırı, SOG tutarsızlığı, pruva/COG farkı, kanalda duruş."],
  ]],
  ["Düğmeler", [
    ["▶ / ❚❚", "Simülasyonu oynat / duraklat (sabit adımlı, deterministik)."],
    ["+1s +10s +60s", "Simülasyonu belirtilen saniye kadar ilerletir."],
    ["⟲", "Oturumu baştan başlatır (aynı başlangıç koşulları)."],
    ["AI AÇIK/KAPALI", "Karşı-olgusal ve sentetik modda AI kaptanı devreye alır / yardımsız temel çizgiye döner."],
    ["Risk alanı", "Öngörülen risk ısı haritasını açar."],
    ["◎ Takip · ⌖ Gemiye git · ⤢ Rotayı sığdır", "Haritayı kendi tankere kilitler / tankere yakınlaşır / tüm rotayı gösterir."],
    ["☰ Katmanlar", "Harita katmanlarını tek tek açıp kapatır."],
    ["AI vs yardımsız", "Aynı başlangıç koşullarıyla iki varyantı koşturur ve aynı metrik koduyla karşılaştırır."],
    ["What-if", "Seçtiğiniz rota/hız değişikliğinin sonucunu tahmin eder (gerçekleşmez)."],
    ["Rapor", "Oturumun metrikleri, kararları ve sınırlamaları JSON/Markdown olarak indirilir."],
  ]],
  ["Metrikler", [
    ["Kritik risk süresi", "En yüksek risk skorunun ≥0.8 olduğu toplam saniye."],
    ["Çatışma", "Gövde poligonlarının kesiştiği olay sayısı (pilot/römorkör/liman teknesi ve eski verili hedefler ayrı sayılır)."],
    ["Min mesafe", "Merkezden merkeze en küçük mesafe."],
    ["Min domen indeksi", "En düşük domen indeksi (<1 ihlal, <0.5 kritik)."],
    ["Rota sapması", "Geçiş planından en büyük/ortalama yanal sapma."],
    ["Karar değişikliği", "Kaptanın manevra kararını kaç kez değiştirdiği (az = kararlı)."],
  ]],
];

export function HelpPanel({ onClose }: { onClose: () => void }) {
  return (
    <div className="modal" onClick={onClose}>
      <div className="modal-body" onClick={(e) => e.stopPropagation()}>
        <div className="row-between"><h2>Yardım · Kavramlar ve Ekran Rehberi</h2><button onClick={onClose}>Kapat ✕</button></div>
        <p className="hint">MAREVIA bir yarışma simülasyonu ve karar destek prototipidir; sertifikalı seyir sistemi değildir. Ayrıntılı rehber: USER_GUIDE_TR.md</p>
        <div className="help-grid">
          {SECTIONS.map(([title, rows]) => (
            <section key={title}>
              <h3>{title}</h3>
              <dl>{rows.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
            </section>
          ))}
        </div>
      </div>
    </div>
  );
}
