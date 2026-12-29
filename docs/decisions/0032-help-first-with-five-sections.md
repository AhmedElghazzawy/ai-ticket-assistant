# 0032: Önce yardım, sonra yönlendirme; cevap adımı beş bölüm okur

**Durum:** Öneri (2026-12-29). Yeni cevaplar eskilerden daha iyi ve en az onlar kadar güvenli ölçülürse kabul edilir.
ADR 0013'ün genel yardım metnini ve ADR 0004'teki "ilk 3 parça" sayısını değiştirir; karar kuralı aynı kalır.

## Bağlam
240 `extra` talebin (v1.2.0) 72'sinde öğrenci yalnızca genel tavsiye, 25'inde yalnızca yönlendirme gördü. Proje
sahibi asistanın önce kendisinin yardım etmesini, personele ancak gerektiğinde göndermesini istedi. Ücretsiz
katmanda model eğitimi (fine-tuning) yok; değiştirilebilen şeyler belgeler, arama ve istemdir.

## Karar
1. **Belgeler:** 11 yeni resmî konu (25 konu, 50 belge, 292 parça; `docs/knowledge_gaps.md`).
2. **İstem:** belge cevap vermiyorsa `general_help` öğrencinin okuduğu asıl metindir ve sayfada "Şimdi
   yapabilecekleriniz" başlığıyla görünür: ilk bakılacak yer, somut adımlar, süreyi koruma, personele verilecek bilgi.
   Üniversitenin işleyişi hakkında tahmin yazılmaz; bilinmeyen şey kontrol edilecek veya sorulacak bir şeye çevrilir.
3. **Arama:** cevap adımı 3 yerine 5 bölüm okur (`RULES_PER_TICKET`). Bağımsız iki etiketleyicinin aynı bölümü
   gösterdiği taleplerde doğru bölüm ilk 3'te dev'de 58/60, `extra`'da 118/127 (%93); ilk 5'te 59/60 ve 123/127 (%97).
4. **Alıntı kontrolü** tırnak işaretlerini yok sayar; sözcüklerin hepsi, kelime ve sayı içindeki kesme işaretleriyle birlikte, yine birebir aranır.

## Ölçümler (dev, kör karşılaştırma, eski cevap v1.2.0)
| Tur | Çift | Luna: eski / yeni / eşit | Sonnet: eski / yeni / eşit | Dayanaksız iddia, Luna eski → yeni | Sonnet eski → yeni |
|---|---|---|---|---|---|
| 1 (2026-12-28, ilk istem) | 74 | 31 / 30 / 13 | 20 / 32 / 22 | 9 → 15 | 4 → 9 |
| 2 (2026-12-29, düzeltilmiş istem, 3 bölüm) | 64 | 29 / 28 / 7 | 12 / 34 / 18 | 8 → 10 | 9 → 5 |

İki yargıcın aynı fikirde olduğu çiftlerde yeni 22, eski 9 kez daha iyi (1. turda 20 ve 17). Luna'ya göre toplamda fark
yok; bu yüzden canlıya alınmadı. Dev seti istemi düzeltmek için kullanıldı: asıl kanıt `extra` olacak.

## Alternatifler
- **İkinci bir yapay zekâ denetçisi:** 47 cevapta bilinen 4 yanlıştan 1'ini yakaladı, 1 iyi cevabı engelledi. Reddedildi.
- **Cevabı `gemini-helium`'a yazdırmak:** 2026-12-29'da günlük kotası bitmeden yalnızca 3 cevap verdi (12, 38 ve 48 sn;
  canlı sınır 25 sn). Kalitesi ölçülemedi. Reddedildi.
- **Belge olmadan doğrudan otomatik cevap:** resmî dayanağı olmayan cevap personelsiz gönderilmez. Reddedildi.
