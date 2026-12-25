# 0026: Her talep için OpenTelemetry izi (trace), yerelde Jaeger

**Durum:** Kabul edildi (2026-12-13). Bakımcının seçimi: OpenTelemetry + Jaeger (daha basit seçenek
olan "loglara adım süreleri" yerine).

## Bağlam
Bir talep birçok adımdan geçiyor: sınıflandırıcı (paralel), arama, cevap, gerekirse site araması ve
ikinci cevap; her model çağrısı da canlı zincirde (ADR 0018, 0021) birden çok modeli deneyebiliyor.
Loglar her çağrıyı ayrı satır olarak gösteriyor ama "bu talep 17 saniyede neden bitti, hangi model
cevap verdi" sorusunu tek bakışta cevaplamıyor.

## Karar
1. **OpenTelemetry** (`opentelemetry-api`, `-sdk`, `-exporter-otlp-proto-http`): sektör standardı;
   izler OTLP/HTTP ile gönderilir, sağlayıcıya bağlı değil.
2. **Varsayılan kapalı:** `OTEL_ENDPOINT` boşsa sağlayıcı kurulmaz; API'nin no-op tracer'ı hiçbir şey
   göndermez (testler, CI, Render). Yerelde `make trace` Jaeger'ı başlatır (compose profili
   `tracing`, imaj sürüm ve özetle sabit), arayüz http://127.0.0.1:16686.
3. **Spanlar:** `ticket` (kök) → `classify`, `search`, `answer`, `site_search`, `answer_with_pages`;
   her denemede `gemini_call` (model, aşama, token sayıları). Sınıflandırıcı ayrı iş parçacığında
   koşar; bağlam (`contextvars`) kopyalandığı için spanları aynı izin altında kalır.
4. **Gizlilik, loglarla aynı kural:** spanlarda öğrencinin yazdığı hiçbir şey yok (metin değil uzunluk,
   arama kelimeleri değil birim ve sayfa sayısı). Hata durumunda yalnızca hatanın **türü** saklanır;
   mesaj ve yığın izi (stack trace) saklanmaz, çünkü bir doğrulama hatası modelin çıktısını, o da
   talebi tekrar edebilir (`core.tracing.span`, testli). İlk deneme bunu yakaladı: OpenTelemetry
   varsayılan olarak istisnanın mesajını bir "exception" olayı olarak kaydediyordu.
   **Ek (2026-12-24, güvenlik incelemesi):** FastAPI, bir iz sağlayıcı varsa kendi spanlarını da
   üretiyordu ve bunlarda sorgu metninin tamamı vardı (ör. personelin arama kelimeleri). Bu yüzden
   `create_app` içinde FastAPI'nin kendi telemetrisi kapalıdır (testli).
5. **Dışa aktarma arka planda** (`BatchSpanProcessor`): öğrencinin isteği Jaeger'ı beklemez.

## Sonuçlar
- İlk gerçek iz (2026-12-13): `gemini-4-hydrogen` 429 ile reddedildi; hata gövdesi Google'ın kotasını
  açıkça yazdı: **günde 20 istek** (ücretsiz katman). ADR 0021'deki açık soru böylece cevaplandı.
  Aynı izde 3.8-flash 503 verdi ve talep 9,8 sn'de "model cevap vermedi" ile bitti; bir sonraki izde
  talep 17,3 sn'de Flash-Lite ile otomatik gönderildi.
- Üç yeni paket (ve protobuf); test çalışırken FastAPI'nin kendi telemetri modülünden bir
  kullanımdan kaldırma (deprecation) uyarısı görünüyor, davranışı etkilemiyor.
- Canlı ortamda (Render) iz yok: ücretsiz ve kredi kartı istemeyen bir iz servisi seçilmedi.

## Değerlendirilen alternatifler
- **Loglara adım süreleri:** yeni kütüphane yok, ama zaman çizelgesi ve iç içe model denemeleri yok.
- **Otomatik enstrümantasyon (FastAPI, httpx, psycopg):** daha çok span, ama URL ve sorgu
  parametreleri gibi verilerin span'a girip girmediğini her paket için ayrıca denetlemek gerekirdi;
  önce yalnızca elle, kontrol edilen spanlar.
