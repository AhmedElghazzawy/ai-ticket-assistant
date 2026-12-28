# 0031: Canlı zincirde ölçülen model önce

**Durum:** Kabul edildi (2026-12-28, proje sahibi). ADR 0021'in model sırasını değiştirir; hedge (9 sn),
süre sınırı (25 sn) ve yeniden sorma (ADR 0030) aynı kalır.

## Bağlam
ADR 0021 en güçlü ücretsiz modelleri öne almıştı. Üç hafta sonra görülenler:
- `gemini-4-hydrogen`, `gemini-3.8-flash` ve `gemini-helium` günde **20** ücretsiz istek veriyor (API'nin 429
  cevabı, 2026-12-28); bir talep 2-3 istek ister. Yani günün ilk 7-10 talebinden sonra cevabı zaten
  `gemini-3.5-flash-lite` yazıyordu, ama öğrenci önce iki modelin başarısız olmasını bekliyordu.
- README'deki bütün skorlar `gemini-3.5-flash-lite` ile ölçüldü. Zincirin başında başka model varken canlı
  site, ölçülen sistem değildi.
- `gemini-3.1-flash-lite`'ın ayrı bir günlük kotası var (yaklaşık 500 istek) ve 3.5 yoğunken 5-8 sn'de cevap
  verdi. ADR 0018'de güvenilmez görülmüştü; bu yüzden yeniden ölçüldü.

## Karar
Canlı zincir: `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-helium` (`core/settings.py`).
Önce ölçülen model, sonra kendi kotası olan ve etiketleri ölçülmüş yedek, en son günde 20 isteklik güçlü model.

## Sonuçlar
Yedek modelin etiketleri dev setinde iki kez ölçüldü (n=120, `eval/results_high_gemini-3.1-flash-lite.json`):

| | 3.1 Flash-Lite, 1. tur | 3.1 Flash-Lite, 2. tur | 3.5 Flash-Lite (pipeline eval, 2026-12-26) |
|---|---|---|---|
| Kategori | %97,5 [93-99] | %94,2 [88-97] | %96,7 [92-99] |
| Öncelik | %83,3 [76-89] | %78,3 [70-85] | %88,3 [81-93] |
| Escalation | %90,0 [83-94] | %91,7 [85-95] | %97,5 [93-99] |
| Kaçırılan escalation (35 talepten) | 1 (504: cevap yok) | 1 (504: cevap yok) | 0 |
| Gereksiz escalation (85 talepten) | 10 | 7 | 3 |

- Yedek model cevap verdiği hiçbir talepte escalation kaçırmadı; iki kayıp da 60 sn'lik zaman aşımıydı ve
  canlıda böyle bir durumda sıradaki model sorulur. Hatası temkinli yönde: daha çok talebi personele yollar.
- İki turda 115 talebin 15'inde en az bir etiket değişti (kategori %98, escalation %95 aynı): tek turun
  sayıları birkaç puan oynar.
- Üç tur da aynı istem ve aynı 120 taleple yapıldı. Aralıklar kısmen örtüşür: escalation farkı büyük olasılıkla
  gerçek, kategori farkı gösterilmiş değildir.
- `gemini-helium`'un etiketleri ölçülmedi (günde 20 istek). Yalnızca iki model de cevap vermezse sorulur; karar
  kuralı ve alıntı kontrolleri her modelde aynı kodda çalışır.
- Aynı 5 soruyla yoğun bir anda: eski sıra 2/5, yeniden soran zincir 4/5, Flash-Lite önde 5/5 (ADR 0030).

## Alternatifler
- **Hydrogen önde kalsın:** cevapların günde en çok 7-10'u daha güçlü modelden gelir, geri kalan herkes daha
  uzun bekler. Reddedildi.
- **Güçlü modeli yalnızca cevap adımında kullanmak:** etiketler ölçülen modelde kalır. Ayrıca ölçülecek.
- **Gemma 4 veya `gemini-3.6-flash`:** denendiğinde çoğunlukla 503 veya zaman aşımı verdi. Reddedildi.
