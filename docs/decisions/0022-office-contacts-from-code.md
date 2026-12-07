# 0022: Birimin resmî iletişim bilgisi koddan gösterilir

**Durum:** Kabul edildi (2026-12-07).

## Bağlam
Yönlendirilen öğrenci "bir personel dönüş yapacak" mesajını görüyor, ama beklerken kimi arayabileceğini
bilmiyordu. Bilgi İşlem'in telefonunu ve e-postasını bilgi tabanına ekledik; dev setindeki BT
talepleriyle yapılan kısa denemede bölüm bazen getirildi (en-027), ama model onu cevap olarak
kullanmadı: bölüm "projektör için bu numarayı arayın" demediği için kullanmamak kurallarımıza göre
doğruydu. Kimi arayacağını bulmak modele ve aramaya bırakılmamalı.

## Karar
Her birimin resmî telefonu ve e-postası `domain/offices.py` içinde (`OFFICE_CONTACTS`), birimin kendi
iletişim sayfasından kopyalanarak tutulur ve sayfa kaynağı yanında yazılır. Öğrenciye dönen cevap
(`TicketOut.office_contact`) bunu taşır; yönlendirilen talep kartında birim adının altında tıklanabilir
telefon ve e-posta olarak gösterilir. Harçlar şubesi ve nöbetçi personel Öğrenci İşleri'ne bağlı
olduğu için onun bilgisini kullanır. İletişim sayfalarında telefonun yanında listelenen "Belgegeçer"
numaraları fakstır ve bilerek alınmadı; bir test bunları yasaklar.

## Sonuçlar
- Her yönlendirilen öğrenci, modelden bağımsız olarak doğru birimin resmî numarasını görür.
- Numaralar değişirse kodda güncellenmeleri gerekir (kontrol tarihi kodda yazılı: 2026-12-07).
- Model metnindeki bağlantı, e-posta ve telefon kontrolü (ADR 0019) değişmez: bu bilgiler model metni
  değil, koddan gelen veridir.

## Değerlendirilen alternatifler
- **Yalnızca bilgi tabanında tutmak:** arama ve modelin kararına bağlı; denemede kullanılmadı.
- **Numarayı model cevabına yazdırmak:** yanlış numara riski; ADR 0019 zaten doğrulanmamış numarayı
  engeller. Reddedildi.
