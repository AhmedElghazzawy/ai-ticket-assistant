# 0033: Genel sorular personel beklemeden cevaplanır

**Durum:** Öneri (2026-12-30). ADR 0013 ve 0032'yi genişletir; 0002, 0016 ve 0020 değişmez.

## Bağlam
"Özyineleme nedir?", "şu cümleyi düzeltir misin?" gibi üniversiteyle ilgisi olmayan bir soruya asistan tek
nazik cümleyle cevap veriyor, neler yapabildiğini sayıyor ve talebi nöbetçi personele gönderiyordu. Öğrenci
cevap alamıyor, personelin kuyruğu da onların işi olmayan sorularla doluyordu. İstenen: belgelerde olmasa da
her soruya cevap verebilen, konuşması hoş bir asistan.

## Karar
1. **Cevap adımı yeni bir alan doldurur:** `general_question`. Yalnızca hiçbir birim, kural, kayıt, kişi,
   yer, ödeme veya sistem söz konusu değilse ve kimse risk altında görünmüyorsa doğrudur; emin değilse yanlış.
2. **Kapatma kararı koddadır** (`domain/decision.py`, neden kodu `general_question`). Hepsi gerekir:
   sınıflandırıcı `other` demiş, `escalate` ve acil değil; aramada eşiği (0,65) geçen belge yok; cevap adımı
   "genel" demiş; alıntı ve kaynak yok;
   bağlantı, e-posta veya telefon kontrolüne takılan bir şey yok; geri sorulan soru yok; okunacak bir cevap var.
   Birbirini görmeyen üç işaret aynı şeyi söylemelidir: iki model adımı ve arama. Bir şüphe varsa talep eskisi gibi personele gider.
3. **Resmî cevapla karışmaz:** `auto_send` yanlış kalır, kart yeşil "resmî belgelere dayanarak" yerine
   "Genel bilgi" etiketi ve hatalı olabileceği notunu taşır. "Bir uzmana gönder" düğmesi durur (ADR 0016).
4. **Kişilik genişler, sınırlar kalır:** ders anlatma, kod, yazı, kariyer, günlük yaşam ve sohbet; asistan
   "alanım dışında" demez. BŞEÜ hakkında kural dışı bilgi yazmaz, sınavda kopyaya yardım etmez, güncel
   bilgiyi (hava, kur, haber) göremediğini söyler. Kriz, tehdit ve çalınan hesap hep bir insana gider (0020).
5. **Site araması yapılmaz:** genel bir soruda üniversite sitesi aranmaz; ikinci model çağrısı boşa giderdi.

## Ölçüm
`make eval SUITE=general`: GPT-6 Luna'nın yazdığı 82 mesaj; 40'ı genel, 42'si (12'si kod
incelemesinden sonra eklendi) genel görünüp bir birime veya
insana ihtiyaç duyuyor. En önemli sayı `wrongly_closed`: 0 kalmalıdır. İlk çalıştırma (3.5 Flash-Lite) 50. mesajda
durdu; ölçülen 45 mesajda 26 genel sorunun 24'ü personelsiz cevaplandı, 19 öbür mesajın hiçbiri yanlış
kapatılmadı. Arama şartı bundan sonra eklendi: 40 genel sorunun en yüksek belge puanı 0,644'tür.
Eşik bu sorulara bakılarak seçilmedi, ama uygunluğu aynı sorularda görüldü.

## Sonuçlar
- Personel kuyruğuna yalnızca bir insanın işi olan talepler düşer.
- Genel cevaplar belgeyle kontrol edilemez; model yanılabilir. Bu yüzden etiket ve uzman düğmesi vardır.
- Yanlış kapatılan bir mesajı kimse okumaz. Üç işaretin anlaşma koşulu bunun içindir; 42 örnek küçüktür.
- Yeni veritabanı adımı yok: talep `auto_sent` durumunda saklanır, neden kodu türünü söyler.

## Alternatifler
- Her soruyu yine personele de göndermek: güvenli, ama bir insan "2+2" sorusunu okumak zorunda kalır. Reddedildi.
- Yalnızca `other` kategorisine bakmak: kayıp eşya, KYK ve Erasmus da `other`'dır. Reddedildi.
- Sınıflandırıcıya yeni bir kategori eklemek: ölçülmüş etiketlerin hepsi yeniden ölçülmeliydi. Reddedildi.
