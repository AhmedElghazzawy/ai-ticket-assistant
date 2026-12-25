# 0023: Belirsiz taleplerde bir kez geri soru

**Durum:** Kabul edildi (2026-12-09).

## Bağlam
"help", "I have a problem", "obs calismiyor" gibi talepler sorunu anlatmıyor: hangi sistem, hangi
hata, ne denendi bilinmiyor. Bu taleplerde öğrenci yalnızca "bir personel yanıt verecek" ve genel bir
tavsiye görüyordu; model eksik bilgiyi genel bilgi metninin içinde soruyordu ama öğrencinin cevap
verebileceği bir yer yoktu.

## Karar
1. **Model (`ai/answer.py`, `Answer.follow_up`):** talep sorunu bilmek için fazla belirsizse bir veya
   iki kısa, somut soru yazar (hangi sistem/sayfa, ne denendi, tam hata mesajı); aksi halde boş bırakır.
   Şifre, doğrulama kodu, kimlik numarası gibi kişisel bilgi asla istenmez.
2. **Kural kodda (`domain/decision.py`, `can_add_details`):** soru yalnızca yönlendirilen bir talepte,
   bir kez gösterilir; escalate edilmiş ve acil taleplerde (ADR 0020), yerleştirilmiş kural
   (`ungrounded`) veya doğrulanmamış bağlantı/telefon (`unverified_fact`) olan taleplerde asla. Soru da
   öğrencinin gördüğü bir yapay zekâ metni olduğu için ADR 0019'un iletişim bilgisi kontrolüne girer.
   Personel cevap verdiyse veya talep otomatik gönderildiyse soru yoktur.
3. **Aynı talep:** öğrenci cevabını `POST /api/tickets/{id}/details` ile (gizli kodla) gönderir; asistan
   asıl mesaj ve cevap birlikte yeniden çalışır, sonuç aynı talebin satırını günceller. Asıl metin ve
   sorulan soru saklanır (personel ikisini yan yana görür), geçmişe `details_added` olayı yazılır
   (ADR 0017). Güncelleme tek bir SQL ifadesidir: aynı anda iki cevap gelirse yalnızca biri kazanır.
   Yeni bir talep gibi model çağrısı olduğu için aynı hız sınırı ve günlük kota uygulanır; kural model
   çağrısından önce kontrol edilir.
4. **Veritabanı:** migration 7 (`follow_up`, `details` sütunları, olay türü `details_added`).

## Sonuçlar
- Belirsiz bir talep artık gerçek bir cevaba dönüşebilir: dev denemesinde "obs calismiyor" soruyu
  aldı, gerçekçi bir cevaptan sonra kaynaklı cevapla otomatik gönderildi.
- Günlük kota (`daily_ticket_cap`) talepleri sayar, ek bilgi çalıştırmalarını saymaz: bir talep en
  fazla iki model çalıştırması demektir, en kötü durumda günlük çağrı sayısı ikiye katlanabilir.
  Ziyaretçi başına hız sınırı ek bilgi isteğine de uygulanır. Bilinçli bir sadelik tercihi.
- 2026-12-24 (güvenlik incelemesi): ikinci çalıştırma bir insanın işini geri alamaz. Personelin
  taşıdığı talep, seçilen ofiste kalır. Escalate edilmiş talep escalate kalır: ikinci sonuç aynı
  kontrollerden escalation ile yeniden geçer, yani asla otomatik gönderilmez; acil olduysa öğrenci
  yapay zekâ metni değil 112 satırını görür. Öğrencinin ek bilgisi reddedilmez. Güncelleme artık
  kilitli tek bir işlemdir (transaction).
- Bir tur sınırı sonsuz döngüyü ve kötüye kullanımı engeller; ikinci tur gerekirse personel devralır.
- Ölçüm: pipeline eval'i gösterilen soruları `asked_back` listesinde verir; sorular tek tek okunur.

## Değerlendirilen alternatifler
- **Sohbet gibi sınırsız tur:** daha esnek, ama döngü, maliyet ve kötüye kullanım riski. Reddedildi.
- **Soruyu yalnızca genel bilgi içinde bırakmak:** öğrenci cevap veremez, talep yine boş kalır.
- **Cevabı yeni bir talep olarak açmak:** personel aynı sorunu iki talepte görür, geçmiş bölünür.
