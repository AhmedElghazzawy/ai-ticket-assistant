# Bilgi tabanı boşlukları (knowledge gaps)

Tarih: 2026-10-27. Kaynak: `eval/pipeline_results_dev.json` (yalnızca dev set, 80 ticket). Kilitli test
setlerine (`test_tickets.jsonl`, `realistic_tickets.jsonl`) bakılmadı.

## Neden bu belge
Dev setteki son pipeline eval'de 80 ticket'ın yalnızca 17'si otomatik cevaplandı. İnsana gitme
nedenlerinin en büyüğü `not_covered` oldu (56 ticket): model, getirilen (retrieved) belgelerde cevabı
bulamadı. Cevaplar tek tek okundu: model doğru davranmış, eksik olan bilgi tabanıydı (knowledge base).
Bilgi uydurmasına izin vermek yerine bilgi tabanı resmî BŞEÜ kaynaklarıyla büyütülür.

## Boşluklar ve resmî kaynakları
Escalation gerektirmeyen ve `not_covered` olan 39 dev ticket'tan, resmî bir kaynakta cevabı bulunanlar:

| Ticket | Eksik bilgi | Resmî kaynak | Eklenen yer |
|---|---|---|---|
| tr-021, en-023 | 2026-2027 katkı payı / öğrenim ücreti tutarları (yabancı uyruklu dahil) | Öğrenci İşleri duyurusu "Katkı Payı ve Öğrenim Ücretleri" (07.09.2026) ve ekleri | harc_ucretler |
| en-014 | Taksitle ödeme (yıllık tutar + güz taksiti) | aynı ücret tablosu | harc_ucretler |
| en-025 | Ödeme dekontu | Tahsilat Rehberi | harc_ucretler |
| tr-007 | Akademik izinde harç | ÖİDB SSS, Akademik İzin | harc_ucretler |
| en-019 | Diplomanın teslimi, mezuniyet tarihi | ÖİDB SSS, Mezuniyet İşlemleri | belgeler_hesaplar |
| en-040 | Transkript (e-Devlet, ıslak imzalı), diploma eki | 2025-2026 Oryantasyon Sunumu; ÖİDB SSS | belgeler_hesaplar |
| tr-011 | Danışmanın görevi ve onayı | Ön Lisans ve Lisans Eğitim-Öğretim Yönetmeliği Madde 6 | ders_kaydi |
| en-036 | Ön koşullu ders | Yönetmelik Madde 4 | ders_kaydi |
| tr-036 | Ders çakışması | Yönetmelik Madde 15 | ders_kaydi |
| en-021 | Öğretim dili | Yönetmelik Madde 14 | ders_kaydi |
| tr-006, en-028, tr-016 | UZEM girişi, teknik destek, şifre ve telefon doğrulama | UZEM Sıkça Sorulan Sorular | bilisim_hesaplar |
| en-009 | Kampüse ulaşım (otobüs hatları) | 2025-2026 Oryantasyon Sunumu | kampus_yasami |
| tr-010 | Engelli öğrencilere sınav düzenlemeleri | Engelli Öğrenciler Birim Koordinatörlüğü Yönergesi Madde 8 | engelli_ogrenciler (yeni) |
| tr-015 | Kütüphane salonlarının çalışma saatleri | Kütüphane, Çalışma Saatlerimiz | kampus_yasami |
| en-032 | Yemekhane saatleri | SKS, Beslenme Hizmetleri SSS | sks_hizmetleri (yeni) |
| tr-029 | Glutensiz / diyet yemek | SKS, Beslenme Hizmetleri SSS | sks_hizmetleri |
| tr-030 | Spor salonu ücreti ve saatleri | SKS, Spor Hizmetleri SSS, Tesisler, Fiyatlar | sks_hizmetleri |
| tr-019 | Konferans salonu talebi | SKS, Kültür Hizmetleri SSS ve Konferans Salonları | sks_hizmetleri |
| tr-038 | Mezun olunca öğrenci e-postası | Bilgi İşlem, E-posta Ayarları (Öğrenci) | bilisim_hesaplar |
| en-029 | E-posta kotası ve sınırları (olası neden) | Bilgi İşlem, E-posta Ayarları (Öğrenci) | bilisim_hesaplar |

## Resmî kaynağı bulunamayanlar (insana gitmeye devam eder)
Kayıp eşya, Office 365 lisansı, UZEM dosya boyutu sınırı, burs ödemesinin gecikmesi, hafta sonu
servis saatleri, İngilizce transkriptin hazırlanma süresi. Ayrıca bilgi tabanının hiçbir zaman cevaplayamayacağı
ticket'lar vardır: arıza bildirimi (yazıcı, projektör, Wi-Fi kopması), belirsiz ticket ("help",
"obs calismiyor") ve konu dışı sorular (hava durumu).

## Dürüst not
Eklenen bölümler dev setteki gerçek öğrenci sorularına bakılarak seçildi; bu yüzden dev setteki artış
biraz iyimser olacaktır. Asıl ölçü, kilitli setlerdeki son çalıştırmadır (yalnızca istendiğinde).
`expected_docs.jsonl` içindeki kilitli ticket'ların beklenen belgeleri bu adımda değiştirilmedi: yeni
bölümlerin kilitli ticket'ları cevaplayıp cevaplamadığı, son çalıştırmadan önce model çıktılarına
bakmadan ayrıca etiketlenmelidir.

## Güncelleme (2026-12-07)
Kaynak: 2026-12-07 dev pipeline eval'inde belgelerin kapsamadığı 32 talep (yalnızca dev set).
- **Eklendi:** Bilgi İşlem iletişim bilgileri ve Windows için eduroam güvenlik sertifikası
  (`bilisim_hesaplar`); 2026-2027 kısmi zamanlı çalışma başvuruları, saatlik ücret ve çalışma sınırları
  (`sks_hizmetleri`). Her cümle bilecik.edu.tr sayfasından okunarak alındı.
- **Koddan gösteriliyor (ADR 0022):** yönlendirilen her talepte birimin resmî telefonu ve e-postası.
  Telefon numarası bilgi tabanında dursa da model onu ancak soru "kimi arayayım" ise kullanır.
- **Resmî kaynağı hâlâ bulunamayanlar:** Office 365 lisansı, MATLAB ve diğer lisanslı yazılımlar, iki
  aşamalı doğrulama, oltalama (phishing) bildirimi, projektör ve yazıcı arızası için ayrı birim, burs ve
  kısmi zamanlı ücretin ödeme tarihi (yönergenin PDF'i bozuk yazı tipiyle kodlanmış; birebir alıntı
  yapılamadı), hafta sonu servis saatleri, kayıp eşya.
- **Bilerek dışarıda bırakıldı:** Bilgi İşlem'in "Uzaktan Yardım" sayfasındaki AnyDesk vb. araçlar:
  sayfa öğrencilere yönelik olduğunu söylemiyor ve öğrenciye uzaktan erişim programı kurdurmak bilinen
  bir dolandırıcılık kalıbı.

## Güncelleme (2026-12-13)
Kalan boşluklar birim sitelerinin kendi başlık aramasıyla yeniden denendi (model çağrısı yok): Bilgi
İşlem'de "office", "microsoft", "lisans", "matlab", "doğrulama", "oltalama" için 0 sonuç ("yazılım" yalnızca
birim duyuruları); SKS'de "servis", "ulaşım", "kayıp", "burs ödeme" için 0 sonuç. Bu boşluklar için hâlâ
resmî kaynak yok; talepler insana gitmeye devam eder.

## Güncelleme (2026-12-28)
Neden: 240 `extra` talebin 59'unda belgelerde cevap yoktu; 43'ünde öğrenci yalnızca genel tavsiye gördü.
Kilitli setlerin metnine bakılmadı; konular `extra` ve dev setlerinden ve üniversitenin SSS sayfalarından seçildi.
- **Yöntem:** iki ajan (Claude Sonnet 5.6: bilişim, kütüphane, kampüs; Gemini Neon: geçişler, değişim, yabancı
  uyruklular, askerlik, burs) resmî sayfaları okuyup 48 bölüm yazdı. Bir betik tırnak içindeki 90 cümleyi
  kaydedilen sayfalarla karşılaştırdı: hepsi birebir. Üçüncü bir model (GPT-6 Luna) tırnak dışındaki
  cümleleri denetledi: 5 bölümde eksik veya fazla geniş koşul buldu (en önemlisi: yüksek lisans ve doktorada
  askerlik ertelemesi kendiliğinden değildir), 5'i de resmî metne bakılarak düzeltildi. Hiçbir bölümü
  üniversiteden bir kişi onaylamadı.
- **Eklenen 11 konu (TR + EN):** `bilisim_destek`, `eduroam_baglanti`, `uzaktan_sinav_odev`, `kutuphane_erisim`,
  `kampus_destek`, `gecis_cap_yandal_ozel_ogrenci`, `degisim_programlari`, `uluslararasi_ogrenciler`,
  `ders_kaydi_sorunlari`, `askerlik_ve_ogrenci_kayitlari`, `burs_kredi_ve_sigorta`. Ayrıca `bilisim_hesaplar`
  (mezuniyetten sonra e-posta), `kampus_yasami` (dolmuş hatları) ve `engelli_ogrenciler` (kabul edilen raporlar)
  belgelerine birer bölüm.
- **Bilerek dışarıda bırakıldı:** Bilgi İşlem'in Android için "sertifikayı doğrulama" ayarı. Parolanın sahte bir
  ağa gitmesine yol açabilir; belge bunun yerine geteduroam uygulamasını önerir.
