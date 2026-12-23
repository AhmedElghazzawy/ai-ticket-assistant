# 0025: Hibrit arama (anlam + anahtar kelime) denendi, reddedildi

**Durum:** Reddedildi (2026-12-13). Arama yalnızca anlam (pgvector) ile kalır.

## Bağlam
Yol haritasında "hibrit arama" vardı: Postgres tam metin araması (full-text search) ile pgvector'ü
sıra birleştirmesiyle (reciprocal rank fusion, RRF) birlikte kullanmak. Beklenti: "AKTS", "eduroam"
gibi tam terimler anlam aramasının biraz aşağıda bıraktığı kuralı öne çıkarır. Ölçümden önce dev
setinde hit@3 zaten %100, hit@1 %90,7 idi; iyileşme alanı doğru belgeyi birinci sıraya almaktı.

## Denenen tasarım (ölçümden önce sabitlendi)
- Migration 8: `kb_chunks.tsv`, parçanın kendi dili sözlüğüyle kök bulma (Türkçe "belgeler" → "belge").
- Talebin kelimeleri VEYA ile aranır (`plainto_tsquery`, `&` → `|`), `ts_rank` ile sıralanır.
- İki listenin ilk 20'si RRF ile birleştirilir (k=60, literatürdeki değer; ayarlanmadı).
- Skor kosinüs benzerliği olarak kalır; "zayıf eşleşme" kuralı anlamını korur.

## Ölçüm (`make eval SUITE=retrieval`, yalnızca gömme çağrısı, commit 58b6d45)
| Set | Yöntem | hit@1 | hit@3 | MRR |
|---|---|---|---|---|
| dev (n=54) | anlam | %90,7 | %100 | %95,1 |
| dev (n=54) | hibrit | %85,2 | %94,4 | %89,5 |

Kilitli setlerde de kazanç yok (test eşit; realistic'te bir talep ilk 3'ten düştü). Dev'de hibrit
4 talebi iyileştirdi, 7'sini kötüleştirdi. Neden (yalnızca dev talepleri okunarak): anahtar kelime
araması talepteki yan bir kelimeye takılıyor ("internship", "harç", "ders kaydı") ve ilk 3'ü o
belgenin parçalarıyla dolduruyor; doğru belge dışarıda kalıyor. Talepler çoğunlukla açıklama
cümleleri (paraphrase); bunu gömme modeli zaten iyi yakalıyor.

## Karar
Hibrit arama eklenmez; kod ve migration 8 kaldırıldı (yayınlanmamıştı). Kalanlar: retrieval eval'inde
MRR, cevaplanabilir talebi olmayan sette (web seti) 0/0 çökmesinin düzeltmesi, ve "zayıf eşleşme"
kararının ilk isabetin değil en yüksek skorun üzerinden verilmesi (sıradan bağımsız, testli).

## Sonuçlar
- Kilitli setlerin sonucu görüldü: ADR 0003 gereği bu tasarım artık ağırlık veya parametre
  değiştirilerek "düzeltilmez"; bu, kilitli sette ayar yapmak olurdu. Yeni bir deneme ancak yeni bir
  fikirle ve önce yalnızca dev setinde, yeni dev talepleriyle ölçülerek yapılabilir.
- Olumsuz sonuç da sonuçtur: yol haritasındaki "Hybrid retrieval" adımı "denendi, reddedildi" olur.

## Değerlendirilen alternatifler
- **Anahtar kelime listesine daha düşük ağırlık:** kilitli sonuçlar görüldükten sonra ayar olurdu.
- **Yalnızca nadir terimler (ör. "AKTS") için anahtar kelime araması:** yeni bir tasarım; gerekirse
  ayrı ADR ve yeni dev talepleriyle.
