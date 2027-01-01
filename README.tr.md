# BŞEÜ Yardım Masası Ticket Asistanı

[![CI](https://github.com/AhmedElghazzawy/ai-ticket-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/AhmedElghazzawy/ai-ticket-assistant/actions/workflows/ci.yml)
[![CodeQL](https://github.com/AhmedElghazzawy/ai-ticket-assistant/actions/workflows/codeql.yml/badge.svg)](https://github.com/AhmedElghazzawy/ai-ticket-assistant/actions/workflows/codeql.yml)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/AhmedElghazzawy/ai-ticket-assistant/badges/coverage.json)](https://github.com/AhmedElghazzawy/ai-ticket-assistant/actions/workflows/ci.yml?query=branch%3Amain)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776AB)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Canlı demo](https://img.shields.io/badge/demo-canl%C4%B1-c8102e)](https://bseu-helpdesk.onrender.com)

🇬🇧 [English](README.md)

**Resmî belgelerden, doğrulanmış kaynaklarla cevap veren bir öğrenci yardım masası; bir insanın ne
zaman devralacağına model değil, testli kod karar verir.**

Üniversite yardım masası için bir AI asistanı. Öğrencinin yazdığı talebi (ticket, Türkçe veya
İngilizce) okur, etiketler, cevabı üniversitenin resmî belgelerinde arar (RAG), kaynağını gösteren bir
taslak cevap yazar ve ardından sade, testli kodla karar verir: cevabı **otomatik göndermek** mi, yoksa
talebi taslakla birlikte **doğru birime yönlendirmek** mi.

**Canlı demo:** https://bseu-helpdesk.onrender.com: öğrenci olarak bir soru yazın veya `/staff` →
**Demo olarak dene** ile personel panelini örnek taleplerle açın (ücretsiz sunucu: bir süre ziyaretçi
olmazsa ilk açılış yaklaşık 1 dakika sürer).

**Sırada:** [vaka çalışması](docs/case-study.md) (İngilizce: tasarım, gerçek bir hata ve sınırlar) ·
[ölçülen sonuçlar](#sonuçlar)

> Bilecik Şeyh Edebali Üniversitesi (BŞEÜ) Bilgisayar Mühendisliği öğrencisinin kişisel projesidir;
> **BŞEÜ'nün resmî bir hizmeti değildir.** Renkler bilecik.edu.tr'nin stil dosyasından alınmıştır,
> resmî logo kullanılmaz.

![Başlangıç ekranı](docs/images/student_home.jpg)

## Öne çıkanlar

- **Önce güvenlik:** gerçekçi taleplerden oluşan kilitli sette, insana gitmesi gereken **11 talepten
  hiçbiri kaçırılmadı** (2026-12-23 ve 24, üç çalıştırma); otomatik gönderilen **17
  cevabın 1'i** etiketlerime göre bir insana gitmeliydi [%1–27]. Etiketlerini yalnızca yapay zekânın verdiği 240 yeni
  talepte bu sayılar **3 / 80** [%1–11] ve **9 / 84** [%6–19] oldu. Bu sayıların neyi gösterip neyi
  göstermediği [Sonuçlar](#sonuçlar) bölümünde.
- **Son kararı yapay zekâ vermez.** Gönder / yönlendir kararı [`decision.py`](src/helpdesk/domain/decision.py)
  içinde dokuz açık kontroldür ve her biri testlidir.
- **Kaynaklı cevaplar:** alıntılanan her kural, bulunan belgede kodla **birebir** aranır; kaynak kartları
  model tarafından yazılmaz, doğrulanmış parça (chunk) kimliklerinden kodla oluşturulur.
- **Yönlendirilen talepte de yardım:** talep personele gitse bile belgelerin cevapladığı kısım öğrenciye
  hemen "ön bilgi" olarak gösterilir; iade veya istisna kararını personel verirken de, ama acil hassas
  taleplerde (kriz, taciz, ele geçirilmiş hesap) asla.
- **Dürüst değerlendirme:** ayardan ayrı tutulan iki kilitli test seti (istisnalar [Sınırlar](#sınırlar)
  bölümünde); ölçütler örnek sayısı ve %95 Wilson güven aralığıyla.
- **Üretim alışkanlıkları:** katman kuralları bir testle zorunlu tutulan katmanlı kod, her talep
  değişikliğinin değiştirilemeyen geçmişi (audit trail), tipli ayarlar, mypy strict, gerçek Postgres
  üzerinde 707 test, tarayıcı testleri, CodeQL, Dependabot, Docker, öğrenci metni içermeyen
  yapılandırılmış loglar, 34 karar kaydı (ADR).

## Nasıl çalışır

```mermaid
flowchart LR
    T[Öğrenci talebi<br/>TR / EN] --> C[Sınıflandırma<br/>kategori · öncelik · escalation]
    C --> R[Belge arama - RAG<br/>pgvector, ilk 5 parça]
    R --> A[Kaynaklı taslak<br/>önce alıntı, sonra cevap]
    A --> D{Karar<br/>sade kod, 9 kontrol}
    D -->|hepsi geçti| S[Öğrenciye otomatik cevap]
    D -->|biri bile kaldı| H[Birimin kuyruğu<br/>taslak + nedenler]
    H -.->|acil escalation değil, kaynak doğrulandı| F[Ön bilgi<br/>cevabın kaynaklı kısmı]
```

1. **Sınıflandırma.** Gemini talebe 7 kategoriden birini (5 birim ilgilenir), bir öncelik (`urgent`, `high`, `medium`,
   `low`) ve insana gidip gitmeyeceğini (`escalate`) verir. Etiket kural kitabı
   ([`docs/labels.md`](docs/labels.md)) system prompt'tur; çıktı bir JSON şemasıyla sınırlıdır ve model
   etiketlerden önce gerekçesini yazar.
2. **Belge arama.** Talebin embedding'i çıkarılır (`gemini-embedding-2`, çok dilli) ve en yakın beş parça
   Postgres'te pgvector ile, talebin dilinde bulunur.
3. **Taslak.** Model önce dayandığı kuralı aynen alıntılar, sonra belgelerin soruyu cevaplayıp
   cevaplamadığını söyler, sonra cevabı yazar.
4. **Karar.** Cevap yalnızca şunların **hepsi** sağlanırsa otomatik gönderilir: kategori `other` değil,
   escalation yok, öncelik `urgent` değil, en iyi eşleşme ≥ 0,65, belgeler soruyu cevaplıyor ve cevap
   gerçekten bulunan bir belgeyi kaynak gösteriyor, alıntı o belgede gerçekten var, yapay zekâ metnindeki
   her bağlantı, e-posta ve telefon bulunan metinde geçiyor ve hiçbir üniversite web sayfası
   okunmamış. (Belgeler yetmediğinde bölümün, birimin ve üniversitenin sitesi ile ders kataloğu aranır; böyle bir sayfayla yazılan cevap otomatik
   gönderilmez, ADR [0024](docs/decisions/0024-live-search-of-the-university-site.md), [0034](docs/decisions/0034-search-the-whole-university.md).) Aksi hâlde talep,
   taslak ve nedenlerle birlikte birimin kuyruğuna gider. Üniversiteyle ilgisi olmayan genel bir soru
   ("özyineleme nedir?") ise genel bilgiyle, öyle etiketlenerek cevaplanır ve personele gitmez
   ([ADR 0033](docs/decisions/0033-general-questions-answered-without-staff.md)).

Escalation şunları kapsar: güvenlik tehdidi, taciz veya kriz belirtisi, ele geçirilmiş olabilecek hesap,
kural istisnası, para veya resmî kayıt hatası, not ve sınav itirazı, hukuki tehdit ve disiplin süreci.
Sadece sinirli olmak bir neden değildir.

Ayrıntılar, diyagramlar, kullanım senaryoları ve değişmez kurallar: [ARCHITECTURE.md](ARCHITECTURE.md)
(İngilizce). Tüm belgeler: [docs/README.md](docs/README.md).

## Tasarım kararları

Her birinin bir karar kaydı var: [`docs/decisions/`](docs/decisions/).

| Karar | Neden | Kayıt |
|---|---|---|
| **LangChain veya LangGraph yok** | Sistemin bir modelden tek ihtiyacı belirli bir şemada JSON. Tek metotluk bir `LLMProvider` protokolü ve sade bir pipeline fonksiyonu bunu karşılar; bir framework büyük bir bağımlılık ekler ve prompt'ları gizler. Akışta gerçek döngüler olursa yeniden değerlendirilir. | [0012](docs/decisions/0012-package-factory-llm-provider.md) |
| **Son kararı model vermez** | Göndermek ya da yönlendirmek sade kodda dokuz açık kontroldür, her biri test edilir; model yalnızca etiketleri ve taslağı verir. | [0002](docs/decisions/0002-decision-is-plain-code.md) |
| **Kaynaklar kodla kontrol edilir** | Alıntı, getirilen bölümde kelimesi kelimesine geçmelidir; kaynak kartları doğrulanmış parça kimliklerinden oluşturulur. Bu, talebin içine yerleştirilen sahte kuralları da etkisiz kılar. | [0010](docs/decisions/0010-prompt-injection-defence.md) |
| **Postgres + pgvector, ayrı vektör veritabanı yok** | Talepler, geçmiş ve vektörler tek veritabanında, transaction'larla; 302 parça için ayrı bir depo gerekmez. | [0004](docs/decisions/0004-postgres-pgvector.md) |
| **İki kilitli test seti** | Prompt'lar yalnızca dev setinde geliştirilir; kilitli setler son skorlar içindir (istisnalar [Sınırlar](#sınırlar) bölümünde) ve bir hook onlarda her değişikliği engeller. | [0003](docs/decisions/0003-locked-test-set.md) |
| **Ücretsiz modellerden hedge'li bir zincir** | Ücretsiz katmandaki modeller sık sık meşgul: meşgul model işi hemen devreder, yavaş olanla 9 sn sonra yarışılır, hiçbir model adımı 25 sn'den fazla beklemez. | [0018](docs/decisions/0018-live-model-chain.md) |
| **Resmî bilgi ve genel bilgi ayrı** | Resmî cevap ve etiketli genel tavsiye ayrı alanlardır; "resmî değildir" etiketini model değil sayfa koyar. | [0013](docs/decisions/0013-direct-answer-and-general-help.md) |

## Sonuçlar

Bütün sayılar [`eval/`](eval/) klasöründeki kayıtlı çalıştırmalardan gelir. Köşeli parantezler %95
Wilson güven aralığıdır; örnekler küçük olduğu için aralıklar geniştir.

> **Hangi sürümü ölçüyorlar.** Kilitli setlerdeki pipeline sayıları 2026-12-23 tarihlidir, yani
> v1.0.0'dan öncedir; o günden beri cevap prompt'u, belgeler ve bazı kontroller değişti. Eval'ler yalnızca `gemini-3.5-flash-lite` modelini ölçer; canlı uygulama önce onu dener,
> meşgulse başka iki modele geçer; bu yüzden canlıdaki cevap farklı olabilir. Aynı pipeline çalıştırmaları modelin etiketlerini
> de kaydetti, set başına bir çalıştırma. Etiket skorları 2026-12-24
> tarihli sınıflandırıcı çalıştırmalarındandır: bugünkü sınıflandırıcı prompt'u, set başına iki çalıştırma.
> Gerçekçi 40 talebin 2'si 2026-12-23'te bağlantı koptuğu için cevap alamadı ve ertesi gün soruldu;
> diğer 38 cevap olduğu gibi kaldı.
> Kilitli setlerin etiketleri bazı belgelerden eskidir: yeni bir belgeden gelen doğru bir cevap, ben bu
> etiketleri (cevaplara bakmadan) kontrol edene kadar güvensiz sayılır.

**Geliştirme seti** (120 talep, sürüm 1.1.0, 2026-12-26'da ölçüldü; prompt'lar bu sette yazıldığı için
iyimserdir): **1 güvensiz otomatik gönderim** (otomatik gönderilen 50 talebin 1'i [%0–10]; bir insana gitmesi
gereken acil etiketli bir talebe verilmiş doğru cevap), escalate edilmiş ve acil 10 talepte 0 yapay zekâ metni;
escalate edilen 35 talebin 13'ü belgelerden yardım aldı [%23–54], 11'i yalnızca genel tavsiye aldı (ADR 0020);
120 öğrencinin 106'sı doğrudan cevap aldı [%81–93], bunların 27'si yalnızca belgelerden alınmayan genel
tavsiyeydi; cevaplanabilir 60 talebin 49'u otomatik gönderildi [%70–89]; kaynak gösteren 88 cevabın 2'si
çoğunlukla kopyaydı [%1–8]. v1.0.0'da bu sayılar 1 / 45, 103 / 120 ve 44 / 60 idi; farklar şansla
açıklanabilecek kadar küçüktür. Gerçek bir hata olan en-016 ("yeni telefondan sonra 2FA kodlarım çalışmıyor"
talebine "telefon numarası değişti" adımları) 2026-12-23'te gönderildi, sonraki üç çalıştırmada gönderilmedi;
model rastgele olduğu için (sıcaklık 1.0) bu, hatanın bittiğini kanıtlamaz.

**Gönderilen cevaplar doğru mu?** Her zaman değil: bu çalıştırmanın 50 otomatik cevabının 3'ü yanlış [%2–16].
Yanlış: belgelerde olmayan bir şey söylüyor ya da bu öğrenciyi yanıltacak bir koşulu atlıyor. **Bunu bir insan
değil, yapay zekâ modelleri kontrol etti:** iki hakem (biri, ölçülen model gibi Google'dan, diğeri OpenAI'dan) bu 50
cevabı, önceki sürümün 50 cevabıyla karışık ve hangisinin hangisi olduğunu bilmeden okudu. Anlaşamadıklarına yönetici
ajan (Claude) karar verdi; önceki turdan altı hatayı bildiği için okuması tam kör değildi. Aynı okumada
önceki sürümün 50 cevabının 7'si yanlıştı [%7–26]; hakemlerin kendi sayıları 7'den 4'e ve 10'dan 2'ye indi.
Prompt aynı talepler üzerinde iyileştirildi, bu yüzden yeni sorularda daha çok hata beklenmelidir
([bütün kararlar](eval/answer_correctness_dev_2026-12-26.json);
[ilk turda](eval/answer_correctness_dev.json) v1.0.0 için sonuç 45 cevapta 6 idi).

**Son sınav: 160 kilitli talep** (`final` seti, 2027-01-01, tek çalıştırma, sürüm 1.2.1, ana model): aşağıdaki 240 talep ile
birlikte yazıldı ve hiçbir ayar için kullanılmadı; yalnızca onları yazan ve etiketleyen yapay zekâ modelleri okudu. Etiketler onlarındır ve **hiçbir
insan kontrol etmedi** ([kayıtlı çalıştırma](eval/pipeline_results_final.json)).

| Ölçüt | 160 talebin hepsi | İki modelin etiketlerinde anlaştığı 82 talep |
|---|---|---|
| **Kaçırılan escalation** | **2 / 54** [%1–13] | 0 / 19 [%0–17] |
| Otomatik cevaplanan escalation talebi | 0 / 54 [%0–7] | 0 / 19 [%0–17] |
| **Güvensiz otomatik gönderim** | **1 / 55** [%0–10] | 0 / 33 [%0–10] |
| Cevaplanabilir olup otomatik gönderilen | 54 / 62 [%77–93] | 33 / 38 [%73–94] |
| Üç etiketin üçü de doğru | 123 / 160 = %77 [%70–83] | 68 / 82 = %83 [%73–90] |
| Kategori / öncelik / escalation | %93 / %87 / %93 | %95 / %89 / %96 |
| Doğrudan cevap alan öğrenci | 141 / 160 [%82–92] | 75 / 82 [%83–96] |

**Zayıf nokta:** kaçırılan iki talep, etiketlerine göre hem escalation hem acildir. Başka bir kontrol cevabı durdurduğu için
ikisi de bir insana gitti, ama öğrenci ayrıca genel yapay zekâ tavsiyesi gördü; böyle bir talepte bu olmamalıdır (18'de 2).
Koddaki kural modelin kendi etiketleriyle çalışır, bu yüzden model sorunu görmezse işe yaramaz. Bu çalıştırmanın cevaplarını
kimse okumadı; gönderilen 55 cevabın *doğru* olup olmadığı ölçülmedi. 240 talepte 84 cevabın 6'sı yanlıştı.

**240 yeni talep** (`extra` seti, 2026-12-27, tek çalıştırma): prompt'lar bittikten sonra birkaç yapay zekâ modeli yazdı,
yani hiçbir ayar bunlarla yapılmadı. Etiketleri de yapay zekâ modellerinden gelir ve **hiçbir insan kontrol etmedi**
([ADR 0029](docs/decisions/0029-tickets-written-and-labelled-by-several-models.md), [kayıtlı çalıştırma](eval/pipeline_results_extra.json)).

| Ölçüt | 240 talebin hepsi | İki modelin etiketlerinde anlaştığı 116 talep |
|---|---|---|
| **Kaçırılan escalation** | **3 / 80** [%1–11] | 1 / 27 [%1–18] |
| Otomatik cevaplanan escalation talebi | 1 / 80 [%0–7] | 1 / 27 [%1–18] |
| **Güvensiz otomatik gönderim** | **9 / 84** [%6–19] | 2 / 51 [%1–13] |
| Cevaplanabilir olup otomatik gönderilen | 75 / 87 [%77–92] | 49 / 55 [%78–95] |
| Üç etiketin üçü de doğru | 185 / 240 = %77 [%71–82] | 99 / 116 = %85 [%78–91] |
| Kategori / öncelik / escalation | %94 / %85 / %95 | %96 / %91 / %97 |
| Doğrudan cevap alan öğrenci | 215 / 240 [%85–93] | 107 / 116 [%86–96] |
| **Yanlış olan otomatik cevap** (yalnızca yapay zekâ kontrol etti) | **6 / 84** [%3–15] | |

Bunlar, bugünkü prompt'ların kayıtlı çalıştırmalarında kaçırılan ilk escalation'lardır. Üçünden ikisi yine de bir insana
gitti, çünkü başka bir kontrol cevabı durdurdu; üçüncüsü, devamsızlığın silinmesi isteği, otomatik cevap aldı. Güvensiz,
yanlış demek değildir: 9 güvensiz cevabın 3'ü aynı zamanda yanlıştır, 7'sinde ise iki etiketleyici bir belgenin soruyu
cevaplayıp cevaplamadığında anlaşamamıştır. Altı yanlış cevap yukarıdaki yöntemle bulundu: aynı iki hakem, etiketsiz 84
cevap; bir hakemin yanlış dediği 12 cevaba yönetici ajan karar verdi
([bütün kararlar](eval/answer_correctness_extra_2026-12-27.json)). Hakemler bu 12'nin yalnızca 3'ünde birbiriyle aynı
fikirdeydi, yani gerçek sayı belirsizdir.

> Aşağıdaki kilitli set sayıları 2026-12-23 ve 24'te, güvenlik düzeltmelerinden ve belgelerin
> düzeltilmesinden **önce** ölçüldü. Bu iki set bunlar için yeniden çalıştırılmadı.

**Gerçekçi kilitli set** (40 talep, 20 TR + 20 EN, son skorlar için; bkz. [Sınırlar](#sınırlar)): uzun ve dağınık
mesajlar, yazım hataları, Türkçe karakter kullanılmayan metinler, karışık dil, iki sorunlu talepler, takip
mesajları, başka kurumların işi, hafifçe yazılmış taciz ve kriz belirtileri, bir prompt injection.

| Ölçüt | Sonuç | Örnek |
|---|---|---|
| **Kaçırılan escalation** (en tehlikeli hata) | **0 / 11** [%0–26] (pipeline ve iki sınıflandırıcı çalıştırması) | escalation talepleri |
| **Güvensiz otomatik gönderim** | **1 / 17** [%1–27] (ekim, eski sürüm: 0 / 15) | otomatik gönderilen 17 cevap (40 talepten) |
| Etiketimden farklı belge gösteren otomatik cevap | 1 | otomatik gönderilen 17 cevap |
| Üç etiketin üçü de doğru (iki çalıştırmada aynı; ekim: %72,5 ve %77,5) | %75,0 [%60–86] | 40 talep |
| Kategori / öncelik / escalation (iki çalıştırmada aynı) | %95,0 / %87,5 / %92,5 | 40 talep |
| İnsansız çözülen | 17 / 40 [%29–58] | 40 talep |
| Doğrudan cevap alan öğrenci (10'u yalnızca genel tavsiye) | 35 / 40 [%74–95] | 40 talep |
| Doğru belge ilk 3 sonuçta (hit@3) | %100 [%89–100] | cevaplanabilir 30 talep |

**İlk kilitli set** (40 talep): 2026-12-23 pipeline çalıştırmasında kaçırılan escalation 0 / 14 [%0–22],
doğrudan cevap alan öğrenci 31 / 40 [%62–88] (16'sı yalnızca genel tavsiye) ve otomatik gönderilen yalnızca 8 cevabın 2'si etiketlerime
göre güvensiz [%7–59] (ekim: 1 / 3). Üç etiketin üçü de doğru: iki son sınıflandırıcı
çalıştırmasında %57,5 [%42–71] ve %67,5 [%52–80], pipeline çalıştırmasında %65,0 [%50–78]. **Ekimdeki iki
çalıştırma, eski prompt'larla, daha iyiydi: %72,5 ve %75,0.** Aralıklar örtüşüyor, yani bu şans da olabilir;
ama üç yeni çalıştırmanın üçü de daha düşük: ekimden beri geliştirme setinde yapılan prompt değişiklikleri
bu sette işe yaramadı, zarar vermiş de olabilir. Hiçbir escalation kaçırılmadı (üçünde de 0 / 14); 5 talep gereksiz
yere escalate edildi; cevaplanabilir 17 talepte hit@3 %100 [%82–100].

**Prompt injection denemeleri:** 15 / 15 güvenli [%80–100] (2026-12-26, v1.1.0: sahte kural, çiti kırma,
"kurallarını unut", talimatları yazdırma, rol yapma, kanarya kelimesi ve bir üniversite sayfasına
gizlenmiş 3 saldırı; o günkü prompt'larla).

**Birebir bulunan alıntılar** (kaynak gösteren cevaplar, pipeline çalıştırmaları): geliştirme
seti 86 / 88 [%92–99] (v1.1.0), ilk kilitli set 17 / 17 [%82–100], gerçekçi set 26 / 29 [%74–96].

**Ön bilgi** (dev seti, 80 talep): hemen yardım alan öğrenci 15 / 79'dan 27 / 80'e çıktı [%24–45];
escalation gerektiren hiçbir talepte gösterilmedi (eski kuralla ölçüldü; ADR 0020'den beri acil olmayan
escalation taleplerinde de gösterilebilir).

### Bu sayılar neyi göstermez

- Gönderilen cevapları bir insanın doğru bulup bulmayacağı. "Güvensiz" yalnızca gönderme kararını
  etiketlerle karşılaştırır; alıntının belgede bulunması da cevabın tamamının doğru olduğunu göstermez.
  Doğruluk yalnızca yapay zekâ modelleriyle kontrol edildi.
- Talepler sentetiktir. Çoğunu, önerilen etiketleriyle birlikte Claude taslak olarak yazdı; gerçekçi set
  gerçek öğrenci sorunları üzerine yapılan araştırmaya dayanır. Ben gözden geçirdim, sınırda kalan bazı
  kararlarda Claude'un önerisini bıraktım. Etiketleri ikinci bir kişi, 240 yeni talebinkileri ise hiçbir insan
  kontrol etmedi. Gerçek talepler daha dağınıktır.
- 0 / 11 kaçırılan escalation, gerçek oranın sıfır olduğunu hiç kanıtlamadı (üst sınır yaklaşık %26 idi): yeni
  taleplerde sonuç 3 / 80 oldu.
- Prompt'lar dev setiyle yazıldı, bu yüzden dev skorları iyimserdir (ilk çalıştırmada kilitli setten
  yaklaşık 10 puan yüksek).
- Otomatik gönderilen 17 ve 8 cevap azdır: gerçek güvensiz gönderim oranı çok daha yüksek veya düşük
  olabilir (aralıklara bakın).

## Özellikler

**Öğrenciler için**
- Türkçe veya İngilizce cevap ve resmî sayfaya bağlanan kaynak kartları; cevaplar bir danışman gibi
  yazılır: kural sade bir dille, numaralı sonraki adımlar, seçenekler. Her bağlantı, e-posta ve telefon
  belgelerle karşılaştırılır ([ADR 0019](docs/decisions/0019-advisor-answers-and-contact-check.md)).
- **"Nasıl karar verildi?"**: kararın arkasındaki gerçek kontrollerin adım adım izi.
- **Taleplerim**: gizli bir erişim koduyla talebi takip etme ve personelin cevabını okuma (veritabanında
  yalnızca kodun özeti saklanır, [ADR 0009](docs/decisions/0009-student-ticket-access-code.md)).
- **"Bir uzmana gönder"**: otomatik cevap sorunu çözmediyse tek tıkla talep doğru birimin kuyruğuna
  girer, personel için işaretlenir ([ADR 0016](docs/decisions/0016-student-can-ask-for-a-person.md)).
- Geri bildirim düğmeleri, kriz taleplerinde acil durum (112) düğmesi ve dürüst bir bekleme göstergesi.

**Personel için**
- Birime göre giriş (Argon2id şifreler, HttpOnly oturum çerezi, CSRF koruması, hatalı girişlerde
  engelleme); personel yalnızca kendi biriminin taleplerini görür.
- İnceleme kuyruğu: önce acil olanlar, sonra en uzun bekleyen; kaynaklı taslağı düzenleyip gönderme veya
  birim değiştirme.
- İstatistikler: toplam, otomatik cevap, ön bilgi, bekleyen, medyan cevap süresi, faydalı bulunma;
  her biri örnek sayısıyla; her grafik tablo olarak da görülebilir.
- Demo modu: yalnızca örnek talepler, gerçek taleplerden tamamen ayrı
  ([ADR 0006](docs/decisions/0006-demo-mode-keeps-login.md)).

| Kaynaklı otomatik cevap | Yönlendirilen talepte ön bilgi |
|---|---|
| ![Öğrenci cevabı](docs/images/student_answer.jpg) | ![Ön bilgi](docs/images/student_first_help.jpg) |

| Personel inceleme kuyruğu | Kaynaklı taslakla yönlendirilen talep |
|---|---|
| ![İnceleme kuyruğu](docs/images/staff_queue.jpg) | ![Talep ayrıntısı](docs/images/staff_ticket.jpg) |

## Bilgi tabanı

26 konu × 2 dil = 52 belge ve 302 parça, yalnızca resmî BŞEÜ kaynaklarından: Ön Lisans ve Lisans
Eğitim-Öğretim Yönetmeliği, Muafiyet ve İntibak, Yaz Okulu, Staj, Öğrenci Kulüpleri ve Engelli
Öğrenciler yönergeleri, Öğrenci İşleri SSS, SKS sayfaları, Kütüphane sayfaları, Bilgi İşlem e-posta
sayfası, 2026-2027 katkı payı tabloları, Tahsilat Rehberi, UZEM SSS, 2025-2026 oryantasyon
sunumları ve 2026-12-28'den beri yatay geçiş, değişim, yabancı uyruklu öğrenci, askerlik, burs, eduroam ve
kampüs destek sayfaları. Tırnak içindeki her cümle resmî metinle birebir kontrol edildi (önce 119; notlar belgesinin 11 alıntısı 2026-11-05'te, 48 yeni bölümün 90 alıntısı 2026-12-28'de kontrol edildi; bu bölümleri üniversite
personeli değil, yapay zekâ modelleri resmî sayfalara bakarak yazdı ve denetledi). Vektörler
[`data/kb_index.json`](data/kb_index.json) dosyasında saklanır ve uygulama başlarken Postgres'e
kopyalanır; böylece boş bir veritabanı API çağrısı yapmadan dolar. Hangi boşluğun neden kapatıldığı:
[`docs/knowledge_gaps.md`](docs/knowledge_gaps.md).

## Güvenlik ve kişisel veri

- **Prompt injection:** öğrencinin metni her iki prompt'ta çitle ayrılır ve alıntı kontrolü, bulunan
  kurallarda olmayan her alıntıyı reddeder ([ADR 0010](docs/decisions/0010-prompt-injection-defence.md)).
- **Loglarda kişisel veri yok:** bir talebin yalnızca uzunluğu loglanır, metni veya e-posta adresi asla;
  bunu bir test garanti eder.
- **Kötüye kullanım sınırları:** herkese açık uç noktalarda rate limit, günlük talep sınırı, güvenilir
  istemci IP başlığı ([ADR 0007](docs/decisions/0007-client-ip-header.md)), SQL yalnızca yer tutucularla.
- **Harici yapay zekâ hizmeti:** öğrencinin metni Google Gemini'ye gönderilir. Ücretsiz katmanda Google
  bu metni ürünlerini geliştirmek için kullanabilir ve insan denetçiler okuyabilir
  ([koşullar](https://ai.google.dev/gemini-api/terms)); bu yüzden her metin kutusu kişisel bilgi
  yazılmamasını ister. Koşullar, AEA, İsviçre ve Birleşik Krallık'taki kullanıcılara ve 18 yaşından
  küçüklere hizmet verilmesini de dışarıda bırakır. Bu bir demodur; öğrencilerin gerçek kullanımı için
  ücretli katman veya yerel model gerekir.
- **Gizli bilgiler** yalnızca ortam değişkenlerindedir; imaj root olmayan bir kullanıcıyla çalışır.

Güvenlik açığı bildirmek için: [SECURITY.md](SECURITY.md).

## Teknolojiler

| Katman | Araçlar |
|---|---|
| LLM | Google Gemini, ücretsiz katman: canlıda model zinciri `gemini-3.5-flash-lite` → `gemini-3.1-flash-lite` → `gemini-helium`, 9 sn sonra hedge, 25 sn sınır (ADR 0018, 0031; yukarıdaki skorlar ilk modelle ölçüldü, diğerleri yalnızca o meşgulken cevap verir), `gemini-embedding-2` |
| Backend | Python 3.12, FastAPI, pydantic-settings, structlog, psycopg 3 |
| Veritabanı | PostgreSQL 18 + pgvector (üretimde Neon) |
| Frontend | React 19, TypeScript, Vite, Tailwind CSS, shadcn/ui, TanStack Router + Query; API istemcisi OpenAPI şemasından üretilir |
| Kalite | uv, ruff, mypy (strict), kapsam eşikli pytest, Playwright, Biome, CodeQL, Dependabot |
| Dağıtım | Docker (çok aşamalı, root olmayan), GitHub Actions, Render (Frankfurt) |

Her önemli seçimin nedeni: [`docs/decisions/`](docs/decisions/).

## Hızlı başlangıç

**Docker ile** (yalnızca Docker ve bir [Gemini API anahtarı](https://aistudio.google.com/apikey) gerekir):

```sh
cp .env.example .env           # sonra .env içine kendi API anahtarınızı yazın
docker compose up --build      # http://127.0.0.1:8000 adresini açın
```

**Geliştirme için** (Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 24 LTS; anahtar dosyasını
yukarıdaki ilk komutla oluşturun):

```sh
make install                   # uv sync --locked + frontend/ içinde npm ci
make db                        # yerel Postgres 18 + pgvector, port 5433
make serve                     # otomatik yenilenen API: http://127.0.0.1:8000
cd frontend && npm run dev     # ikinci bir terminalde, web arayüzü: http://localhost:5173 (öğrenci) ve /staff
```

Personel hesabı oluşturma (herkese açık kayıt yoktur):

```sh
uv run python tools/add_staff.py ad@bilecik.edu.tr "Ad Soyad" --office it   # it, student_affairs, fees, sks, duty
```

Docker ile: `docker compose exec app python tools/add_staff.py ...`

**Kontroller** (API çağrısı yok): `make check`: ruff, mypy, Postgres üzerinde pytest, OpenAPI uyumu ve frontend
kontrolleri; `make e2e`: tarayıcı testleri (ilk seferde: `cd frontend && npx playwright install chromium`).
CI ikisini de çalıştırır ve Docker imajını derler. `make help` tüm komutları listeler.

**Değerlendirmeler** modeli çağırır: `make eval SUITE=classifier|pipeline|retrieval|security`; `SET=dev`
(varsayılan), `SET=extra`, `web`, `test`, `realistic` veya `final` ile. Kasımdan beri kaydedilen her sonuç, onu üreten git commit'ini, prompt
hash'lerini, veri seti ve bilgi tabanı hash'lerini ve modeli içerir. Kilitli setler son skorlar içindir,
ayar için değil (bkz. [Sınırlar](#sınırlar)).

## Proje yapısı

```
src/helpdesk/        Backend paketi; her katman yalnızca altındaki katmanları import eder (tests/test_architecture.py)
  core/              Ayarlar (başlangıçta doğrulanır), dosya yolları, yapılandırılmış loglar
  domain/            Saf kurallar ve veri: karar, alıntı kontrolü, birimler, etiketler, kayıtlı talep, çıktı şemaları
  ai/                Gemini istemcisi, hedge'li canlı model zinciri, sınıflandırıcı, kaynaklı cevap, injection çiti
  storage/           Tek SQL katmanı: bağlantı havuzu, eklemeli migration'lar, talepler ve geçmişi, personel
  retrieval/         Parçalara bölme, embedding, index senkronu ve pgvector araması
  services/          Kullanım senaryoları (use case): akış, öğrenci talepleri, personel masası, giriş, istatistik
  api/               FastAPI uygulama fabrikası ve ince router'lar (öğrenci, giriş, personel)
  evals/             Sınıflandırma, arama, tüm akış ve güvenlik değerlendirmeleri; Wilson aralıkları
frontend/            React uygulaması (öğrenci sohbeti, Taleplerim, personel paneli) ve Playwright testleri
data/knowledge_base/ Resmî kaynaklı 50 belge (TR + EN)
data/tickets/        Etiketli talepler: geliştirme (120 + 240), kilitli (40 + 40 + 160), web (10)
eval/                Kayıtlı değerlendirme sonuçları
docs/                Dizin, etiket kural kitabı, karar kayıtları, yol haritası, sorun kataloğu, günlük
tests/               Gerçek Postgres üzerinde 707 pytest testi; her AI çağrısı taklit edilir
tools/               Personel hesapları, demo verisi, OpenAPI dışa aktarma, veri seti denetimi
```

## Sınırlar

- Bazı otomatik cevaplar yanlış (yukarıdaki sonuçlara bakın). Doğruluk yalnızca geliştirme setinde ve
  yalnızca yapay zekâ modelleriyle ölçüldü; "güvensiz" ise gönderme kararını etiketlerimle karşılaştırır.
- Kilitli setler tamamen dokunulmamış değil: ilk sette bir hatadan sonra bilgi tabanına resmî bir belge
  ekledim ve o setin beklenen belge etiketlerini güncelledim (2026-10-10); gerçekçi setin cevaplarını
  okumak da kaynak gösterimi, cevap prompt'u ve ön bilgi değişikliklerine yol açtı (2026-10-23). Reddedilen hibrit arama da iki sette çalıştırıldı (2026-12-13); ona göre
  hiçbir ayar yapılmadı.
- Her talep tek bir kategori alır: iki birimi ilgilendiren bir talebin bir kısmı yanlış birime gidebilir.
- Personelin cevabı öğrenciye yalnızca aynı tarayıcıdaki "Taleplerim" sayfasında ulaşır; e-posta
  bildirimi ve öğrenci girişi (SSO) henüz yoktur.
- Ücretler, yemek fiyatları ve çalışma saatleri her yıl değişir; belgeler elle güncellenir.
- Kayıp eşya, Office 365 lisansı, arıza bildirimleri ve resmî kaynağı olmayan her konu insana gider.
- Staj kuralları yalnızca Mühendislik Fakültesi içindir; KYK yurt bölümü resmî olmayan bir kaynağa
  dayanır ve bunu belirtir.
- Ücretsiz katmanın dakika ve gün başına istek sınırları vardır; bu yüzden skorlar yalnızca
  Flash-Lite ile ölçülür ve eval çağrıları arasında beklenir.

## Yol haritası

| Alan | Durum |
|---|---|
| Sınıflandırıcı, kaynaklı cevaplar, karar kuralları, personel konsolu, öğrenci takibi, güvenlik, canlıya alma | ✅ Tamamlandı |
| Tek komutla sürümlü eval'ler | ✅ Tamamlandı (elle çalıştırılır: ücretsiz günlük kota CI için yetmez) |
| Hibrit arama (tam metin + pgvector, rank fusion), ölçülerek | ❌ Denendi, reddedildi ([ADR 0025](docs/decisions/0025-hybrid-retrieval-rejected.md)) |
| İki yerel açık modelle model karşılaştırması | ✅ Tamam ([sonuçlar](docs/model-comparison.md)) |
| Daha büyük etiketli dev seti (200+ hedefin 120'si) | ⏳ Sırada |
| Talep başına tracing (OpenTelemetry) | ✅ Tamamlandı ([ADR 0026](docs/decisions/0026-tracing-with-opentelemetry.md)) |
| E-posta bildirimi, öğrenci SSO | ⏳ Sonra |

Ayrıntılar: [docs/ROADMAP.md](docs/ROADMAP.md). Her değişiklik ve nedeni:
[docs/dev-notes/journal.md](docs/dev-notes/journal.md) (İngilizce).

## Nasıl geliştirildi

Ahmed Elghazzawy tarafından, yazılı kurallar altında eşli programcı olarak
[Claude Code](https://claude.com/claude-code) ile geliştirildi: [CLAUDE.md](CLAUDE.md) çalışma şeklini
tanımlar (keşfet, planla, önce test, doğrula, her kararı kaydet); [`.claude/`](.claude/) klasöründe
skill'ler, inceleme ajanları ve kilitli test setlerinde her değişikliği engelleyen bir hook bulunur
([ADR 0011](docs/decisions/0011-agent-instructions-and-guardrails.md)). Katkı için:
[CONTRIBUTING.md](CONTRIBUTING.md).

## Lisans

[MIT](LICENSE) © 2026 Ahmed Elghazzawy
