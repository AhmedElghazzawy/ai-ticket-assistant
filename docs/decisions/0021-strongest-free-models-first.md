# 0021: Canlı zincirde en güçlü ücretsiz modeller önce

**Durum:** Yerini aldı: 0031 (2026-12-28). Kabul edilmişti (2026-12-07). ADR 0018'in model sırasını değiştirir; zincir, hedge (9 sn) ve
süre sınırı (25 sn) aynı kalır.

## Bağlam
Cevaplar doğru ama sığ kalıyordu ve canlı zincirin ilk modeli en hafif model olan
`gemini-3.5-flash-lite` idi. Google'ın model sayfasında (aistudio.google.com/docs/models, 2026-12-07)
Gemini 4 ailesi listeleniyor: `gemini-4-carbon` ve `gemini-4-neon` ücretsiz katmanda yok ("not
available on the Free tier"); `gemini-4-hydrogen` ve `gemini-3.8-flash` ücretsiz. Para harcamamak
proje kuralı olduğu için Neon ve Carbon elendi. Google AI Pro aboneliği, belgelere göre API kotası
vermez.

Aynı gün dev setinde sınıflandırıcı eval'i denendi: her iki model de birkaç 503 ("high demand") ve
ardından 429 (kota bitti) verdi, 4 istekten sonra durdu; hiçbir talep ölçülemedi. Yani ücretsiz
kotaları küçük ve modeller yoğun. ADR 0018'in ölçümünde (2026-11-14) Hydrogen çalışıyordu (classify
5,4 sn, answer 12,9 sn), 3.8 Flash aşırı yüklüydü.

## Karar
Kararı proje sahibi verdi: canlı zincir `gemini-4-hydrogen` → `gemini-3.8-flash` →
`gemini-3.5-flash-lite` (`core/settings.py`). Son halka bilerek en geniş kotası olan model: ilk iki
modelin kotası bitince veya yoğunken 429/503 hemen sıradakine devreder ve başarısız model 2 dakika
sona alınır (ADR 0018), böylece site hiçbir zaman cevapsız kalmaz. `gemini-3.1-flash-lite` zincirden
çıktı (ADR 0018'de güvenilmez ölçülmüştü). Eval'ler hâlâ `GEMINI_MODEL` ile tek modeli ölçer.

## Sonuçlar
- Kotası olduğu sürece cevapları daha güçlü bir model yazar.
- **Ölçülmedi:** README'deki skorlar `gemini-3.5-flash-lite` ile ölçüldü. Hydrogen ve 3.8 Flash dev
  setinde ölçülemedi (kota). Güvenlik kontrolleri (alıntı, kaynak, iletişim bilgisi, karar kuralı)
  model ne olursa olsun kodda çalışır, ama sınıflandırıcının escalation ve `urgent` etiketleri
  (ADR 0020'nin dayandığı) yeni modelde ölçülmedi. Kota sıfırlanınca (gece yarısı Pasifik saati)
  önce sınıflandırıcı, sonra pipeline eval'i Hydrogen ile çalıştırılır; kaçırılan escalation veya
  güvensiz otomatik gönderim çıkarsa sıra geri alınır.
- Yoğun anlarda ilk iki model atlanabilir: öğrenci birkaç saniye fazla bekleyebilir.
- **2026-12-09 ikinci deneme (kota sıfırlandıktan sonra, 15:20):** yine 0 talep ölçüldü: 503 ve 504
  hataları, ardından 5 talepten sonra 429 (eval istemcisi talep başına 5 kez denediği için yaklaşık
  20-25 istek). Hydrogen ücretsiz katmanda ölçülebilir değil; canlıda takıldığında öğrenci hedge
  nedeniyle 9 sn, iki model takılırsa yaklaşık 18 sn fazla bekleyebilir ve cevabı çoğunlukla
  3.5-flash-lite yazar. Önerilen sıra (3.5-flash-lite önce) proje sahibine soruldu; sahibi Hydrogen'i
  önde tutmayı seçti.
- Loglardaki maliyet tahmini 3.5-flash-lite fiyatlarıyla hesaplanır; Hydrogen için yanlıştır
  (ücretsiz katmanda gerçek maliyet zaten sıfırdır).
- Ücretsiz katmanda Google verileri ürünlerini geliştirmek için kullanabilir (fiyat sayfası,
  Hydrogen: "Used to improve our products: Yes"); bu önceki modeller için de geçerliydi.

## Değerlendirilen alternatifler
- **Önce ölç, sonra değiştir:** daha temiz, ama bugün ölçüm mümkün değildi; sahibi beklemek yerine
  güvenli bir son halka ile geçişi seçti.
- **Neon / Carbon:** daha güçlü, ama ücretli. Reddedildi (para harcanmaz).
- **Yalnızca Hydrogen, yedeksiz:** küçük kota bitince site cevap veremezdi. Reddedildi.
