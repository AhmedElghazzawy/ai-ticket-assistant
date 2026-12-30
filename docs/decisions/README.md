# Karar kayıtları (Architecture Decision Records)

Projedeki önemli seçimler, her biri kısa bir dosyada: bağlam, karar, sonuçlar ve düşünülen alternatifler. Amaç: "neden böyle yapıldı?" sorusunun cevabı koddan değil, buradan okunabilsin.

| No | Karar | Durum |
|---|---|---|
| [0001](0001-llm-gemini-flash-lite.md) | LLM: Gemini Flash-Lite, structured output, temperature 1.0, thinking `high` | Kabul edildi (canlı seçim: 0018, 0021) |
| [0002](0002-decision-is-plain-code.md) | Otomatik gönderim kararı yapay zekâ değil, sade kod; 6 kontrolün hepsi geçmeli | Kabul edildi (0010, 0019, 0024 ile genişletildi) |
| [0003](0003-locked-test-set.md) | Kilitli test seti: prompt ayarında asla kullanılmaz | Kabul edildi |
| [0004](0004-postgres-pgvector.md) | Talepler ve belge arama için Postgres + pgvector (SQLite ve bellek içi arama yerine) | Kabul edildi |
| [0005](0005-hosting-render-neon.md) | Barındırma: Render (ücretsiz, Frankfurt) + Neon (ücretsiz Postgres) | Kabul edildi |
| [0006](0006-demo-mode-keeps-login.md) | Personel girişi kalır; herkese açık deneme için ayrı demo modu | Kabul edildi |
| [0007](0007-client-ip-header.md) | Rate limit için ziyaretçi adresi: yalnızca güvenilen proxy başlığı | Kabul edildi |
| [0008](0008-first-help-on-forwarded-tickets.md) | Yönlendirilen taleplerde güvenli "ön bilgi" (escalate edilenlerde asla) | Kabul edildi (0010, 0019, 0020, 0024 ile güncellendi) |
| [0009](0009-student-ticket-access-code.md) | Öğrencinin kendi talebi: gizli kod ile durum, personel cevabı ve geri bildirim | Kabul edildi |
| [0010](0010-prompt-injection-defence.md) | Prompt injection savunması: talebi çitle, alıntıyı kodla doğrula | Kabul edildi |
| [0011](0011-agent-instructions-and-guardrails.md) | Claude Code için tek, kısa talimat dosyası (CLAUDE.md), kurallar kod olarak (hook'lar) | Kabul edildi |
| [0012](0012-package-factory-llm-provider.md) | Katmanlı paket, app factory ve LLMProvider arayüzü | Kabul edildi |
| [0013](0013-direct-answer-and-general-help.md) | Doğrudan cevap ve etiketli "genel bilgi" (resmî ve genel bilgi ayrı alanlarda) | Kabul edildi (0019, 0020 ile güncellendi) |
| [0014](0014-fallback-model.md) | Ana model aşırı yüklenince yedek model (yalnızca canlı API, eval'lerde asla) | 0018 ile değiştirildi |
| [0015](0015-main-model-3-1-flash-lite.md) | Canlı ana model gemini-3.1-flash-lite (dev setinde ölçülerek seçildi) | 0018 ile değiştirildi |
| [0016](0016-student-can-ask-for-a-person.md) | Öğrenci otomatik cevaptan sonra bir uzman isteyebilir ("Bir uzmana gönder") | Kabul edildi |
| [0017](0017-ticket-audit-trail.md) | Talep geçmişi: değiştirilemeyen bir denetim kaydı (kim, ne zaman, ne yaptı) | Kabul edildi |
| [0018](0018-live-model-chain.md) | Canlı API için model zinciri, hedged request ve 25 sn süre sınırı | Kabul edildi (sıra: 0021; toplam süre: 0024) |
| [0019](0019-advisor-answers-and-contact-check.md) | Danışman üslubunda cevaplar ve iletişim bilgisi kontrolü (bağlantı, e-posta, telefon belgelerde olmalı) | Kabul edildi |
| [0020](0020-help-on-non-urgent-escalated-tickets.md) | Acil olmayan escalate taleplerinde de kontrol edilmiş ön bilgi ve genel bilgi; acil olanlarda yapay zekâ metni yok | Kabul edildi |
| [0021](0021-strongest-free-models-first.md) | Canlı zincirde en güçlü ücretsiz modeller önce: Hydrogen → 3.8 Flash → 3.5 Flash-Lite | Yerini aldı: 0031 |
| [0022](0022-office-contacts-from-code.md) | Yönlendirilen talepte birimin resmî telefonu ve e-postası koddan gösterilir (faks numaraları hariç) | Kabul edildi |
| [0023](0023-ask-back-on-vague-tickets.md) | Belirsiz taleplerde bir kez geri soru; cevap aynı talepte yeniden çalışır (acil escalate taleplerinde asla) | Kabul edildi |
| [0024](0024-live-search-of-the-university-site.md) | Belgeler eşleşmediğinde birimin bilecik.edu.tr sayfalarında arama; sayfa güvenilmez veri, asla otomatik gönderilmez | Kabul edildi |
| [0025](0025-hybrid-retrieval-rejected.md) | Hibrit arama (anlam + anahtar kelime, RRF) denendi: dev setinde daha kötü, reddedildi | Reddedildi |
| [0026](0026-tracing-with-opentelemetry.md) | Her talep için OpenTelemetry izi, yerelde Jaeger; varsayılan kapalı, hiçbir öğrenci metni yok | Kabul edildi |
| [0027](0027-local-models-for-evaluation-only.md) | Yerel açık modeller (Ollama) yalnızca sınıflandırıcı eval'i için; adaptör `evals/` içinde, canlı API kullanamaz | Kabul edildi |
| [0028](0028-no-message-is-lost-when-no-model-answers.md) | Hiçbir model cevap vermezse talep yine kaydedilir ve nöbetçi personele gider | Kabul edildi |
| [0029](0029-tickets-written-and-labelled-by-several-models.md) | 400 yeni talep: beş ajan yazdı, iki bağımsız etiket ve bir hakem; 240 geliştirme, 160 kilitli | Kabul edildi |
| [0030](0030-ask-a-briefly-busy-model-again.md) | Kısa süre meşgul olan modele aynı talepte yeniden sorulur (2 sn sonra, en fazla 3 deneme) | Kabul edildi |
| [0031](0031-measured-model-first.md) | Canlı zincirde ölçülen model önce, sonra kendi kotası olan yedek; ADR 0021'in sırasını değiştirir | Kabul edildi |
| [0032](0032-help-first-with-five-sections.md) | Önce yardım, sonra yönlendirme; cevap adımı beş bölüm okur | Öneri |
| [0033](0033-general-questions-answered-without-staff.md) | Genel sorular genel bilgiyle cevaplanır ve kapanır; üç işaret anlaşmazsa personele gider | Öneri |
| [0034](0034-search-the-whole-university.md) | Belgeler yetmeyince birimlerin siteleri, ana site ve ders kataloğu aranır | Öneri |

Yeni bir önemli karar alındığında bir sonraki numarayla yeni dosya eklenir. Bir karar değişirse eski dosya silinmez: durumu "Yerini aldı: 00XX" olur.
