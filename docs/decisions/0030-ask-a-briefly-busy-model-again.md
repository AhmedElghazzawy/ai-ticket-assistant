# 0030: Kısa süre meşgul olan modele yeniden sorulur

**Durum:** Kabul edildi (2026-12-28). ADR 0018'in "model başına tek deneme" kuralını değiştirir; hedge
(9 sn), süre sınırı (25 sn) ve model sırası (ADR 0021) aynı kalır.

## Bağlam
2026-12-28'de Google'ın üç modeli de yoğundu. Canlı siteye gönderilen 5 test sorusunun 4'ü cevapsız
kaldı (`assistant_down`): mesajlar kaydedildi ve nöbetçi personele gitti (ADR 0028), ama öğrenci yaklaşık
25 sn bekleyip cevap almadı. Aynı dakikalarda modellere tek tek soruldu: `gemini-4-hydrogen` 503,
`gemini-3.8-flash` 44 sn sonra 504, `gemini-3.5-flash-lite` 5 ve 11 sn'de doğru cevap verdi.

İlk tahmin yalnızca sıranın yanlış olduğuydu. Ölçüm bunu doğrulamadı: Flash-Lite öne alınınca da 4 sorudan
2'si cevapsız kaldı, çünkü o da ara sıra 1-3 sn içinde 503 veriyor ve zincir her modele yalnızca bir kez
soruyordu. Bir kısa "meşgul" cevabı, sürenin çoğu dururken sağlıklı modeli o talep için eliyordu.

## Karar
- **Geçici hatada yeniden sor:** 5xx (504 hariç) veya kopan bağlantıdan 2 sn sonra aynı modele yeniden
  sorulur, adım başına model başına en fazla 3 kez. Sıradaki model yine beklemeden başlar.
- **Yeniden sorulmaz:** kota bitti (429), model kaldırıldı (404), zaman aşımı (504, `ReadTimeout`: öğrencinin
  süresini zaten kullandı), bozuk cevap.
- **Takılan model hemen dinlenir:** 9 sn içinde cevap vermeyen model, kimse cevap vermese bile 2 dakika
  sona alınır. Önceden yalnızca yarışı kaybeden veya hata veren model dinleniyordu.
- **Cevap veren model dinlenmeyi bırakır:** bir hatadan sonra düzelen model sonraki talepte yine kendi
  sırasında sorulur.

## Sonuçlar
- Aynı dakikada, aynı 5 soruyla, yalnızca sınıflandırma adımı (2026-12-28, 16:15): eski davranış 2/5, yeni
  davranış 4/5, yeni davranış ve Flash-Lite önde 5/5 cevap. Örneklem çok küçük ve tek bir yoğun ana ait: yönü
  gösterir, oranı göstermez.
- Yoğun anda bir adım en fazla 9 çağrı yapabilir (3 model × 3). Sakin anda çağrı sayısı değişmez.
- Bütün modeller 25 sn boyunca meşgulse talep yine cevapsız kalır ve nöbetçi personele gider.
- İstem, eşik ve karar kuralı değişmedi; eval'ler zinciri kullanmaz, bu yüzden skorlar geçerlidir.
- **Açık soru:** Flash-Lite'ın öne alınması (ADR 0021'i değiştirir) proje sahibinin kararıdır.

## Alternatifler
- **Yalnızca sırayı değiştirmek:** tek başına yetmediği ölçüldü.
- **Süre sınırını uzatmak:** öğrenci daha uzun bekler, tek deneme sorunu kalır. Reddedildi.
- **İstemcinin kendi yeniden denemesi (`HttpRetryOptions`):** zincir hatayı geç görür ve sıradaki modele geç
  geçer. Reddedildi.
