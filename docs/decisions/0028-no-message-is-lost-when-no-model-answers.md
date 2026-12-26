# 0028: Hiçbir model cevap vermezse mesaj kaybolmaz, bir personele gider

**Durum:** Kabul edildi (2026-12-26). ADR 0018'in "hiçbiri cevap vermezse 503" kısmının yerini alır.

## Bağlam
Canlı siteyi bağımsız olarak deneyen bir ajan aynı soruyu iki kez sordu (şarj istasyonu; belgelerde
yok). İkisi de yaklaşık 25 saniye sonra 503 hatasıyla bitti ve hiçbir talep kaydedilmedi: öğrencinin
mesajını üniversitede kimse görmedi. Projenin sözü ise "ya kaynaklı cevap, ya doğru birim".

Aynı soru aynı sürümle yerelde iki kez denendi ve ikisinde de cevaplandı; yani sorunun kendisi sebep
değil. Denemede görülen: ilk model hemen reddetti (429, 503), ikinci model 9 saniye içinde cevap
vermedi, üçüncü model (Flash-Lite) sorulunca yaklaşık 5 saniyede cevapladı. İlk iki model de yavaş
kalırsa üçüncüye 25 saniyenin yalnızca 7'si kalır. Canlıdaki iki hatanın kesin sebebi bilinmiyor:
log yalnızca hata türünü yazıyordu, hangi modelin neden düştüğünü değil.

## Karar
- Yapay zekâ adımı hata verirse talep yine kaydedilir ve nöbetçi personele (`duty`) gider. Sebep kodu
  `assistant_down`; taslak, kaynak ve genel bilgi yoktur.
- Etiketler yer tutucudur: kategori `other`, öncelik `high`. Aciliyeti kimse bilmediği için talep
  kuyruğun sonuna atılmaz; personel "henüz kimse okumadı" uyarısını görür.
- Öğrenciye mesajının bir personele gittiği, tekrar göndermesine gerek olmadığı ve acil tehlikede
  112'yi araması gerektiği söylenir. "Nasıl karar verildi?" gösterilmez: hiçbir kontrol çalışmadı.
- Üniversite sayfalarıyla yazılan ikinci cevap (ADR 0024) bir ektir: o çağrı düşerse ilk cevap kalır.
- Her başarısız model denemesi loglanır: model, adım, süre, hata türü ve kodu; metin asla.

## Sonuçlar
- Kaybolan mesaj yalnızca veritabanı da çalışmıyorsa mümkündür; o zaman sayfa eskisi gibi hata verir.
- Böyle bir talep artık günlük sınıra ve ziyaretçi sınırına sayılır: kaydedildiği için tekrar
  göndermeye gerek yoktur ve kesinti sırasında veritabanı sınırsız dolamaz.
- Uzun bir kesintide nöbetçi personele etiketsiz talepler birikir. Bu, mesajı kaybetmekten iyidir.
- Ek bilgi (ADR 0023) gönderilirken model düşerse eskisi gibi hata döner: talep zaten kayıtlıdır.

## Değerlendirilen alternatifler
- **Talebi saklayıp modeli sonra tekrar denemek:** kuyruk ve arka plan işi ister; öğrenci sayfadan
  ayrılmış olabilir. Bu ölçekte bir personelin bakması daha basit ve daha güvenli.
- **Yalnızca hata metnine telefon numarası eklemek:** aynı gün yapıldı, ama mesajı yine kaybediyordu.
