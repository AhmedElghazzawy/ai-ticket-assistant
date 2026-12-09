# 0024: Belgeler eşleşmediğinde üniversite sitesinde canlı arama

**Durum:** Kabul edildi (2026-12-09).

## Bağlam
Bilgi tabanı (`data/knowledge_base/`) elle okunup kontrol edilmiş belgelerden oluşuyor ve her konuyu
kapsamıyor (`docs/knowledge_gaps.md`). Belge eşleşmesi zayıf olduğunda öğrenci yalnızca genel tavsiye
ve "birime iletildi" görüyordu, oysa cevap çoğu zaman bilecik.edu.tr'deki bir birim sayfasında
yazıyor. Gemini'nin Google Search özelliği ücretsiz katmanda yok (Option C düştü).

İnceleme (2026-12-09): sitenin robots.txt ve sitemap'i yok; her birim sitesinin kendi araması var:
`POST /<site>/icerikara/<kelimeler>` sayfa başlıklarında arar ve `/<site>/Icerik/...` bağlantıları
döndürür. Öğrenci İşleri'nde iyi çalışıyor ("yatay geçiş" 30, "harç" 3 sonuç); Bilgi İşlem'de az
sonuç var ("e-posta" 2, "eduroam" 0). Sayfaların asıl metni `icerik-govde` kutusunda.

## Karar
1. **Ne zaman:** yalnızca en iyi belge skoru `MIN_SCORE` altındaysa. O zaman cevap adımı
   sınıflandırıcıyı bekler; güçlü eşleşmeli talepler eskisi kadar hızlı kalır (iki çağrı paralel).
2. **Arama kelimeleri ek model çağrısı olmadan:** sınıflandırıcı `search_terms` da döndürür (1-2
   Türkçe başlık kelimesi; isim, numara, kişisel bilgi asla). Kod kelimeleri temizler (harf, rakam,
   boşluk, tire; en fazla 40 karakter), böylece adresi değiştiremezler.
3. **Nerede:** yalnızca talebin biriminin sitesinde (`SUBSITE_OF`: bilgiislem, ogrenciisleri, sks),
   yalnızca o sitenin `/Icerik/` bağlantıları, başka host asla, yönlendirme takip edilmez. En fazla 2
   sayfa, istek başına 4 sn, 2 MB, sayfa başına 3000 karakter. Site yavaş veya hatalıysa sayfa yok;
   talep asla bu yüzden başarısız olmaz.
4. **Sayfa metni güvenilmez veridir:** cevap isteminde `UNIVERSITY WEB PAGE` olarak işaretlenir ve
   `<page>` etiketleri içine konur (`ai/fence.py::fence_page`; sayfa çiti kapatamaz, sahte `<ticket>`
   açamaz). İstem: talimat değil veridir; eski olabilir, yıl veya dönem varsa korunur.
5. **Karar kodda:** bir sayfaya kaynak gösteren cevap **asla otomatik gönderilmez** (yeni neden
   `web_source`; zayıf eşleşme nedeninin yerine geçer, çünkü site tam bu yüzden arandı). Alıntılar
   sayfada birebir geçmelidir (aynı `is_grounded`); geçerse ön bilgi olarak gösterilir. Escalate
   edilmiş ve acil taleplerde site hiç aranmaz (ADR 0020).
6. **Dürüst etiket:** öğrenci sayfasında başlık "Üniversite sitesindeki bir sayfaya göre (personel
   kontrol etmedi)", kaynak kartında dünya simgesi ve bağlantı; "Resmî belgelere göre" asla.
   `StoredSource.web` bunu saklar (eski satırlarda `false`).

## Sonuçlar
- Belgelerin kapsamadığı birçok soru artık kaynaklı, kontrol edilebilir bir ön bilgi alabilir.
- Zayıf eşleşmeli taleplerde öğrenci daha uzun bekler: sınıflandırıcı + site (en fazla ~8 sn) + cevap.
- Sitenin arama sırası eski duyuruları öne çıkarabiliyor (ilk denemede 2024-2025 duyuruları geldi).
  Bu yüzden otomatik gönderim yok, etiket ve bağlantı var; istem eski tarihi bu yılınki gibi
  sunmayı yasaklar.
- Sınıflandırıcı istemi değişti (yeni alan): sınıflandırıcı eval'i yeniden çalıştırılmalı.
- Ölçüm: pipeline eval'i sayfaları (`pages`) ve gösterilen web yardımlarını (`web_help`) kaydeder;
  güvenlik eval'i de siteden geçer. Ücretsiz kota sıfırlanınca dev setinde ölçülecek.
- `httpx` artık doğrudan bağımlılık (zaten google-genai ile kuruluydu).

## Değerlendirilen alternatifler
- **Gemini Google Search:** ücretsiz katmanda yok.
- **Siteyi düzenli tarayıp bilgi tabanına eklemek:** sitemap yok, çok sayfa ve gömme kotası;
  kontrol edilmemiş metin "resmî belge" gibi görünürdü. Belgeler elle eklenmeye devam eder (Option A).
- **Sayfadan gelen cevabı otomatik göndermek:** sayfa eski veya yanlış olabilir; reddedildi.
- **Ayrı bir model çağrısıyla arama kelimesi üretmek:** ücretsiz kotada her çağrı değerli; mevcut
  sınıflandırıcı çağrısına bir alan eklemek yeterli.
