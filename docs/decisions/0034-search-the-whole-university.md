# 0034: Birimlerin siteleri, ana site ve ders kataloğu da aranır

**Durum:** Öneri (2026-12-30). Ölçümden sonra kabul edilir veya geri alınır. ADR 0024'ü genişletir.

## Bağlam
Canlı 312 numaralı talep bir dersi kimin verdiğini sordu; öğrenci hiç cevap almadı. Üç neden vardı:
1. Site yalnızca `covered` false iken aranıyordu. Zayıf eşleşmeli "kapsandı" cevabı gösterilmez, ama arama
   da yapılmıyordu; öğrenciye hiçbir şey kalmıyordu.
2. Yalnızca merkez birimin sitesi (Öğrenci İşleri, Bilgi İşlem, SKS) aranıyordu, bölüm siteleri asla.
3. Ders sorumluları bilecik.edu.tr'de değil, ders kataloğunda (ebs.bilecik.edu.tr) yazıyor.

İnceleme (2026-12-30): 181 birimin kendi sitesi ve başlık araması var, istek başına 0,2-0,7 sn. Katalogda
190 program var; `robots.txt` her programdan istekler arasında **10 saniye** bekleme istiyor (botlar
sunucuyu yormuş). `rehber` ve `ogrenci` siteleri otomatik okumayı tümüyle yasaklıyor.

## Karar
1. **Ne zaman:** belgeler soruyu kapsamıyorsa, eşleşme zayıfsa (`MIN_SCORE` altı) veya cevap adımı
   `look_up` diyorsa (belge yalnızca "takvimde ilan edilir" diyor, öğrenci ise tarihi soruyor).
2. **Nerede:** sorunun adını andığı birimin sitesi, sorumlu birimin sitesi ve ana site aynı anda. En fazla
   3 sayfa. Güncel sayfalar önce, geçmiş yıllar yalnızca boş kalan yere; başlığı en yakın olan önce.
3. **Ders soruları:** dersin katalog sayfası okunur (dersi veren, yarıyıl, içerik).
4. **Hangi birim, hangi ders:** sınıflandırıcı resmî Türkçe adı yazar (`unit`, `course`; ek model çağrısı
   yok). Kod adı iki listede arar (`data/university/`, `tools/build_university_index.py` ile yılda bir
   kurulur). Ad bilinmiyorsa veya birden çok birime uyuyorsa **hiçbiri** seçilmez: başka bir okulun
   programı, doğru görünen yanlış bir cevap olurdu.
5. **Katalogda bekleme süresine uyulur:** uygulama 10 saniyede en çok bir istek atar, okunan sayfa
   bellekte kalır. Sınır süreç başınadır; canlı uygulama tek süreçtir, ikincisi eklenirse ortak sınır gerekir. Öğrenci beklemez; sayfa o an okunamıyorsa dersin adını ve sayfanın adresini alır.
   Otomatik okumayı yasaklayan siteler hiç kullanılmaz.
6. **Dosya bağlantıları:** sayfadaki dosyaların (ders programı PDF'i) adresi metinde kalır.
7. **Güvenlik kuralları aynı (0024):** sayfa güvenilmez veridir, çitlenir, alıntı birebir aranır, sayfadan
   gelen cevap otomatik gönderilmez ve "personel kontrol etmedi" etiketi taşır. Acil ve escalate edilmiş
   taleplerde arama yok. Aranan kelimeler loglanmaz.
8. **Sayfa bir şey katmadıysa** sayfadan önce yazılmış tam cevap olduğu gibi kalır ve otomatik gönderilebilir.
9. **Akademik takvim belge oldu:** en çok sorulan tarihler (final, bütünleme, ders ekle/sil) kontrol
   edilmiş belgeden, otomatik cevaplanır. Her yıl yenilenmelidir.

## Ölçüm
Canlı zincirle tek tek denenen sorularda 312 numaralı talep dersi verenin adını, ders programı sorusu
dosyanın adresini, final sorusu tarihleri aldı. Bu bir ölçüm değildir. Bekleyenler: sınıflandırıcı eval'i
(istemi değişti), `SET=web` (artık 20 soru), genel, güvenlik ve `extra`.

## Sonuçlar
- Daha çok talepte ikinci bir cevap çağrısı yapılır: ücretsiz kotadan harcar, öğrenci 5-10 sn fazla bekler.
- Listeler ve takvim eskir: her yıl ağustos-eylülde yeniden kurulmalı.
- PDF'lerin içi okunmaz, yalnızca adresleri verilir.

## Alternatifler
- **Bütün siteyi tarayıp belge yapmak:** kontrol edilmemiş binlerce sayfa "resmî belge" gibi görünürdü. Reddedildi.
- **Google araması:** ücretsiz katmanda yok.
- **Her talepte her zaman aramak:** site ve model kotası boşa harcanırdı; `look_up` yalnızca eksik bilgiyi arar.
- **PDF okuyucu (pypdf):** metinli PDF'leri okuyabilir, ama ders programı tablolarında sütunlar karışıyor;
  yanlış saat vermek adres vermekten kötü. Şimdilik eklenmedi.
