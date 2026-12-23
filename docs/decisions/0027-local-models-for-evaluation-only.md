# 0027: Yerel açık modeller yalnızca değerlendirme için (Ollama)

**Durum:** Kabul edildi (2026-12-24). Canlı zincir (ADR 0021) değişmez.

## Bağlam
Bütün skorlar Gemini ile ölçüldü. Ücretsiz bir açık modelin aynı işi ne kadar yaptığı bilinmiyordu ve
Gemini'nin günlük kotası bir karşılaştırmaya zor yetiyor. Ollama, açık modelleri bu bilgisayarda
(Mac M2, 16 GB) çalıştırır: ücret yok, kota yok, talep metni bilgisayardan çıkmaz. Kurulum hazırdı;
`LLMProvider` arayüzü (ADR 0012) tek metot istiyor, yani prompt ve şema aynı kalırken yalnızca model
değişebilir.

## Karar
1. **Yalnızca sınıflandırıcı eval'i:** `make eval SUITE=classifier PROVIDER=ollama MODEL=qwen3:4b`.
   Pipeline eval'i her talep için Gemini embedding çağırır, yani kota harcar; şimdilik kapsam dışı.
2. **Adaptör `evals/ollama.py` içinde, `ai/` içinde değil.** `evals` en üst katman: canlı API onu import
   edemez (`tests/test_architecture.py`). Ayrıca `PIPELINE_CODE` `evals/` klasörünü saymaz; yarım kalan
   kilitli pipeline eval'i bu değişiklikten sonra da devam edebilir.
3. **Adres sabit** (`127.0.0.1`), ortamdaki proxy ayarı kullanılmaz ve bulut modelleri (`:cloud`)
   reddedilir.
4. **Prompt asla sessizce kesilmez.** Ollama'nın bu bilgisayardaki varsayılan bağlamı 4k token;
   sınıflandırıcı promptu 3,1-3,4k, düşünen bir model bir talepte 2,8k token daha yazdı. 2k bağlamla
   denendi: 3.093 token'lık prompt 1.026'ya kesildi ve cevap yine geçerli JSON'du, yani hata
   görünmüyordu. Bu yüzden `num_ctx` 16.384, `truncate` ve `shift` kapalı: sığmayan prompt eval'i
   durdurur, yarıda kesilen cevap geçersiz sayılır.
5. **Sonuç dosyası gerçekte olanı yazar:** modelin düşünüp düşünmediği (`ON`, `NONE` veya gerçekten
   desteklenen düzey), modelin özeti (digest), talep başına saniye, geçerli cevap vermeyen talepler.
   Sorulan her talep skora girer: geçerli cevap yoksa bütün etiketler yanlış, talep bir insan
   gerektiriyorsa kaçırılmış escalation sayılır (Gemini için de aynı kural).
   Saatler süren yerel ölçüm her talepten sonra `.partial.json` dosyasına yazılır; model özeti,
   bağlam, prompt, talep seti ve tekrar sayısı aynıysa aynı komut kaldığı yerden devam eder.
6. **Kilitli setler reddedilir** (ADR 0003): bunlar keşif ölçümleri.
7. **Karşılaştırma kayıtlı sonuçlardan yapılır** (`make compare-models`, model çağrısı yok). Kaçırılan
   escalation'lar önce gelir, cevapsız talep yanlış sayılır; eski prompt ile yapılan ölçüm ayrı
   gösterilir, başka talep setiyle yapılan dışarıda kalır.

## Sonuçlar
- Yeni bir model denemek ücretsiz, ama yavaş olabilir: `llama3.2` (3,2B) talep başına yaklaşık 2 sn,
  `qwen3:4b` düşünürken dakikalar sürüyor (2026-12-23/24, birkaç taleplik deneme; skor değil).
- **Karşılaştırma Gemini'nin lehine:** prompt bu dev setinde Gemini denenerek yazıldı. Küçük bir modelin
  düşük skoru "açık modeller yapamaz" demek değildir.
- **Gemini tabanı eksik:** `eval/pipeline_results_dev.json` güncel promptla ölçüldü, ama kategori ve
  öncelik 120 talebin yalnızca 37'sinde kayıtlı (rastgele bir parça değil). Bu dosyadan yalnızca
  `escalate` hesaplanır. Tam sınıflandırıcı eval'i güncel promptla tekrarlanınca araç onu
  kendiliğinden kullanır.
- `truncate` ve `shift` Ollama'nın kaynak kodunda var, API belgesinde yok (sürüm 0.40.16'da denendi);
  sürüm değişirse tekrar denenmeli. Sürüm her sonuçta kayıtlı.
- Canlıda kullanmak ayrı bir karar olur: Render'ın ücretsiz planında (512 MB) bu modeller çalışmaz
  (ADR 0015).

## Değerlendirilen alternatifler
- **Ücretli API'ler (OpenAI, Anthropic, ücretli Gemini):** daha güçlü modeller, ama para harcamamak proje
  kuralı.
- **Ollama'nın bulut modelleri:** büyük modeller, ama talep metni dışarı çıkar ve hesap ile kota gerekir;
  belgelere göre structured output da desteklenmiyor.
- **LangChain (veya `ollama` Python paketi):** tek bir HTTP çağrısı için yeni bağımlılık; `httpx` zaten
  projede ve kesilme ile düşünme ayarlarının açıkça görünmesi isteniyor.
- **Adaptörü `ai/` içine koymak:** Gemini ile yan yana dururdu, ama canlı kodun bir parçası olur ve
  yarım kalan eval'in devam etmesini engellerdi.
