# 0019: Danışman üslubunda cevaplar ve iletişim bilgisi kontrolü

**Durum:** Kabul edildi (2026-11-29). ADR 0013'ü genişletir: resmî cevap (`reply`) ve genel bilgi
(`general_help`) ayrı kalır; değişen, ikisinin nasıl yazıldığıdır.

## Bağlam
Cevaplar doğruydu ama yardımcı olmuyordu. Eski örnekler: iki kez çekilen harçta kuralın resmî cümlesi
neredeyse aynen tekrarlandı (tr-003); kütüphane Wi-Fi sorununda tek cümle "talebiniz ilgili birime
iletildi" oldu (en-001); "yarın kayıt bitiyor" diyen öğrenciye öncelik sırası verilmedi (tr-001).
Ölçünce sorunun kelimesi kelimesine kopyalamaktan çok üslup ve biçim olduğu görüldü: 2026-11-28 dev
çalıştırmasında kaynak gösteren 58 cevabın kopyalama oranı medyanı %13'tü, yalnızca 6'sı yarıdan fazla
kopyaydı. Eksik olan adımlar, seçenekler, öncelik ve sıcak, doğrudan bir sesti.

## Karar
1. **Kişilik (prompt, `ai/answer.py`):** "BŞEÜ Öğrenci Asistanı": deneyimli, nazik bir öğrenci işleri
   danışmanı gibi konuşur. Yapay zekâ olduğunu gizlemez, personel gibi davranmaz ve yalnızca personelin
   yapabileceği şeyleri (onay, iade, not değişikliği) vaat etmez. İsim kasıtlı olarak nötrdür: bir insan
   adı, öğrenciye bir personelle konuştuğunu düşündürebilirdi.
2. **Biçim:** önce durumu anladığını gösteren kısa bir cümle; kural öğrencinin anlayacağı sözlerle
   açıklanır (birebir alıntı `evidence` alanına gider, grounding kontrolü onu ister); yapılacaklar
   numaralı adımlar olarak, son tarih varsa en acil adım önce; birden fazla yol varsa seçenekler.
   Kesin değerler (gün, tarih, ücret, not, sınır, bağlantı) kurallardaki gibi kalır. "İletildi" cümlesi
   yazılmaz: talebin nereye gittiğini sayfa kendisi gösterir, birim adı her zaman koddan gelir
   (`domain/offices.py`).
3. **Adımlar kodla satırlara bölünür (`steps_on_own_lines`):** model, istense de listeyi çoğu zaman tek
   satırda yazıyor. Yalnızca gerçek bir liste (1. ve 2. adım, cümle sonundan sonra) bölünür; "Madde 19."
   gibi sayılar dokunulmadan kalır. Sayfa artık satır sonlarını korur (`whitespace-pre-wrap`).
4. **İletişim bilgisi kontrolü (`domain/facts.py`, yeni neden `unverified_fact`):** cevapta veya genel
   bilgide geçen her bağlantı, e-posta adresi ve telefon numarası, bulunan kurallarda da geçmelidir.
   Geçmiyorsa cevap otomatik gönderilmez, ön bilgi ve genel bilgi de gösterilmez. Telefonlar rakamlarıyla,
   e-postalar tam adres olarak, bağlantılar `https://` ve `www.` olmadan karşılaştırılır.
   **Değişiklik (2026-12-24, güvenlik incelemesi):** önceden yalnızca on alan adı uzantısı bağlantı sayılıyordu;
   `https://ornek.xyz`, kısa bağlantılar ve IP adresleri kontrol edilmeden geçiyordu. Artık `://` ile veya
   bir yolla yazılan her adres ve daha uzun bir uzantı listesi sayılır, adresler bütün parçalarıyla
   karşılaştırılır. Uzantısı listede olmayan, `https://` ve yol içermeyen bir adres hâlâ yakalanmaz.
5. **Ölçüm:** pipeline eval'i kopyalama oranını (`evals/copying.py`: cevabın 6 kelimelik pencerelerinden
   kurallarda birebir geçenlerin payı) ve `unverified_fact` ile durdurulan talepleri raporlar. Güvenlik
   sayıları (güvensiz otomatik gönderim, kaynaksız alıntı, escalate edilen talepte yapay zekâ metni) sıfır
   kalmalıdır. "Daha yardımcı" kodla ölçülemez: eski ve yeni cevaplar yan yana okunup puanlanır.

## Sonuçlar
- Öğrenci, cevabı olmayan durumlarda da ne yapacağını bilir; resmî ve genel bilgi hâlâ ayrı etiketlidir.
- Daha serbest bir ses, uydurma için daha çok alan demektir. İletişim bilgisi kontrolü en zararlı
  uydurmaları (yanlış site, yanlış telefon) yakalar; **yanlış bir prosedürü** kelimelerle anlatan bir
  cevabı yakalayamaz. Bunun için cevapların okunması gerekir.
- Düz sayılar kontrol edilmez: asistan hesap yapar (ör. not ortalaması) ve hesaplanan sonuç hiçbir
  kuralda geçmez. Dahili numaralar ("dahili 1234") ve 444'lü numaralar da telefon kalıbına girmez.
- Cevaplar biraz uzar (en fazla yaklaşık 120 kelime); canlı sürede ölçülebilir bir fark beklenmez.

## Alternatifler
- Danışmanın, iletişim bilgisi kontrolü olmadan serbest yazması: yanlış bir telefon numarası öğrenciyi
  yanlış yere gönderir ve kod bunu yakalayabilir. Reddedildi.
- Cevaba birim adını modelin yazması: sınıflandırıcıyla paralel çalışan cevap adımının kategoriyi
  beklemesi gerekirdi (öğrenci iki model çağrısını sırayla bekler) ve birim adı yanlış olabilirdi. Sayfa
  birimi zaten koddan gösteriyor. Reddedildi.
- Kişiliğe bir insan adı vermek ("Ece"): daha sıcak, ama öğrencinin bir personelle konuştuğunu
  sanmasına yol açabilir. Reddedildi.
- Cevabı Markdown olarak gösterip bir Markdown kütüphanesi eklemek: düz metin ve satır sonları yeterli.
  Reddedildi.
