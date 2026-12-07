# 0020: Acil olmayan escalate taleplerinde de kontrol edilmiş yardım

**Durum:** Kabul edildi (2026-12-05). ADR 0008 ve 0013'teki "escalate edilen talepte öğrenciye yapay
zekâ metni gösterilmez" kuralını daraltır: kural artık yalnızca **escalate edilmiş ve acil** taleplerde
geçerlidir.

## Bağlam
Son tam dev çalıştırmasında (2026-11-29, n=78) 24 öğrenci yalnızca "ilgili birime iletildi" mesajını
gördü. Bunların hepsi escalate edilmiş veya kapsam dışı taleplerdi. 12'sinde model doğru, kaynaklı ve
grounding kontrolünden geçen bir cevap yazmıştı; yine de gösterilmedi. Örnek: tr-003 (fazla ödenen
harcın iadesi) için iade dilekçesinin adımları hazırdı; en-002 (yanlış ön koşul engeli) için üç doğru
adım vardı. İade, geç ders bırakma, istisna gibi konularda kararı personel verir, ama resmî prosedürü
ve neyin hazırlanacağını öğrenmek öğrenciye hemen yardım eder.

Ayrıca belgeler soruyu kapsamadığında model genel bilgiyi sık sık boş bırakıyordu (kapsanmayan 32
talepten 12'si). Prompt, "kararı yalnızca personel verebilir" durumunu boş bırakma sebebi sayıyordu.

## Karar
1. **Karar kuralı (`domain/decision.py`, `SENSITIVE`):** escalate edilmiş **ve** acil bir talepte
   (kriz, taciz, ele geçirilmiş hesap) öğrenciye yapay zekâ metni gösterilmez: yalnızca birim, talep
   numarası ve acilse 112 düğmesi. Acil olmayan escalate taleplerinde ön bilgi ve genel bilgi, diğer
   bütün kontroller (kaynak, grounding, güçlü eşleşme, iletişim bilgisi) geçerse gösterilir. Talep yine
   otomatik gönderilmez ve birime gider; sayfa bunu söyler ("Talebiniz ayrıca ilgili birime iletildi",
   karar izinde "Bu konuda karar bir personele ait").
2. **Prompt (`ai/answer.py`):** personelin karar verdiği konularda cevap resmî prosedürü anlatır ve
   kararı personelin vereceğini söyler; kararın ne olacağını asla söylemez. Genel bilgi yalnızca resmî
   cevap her şeyi karşılıyorsa veya talep bir öğrenci konusu değilse boş kalır; aksi halde sonra ne
   olacağını, neyin hazırlanacağını (makbuz, tarih, belge, ekran görüntüsü) ve bu arada ne
   yapılabileceğini söyler.
3. **Ölçüm (`evals/pipeline.py`):** her satırda `sensitive` = etiketlerime göre escalate ve acil.
   `first_help_on_sensitive` ve `general_help_on_sensitive` boş kalmalıdır (eski `..._on_escalated`
   ölçütlerinin yerini alır). `escalated_helped` kaç escalate talebinin yardım aldığını gösterir.

## Sonuçlar
- Daha fazla öğrenci hemen işe yarar bir cevap alır; dev setinde 24 boş ekrandan yaklaşık 15'i bu
  kuraldan etkilenir (ölçüm: bir sonraki dev çalıştırması).
- **Risk:** kriz talebinin korunması artık sınıflandırıcının onu `urgent` olarak etiketlemesine
  bağlıdır. labels.md kriz, taciz ve ele geçirilmiş hesabı her zaman `urgent` sayar. Kayıtlı
  sınıflandırıcı çalıştırmalarında etiketlerime göre escalate+acil olan 7 dev talebinden, kullanılan
  "high" düşünme ayarıyla 3 çalıştırmada hiçbiri kaçmadı; "low" ayarla tr-009 iki çalıştırmada,
  tr-033 birinde `urgent` olarak etiketlenmedi. Örneklem küçüktür; bu yüzden `first_help_on_sensitive`
  ve `general_help_on_sensitive` her pipeline eval'inde boş kalmalıdır ve kilitli setlerde de kontrol
  edilir.
- Gösterilen metin yine yalnızca kontrol edilmiş kısımdır; yanlış bir prosedür kelimelerle yazılırsa
  hiçbir kod kontrolü onu yakalamaz (ADR 0019'daki bilinen zayıflık).

## Değerlendirilen alternatifler
- **Eski kural (escalate edilen hiçbir talepte metin yok):** en güvenli, ama hazır ve kontrol edilmiş
  cevaplar atılıyor. Reddedildi.
- **Bütün escalate taleplerinde yardım göstermek:** krizde ve tacizde kontrolsüz yapay zekâ metni.
  Reddedildi.
- **Acil olmayan escalate taleplerinde yalnızca birebir alıntıları (evidence) göstermek:** daha güvenli,
  ama öğrenci ne yapacağını değil yalnızca kural cümlesini görür. İleride ölçülebilir.
- **Kriz anahtar kelimeleri için kodla ek bir kontrol:** Türkçe ve İngilizce, dolaylı anlatımlarda
  kırılgan; sınıflandırıcının kaçırdığını yakalayacağı da ölçülmedi. Eval'de bir kaçırma görülürse
  yeniden değerlendirilir.
