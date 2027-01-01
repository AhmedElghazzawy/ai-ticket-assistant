# 0029: 400 yeni talep: birkaç yapay zekâ modeli yazdı ve etiketledi, 160'ı kilitli

**Durum:** Kabul edildi (2026-12-26). ADR 0003'ün kilit kuralı yeni set için de geçerlidir.

## Bağlam
Geliştirme seti 120 talepti; iki kilitli sette 40'ar talep vardı. İki sorun: güven aralıkları çok geniş
(0/11 kaçırılan yönlendirme, gerçekte %0–26 demektir) ve kilitli setler artık tamamen dokunulmamış
değil. Proje sahibi "çok daha fazla talep" istedi ve bunları ajanların yazmasını kararlaştırdı.

## Karar
- **Yazma:** beş ajan (2 Claude Sonnet 5.6, 2 Claude Opus 5.6, 1 GPT-6 Luna) 80'er talep yazdı: hesap ve BT,
  kayıt ve notlar, para ve diğer, kampüs yaşamı, zor ve hassas durumlar. Konular için webde öğrencilerin
  sorduğu sorulara bakıldı; metin kopyalanmadı ve gerçek kişi bilgisi yok.
- **İkinci etiket:** başka bir model, ilk etiketleri görmeden yalnızca kural kitabıyla hepsini yeniden
  etiketledi (karışık sıra, yansız numaralar).
- **Üçüncü etiket:** en az bir alanda ayrışan 202 talebe, o talebi ne yazmış ne etiketlemiş olan bir model
  karar verdi. İki cevabı "A" ve "B" olarak, rastgele sırada gördü.
- **Bölme:** sabit tohumlu rastgele seçim, yazara ve yönlendirme etiketine göre dengeli: 240 talep `extra`
  (geliştirme, ayar yapılabilir), 160 talep `final` (**kilitli**). Ekip lideri `final` metinlerini okumadı.
- Kim yazdı, kim etiketledi, hangi alan tartışmalıydı: `data/tickets/label_checks.jsonl`.

## İki bağımsız etiketin uyumu (400 talep)
| Alan | Aynı | Cohen kappa |
|---|---|---|
| Kategori | %94,8 | 0,94 |
| Yönlendirme (escalate) | %94,5 | 0,87 |
| Öncelik | %75,5 | 0,66 |
| Cevaplayan belge | %69,3 | 0,62 |

Kappa, şansa bağlı uyumu çıkarır: 1 tam uyum, 0 şans. Yani kategori ve yönlendirme kuralları açık;
öncelik ve "bu belge gerçekten cevaplıyor mu?" sorusu yoruma açık. Üçüncü model 202 talebin 96'sında
"başka türlü de karar verilebilirdi" dedi (`doubt`).

## Sonuçlar
- Bu, "etiket insan kararıdır" kuralından **bilinçli bir sapmadır**: bu 400 etiketi hiçbir insan kontrol
  etmedi. Yayınlanan her skor bunu söyler. Proje sahibine şüpheli `extra` etiketlerinin kısa listesi verildi.
- Modeller birbirine benzer: aynı yanlışı iki model de yapmış olabilir. Uyum, doğruluk demek değildir.
- Skorlar ayrıca yalnızca tartışmasız taleplerde de hesaplanabilir; fark, etiketlerin payını gösterir.
- `final` seti bir kez, kural kitabı veya prompt değişmeden önce ölçülür. Kural kitabındaki belirsizlikler
  (ajanlar yaklaşık on tane buldu) ancak ondan sonra düzeltilir: kural kitabı aynı zamanda prompt'tur.
- Kilitli setlerde terminal yalnızca sayı gösterir, hangi talep olduğunu göstermez.
- **Ölçüldü (2027-01-01, v1.2.1, tek çalıştırma):** sonuçlar README'de. Set artık kullanılmıştır; sonraki bir sürümün
  bağımsız ölçümü için yeni kilitli talepler gerekir.

## Değerlendirilen alternatifler
- **400 talebi tek modele yazdırıp etiketletmek:** daha ucuz, ama model kendi yanlışını onaylar.
- **Hepsini geliştirme setine eklemek:** daha büyük ama yine iyimser bir skor verirdi.
- **Gerçek öğrenci talepleri:** en iyi test olurdu; izin ve kişisel veri koruması gerektirir.
