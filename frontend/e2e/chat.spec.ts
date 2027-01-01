// What a student sees for each kind of answer. The API is faked, so these test the page only.
import { expect, type Page, test } from "@playwright/test";
import type { TicketOut } from "../src/lib/types";

const SOURCE = {
  id: "sinavlar.tr#3",
  title: "Sınavlar",
  section: "Sınav programı ve sınava giriş (Madde 19)",
  source: "Resmî olmayan kaynak: örnek rehber",
  url: "https://example.edu/sinavlar.pdf",
};

const BASE: TicketOut = {
  ticket_id: 42,
  category: "academic_records",
  priority: "low",
  office: "student_affairs",
  office_contact: {
    phone: "0228 214 10 71",
    email: "ogrenciisleri@bilecik.edu.tr",
    source: "https://bilecik.edu.tr/ogrenciisleri/Icerik/iletişim_518b1",
  },
  auto_send: false,
  first_help: false,
  reply: null,
  sources: [],
  general_help: null,
  follow_up: null,
  emergency: false,
  access_code: "secret-code-1234567890",
  reasons: [],
  top_score: 0.78,
  min_score: 0.65,
};

async function askWithAnswer(page: Page, answer: Partial<TicketOut>) {
  await page.route("**/api/tickets", (route) => route.fulfill({ json: { ...BASE, ...answer } }));
  await page.goto("/");
  await page.getByRole("textbox").fill("Sınav programı nerede?");
  await page.getByRole("textbox").press("Enter");
}

test("the page says it is not an official BŞEÜ service", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("resmî bir BŞEÜ hizmeti değildir").first()).toBeVisible();
});

test("an auto-sent answer shows the reply and its source", async ({ page }) => {
  await askWithAnswer(page, {
    auto_send: true,
    reply: "Program OBS'de ilan edilir.",
    sources: [SOURCE],
  });
  await expect(page.getByText("Program OBS'de ilan edilir.")).toBeVisible();
  await expect(page.getByRole("link", { name: /Sınav programı/ })).toHaveAttribute(
    "href",
    SOURCE.url,
  );
  await expect(page.getByText("Talep no #42")).toBeVisible();
  await expect(page.getByText("Resmî olmayan kaynak: örnek rehber")).toBeVisible();
});

test("a general question gets a whole answer, not called official and not forwarded", async ({
  page,
}) => {
  await askWithAnswer(page, {
    category: "other",
    office: "duty",
    general_help: "Özyineleme, kendini çağıran bir fonksiyondur.",
    reasons: [
      { code: "category_other" },
      { code: "not_covered" },
      { code: "no_citation" },
      { code: "general_question" },
    ],
  });
  await expect(page.getByText("Özyineleme, kendini çağıran bir fonksiyondur.")).toBeVisible();
  await expect(page.getByText("BŞEÜ'nün resmî belgelerine dayanmaz")).toBeVisible();
  await expect(page.getByText("Talebiniz ayrıca ilgili birime iletildi")).toBeHidden();
  await expect(page.getByText("Resmî belgelere dayanarak yanıtlandı")).toBeHidden();
  await expect(page.getByRole("button", { name: "Bir uzmana gönder" })).toBeVisible();
});

test("a forwarded ticket with first help shows the cited part first", async ({ page }) => {
  await askWithAnswer(page, {
    first_help: true,
    reply: "Program OBS'de ilan edilir.",
    sources: [SOURCE],
  });
  await expect(page.getByText("Resmî belgelere göre")).toBeVisible();
  await expect(page.getByText("Program OBS'de ilan edilir.")).toBeVisible();
  await expect(page.getByText("Talebiniz ayrıca ilgili birime iletildi")).toBeVisible();
});

test("help from a university web page is labeled as not checked", async ({ page }) => {
  const webPage = {
    ...SOURCE,
    id: "web#1",
    title: "Yatay geçiş ile kayıt silme",
    section: "Yatay geçiş ile kayıt silme",
    source: "bilecik.edu.tr (web page, not checked by helpdesk staff)",
    url: "https://bilecik.edu.tr/ogrenciisleri/Icerik/x",
    web: true,
  };
  await askWithAnswer(page, {
    first_help: true,
    reply: "Kayıt silme işlemi başlatılır.",
    sources: [webPage],
    reasons: [{ code: "web_source" }],
  });
  await expect(page.getByText("Üniversite sitesindeki bir sayfaya göre")).toBeVisible();
  await expect(page.getByText("Resmî belgelere göre")).toBeHidden(); // never called official
  await expect(page.getByText("Üniversite web sayfası · personel kontrol etmedi")).toBeVisible();
  await expect(page.getByRole("link", { name: /Yatay geçiş ile kayıt silme/ })).toHaveAttribute(
    "href",
    webPage.url,
  );
});

test("a forwarded ticket shows the office's official phone and e-mail", async ({ page }) => {
  await askWithAnswer(page, {});
  await expect(page.getByRole("link", { name: "0228 214 10 71" })).toHaveAttribute(
    "href",
    "tel:+902282141071",
  );
  await expect(page.getByRole("link", { name: "ogrenciisleri@bilecik.edu.tr" })).toHaveAttribute(
    "href",
    "mailto:ogrenciisleri@bilecik.edu.tr",
  );
});

test("a vague ticket asks one question and the answer replaces the card", async ({ page }) => {
  let sent: unknown = null;
  await page.route("**/api/tickets/42/details", (route) => {
    sent = route.request().postDataJSON();
    return route.fulfill({
      json: {
        ...BASE,
        auto_send: true,
        reply: "OBS şifresi SOFRA'dan yenilenir.",
        sources: [SOURCE],
      },
    });
  });
  await askWithAnswer(page, { follow_up: "Hangi sayfa açılmıyor?" });
  await expect(page.getByText("Hangi sayfa açılmıyor?")).toBeVisible();
  await page.getByRole("textbox", { name: "Cevabınızı buraya yazın" }).fill("Giriş sayfası");
  await page.getByRole("button", { name: "Cevabı gönder" }).click();
  await expect(page.getByText("OBS şifresi SOFRA'dan yenilenir.")).toBeVisible();
  await expect(page.getByText("Hangi sayfa açılmıyor?")).toBeHidden();
  expect(sent).toEqual({ code: BASE.access_code, text: "Giriş sayfası" });
});

test("general help is shown labeled as not official", async ({ page }) => {
  await askWithAnswer(page, { general_help: "Kartı temizleyip tekrar deneyin." });
  await expect(page.getByText("Kartı temizleyip tekrar deneyin.")).toBeVisible();
  await expect(page.getByText("Genel bilgi", { exact: true })).toBeVisible();
  await expect(page.getByText("resmî belgelerinden değil")).toBeVisible();
  await expect(page.getByText("Resmî belgelere göre")).toHaveCount(0); // nothing cited
  // It is the only help on the card, so it leads; that staff also got the ticket comes after it.
  const help = page.getByRole("heading", { name: "Şimdi yapabilecekleriniz" });
  const forwarded = page.getByText("Talebiniz ayrıca ilgili birime iletildi");
  const [top, below] = [await help.boundingBox(), await forwarded.boundingBox()];
  expect(top?.y ?? 0).toBeLessThan(below?.y ?? 0);
});

test("next to an official answer the general help stays a side note", async ({ page }) => {
  await askWithAnswer(page, {
    first_help: true,
    reply: "Program OBS'de ilan edilir.",
    sources: [SOURCE],
    general_help: "Kartı temizleyip tekrar deneyin.",
  });
  await expect(page.getByText("Genel bilgi", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Şimdi yapabilecekleriniz" })).toHaveCount(0);
});

test("an urgent escalation shows the 112 line and no AI text", async ({ page }) => {
  await askWithAnswer(page, { priority: "urgent", emergency: true, office: "duty" });
  await expect(page.getByRole("link", { name: /112/ })).toHaveAttribute("href", "tel:112");
  await expect(page.getByText("Resmî belgelere göre")).toHaveCount(0);
  await expect(page.getByText("Genel bilgi", { exact: true })).toHaveCount(0);
});

test("feedback is sent with the ticket's secret code", async ({ page }) => {
  let sent: unknown = null;
  await page.route("**/api/tickets/42/feedback", async (route) => {
    sent = route.request().postDataJSON();
    await route.fulfill({ status: 204 });
  });
  await askWithAnswer(page, {
    auto_send: true,
    reply: "Program OBS'de ilan edilir.",
    sources: [SOURCE],
  });
  await page.getByRole("button", { name: "Evet, işime yaradı" }).click();
  await expect(page.getByText("Teşekkürler")).toBeVisible();
  expect(sent).toEqual({ code: BASE.access_code, helpful: true });
});

test("a student can send an automatic answer on to a specialist", async ({ page }) => {
  let sent: unknown = null;
  await page.route("**/api/tickets/42/human", async (route) => {
    sent = route.request().postDataJSON();
    await route.fulfill({
      json: {
        ticket_id: 42,
        status: "open",
        office: "student_affairs",
        reply: "Program OBS'de ilan edilir.",
        handled_at: null,
        human_requested: true,
        first_help: false,
        sources: [],
        general_help: null,
        office_contact: {
          phone: "0228 214 10 71",
          email: "x@bilecik.edu.tr",
          source: "https://bilecik.edu.tr",
        },
      },
    });
  });
  await askWithAnswer(page, {
    auto_send: true,
    reply: "Program OBS'de ilan edilir.",
    sources: [SOURCE],
  });
  await expect(page.getByText("Sorununuz çözülmedi mi?")).toBeVisible();
  await expect(page.getByText("Öğrenci İşleri Daire Başkanlığı birimine")).toBeVisible();
  await page.getByRole("button", { name: "Bir uzmana gönder" }).click();
  await expect(page.getByRole("status").last()).toContainText("ilgili birime iletildi");
  expect(sent).toEqual({ code: BASE.access_code });
});

test("a forwarded ticket offers no specialist button: a person already has it", async ({
  page,
}) => {
  await askWithAnswer(page, {});
  await expect(page.getByText("İlgili birime iletildi").last()).toBeVisible();
  await expect(page.getByRole("button", { name: "Bir uzmana gönder" })).toHaveCount(0);
});

test("my tickets shows the staff reply for a ticket sent from this browser", async ({ page }) => {
  await page.route("**/api/tickets/lookup", (route) =>
    route.fulfill({
      json: {
        ticket_id: 42,
        status: "handled",
        office: "student_affairs",
        reply: "Dilekçe verin.",
        handled_at: null,
        human_requested: false,
        first_help: false,
        sources: [],
        general_help: null,
        office_contact: {
          phone: "0228 214 10 71",
          email: "x@bilecik.edu.tr",
          source: "https://bilecik.edu.tr",
        },
      },
    }),
  );
  await askWithAnswer(page, {});
  await expect(page.getByText("Talep no #42")).toBeVisible(); // the answer arrived: ticket remembered
  await page.goto("/my-tickets");
  await expect(page.getByText("#42")).toBeVisible();
  await expect(page.getByText("Dilekçe verin.")).toBeVisible();
});

test("the decision trace explains a forwarded ticket", async ({ page }) => {
  await askWithAnswer(page, {
    reasons: [{ code: "escalation" }],
    top_score: 0.81,
  });
  const trace = page.getByRole("button", { name: "Nasıl karar verildi?" });
  await expect(trace).toHaveAttribute("aria-expanded", "false");
  await trace.click();
  await expect(
    page.getByText("Bu konuda karar bir personele ait (insan incelemesi kuralı)."),
  ).toBeVisible();
  await expect(page.getByText("En iyi belge eşleşmesi 0,81 (eşik 0,65).")).toBeVisible();
  await expect(page.getByText("Talep, cevaplaması için ilgili birime iletildi.")).toBeVisible();
});

test("the live example can be asked for real", async ({ page }) => {
  let sent: unknown = null;
  await page.route("**/api/tickets", async (route) => {
    sent = route.request().postDataJSON();
    await route.fulfill({
      json: { ...BASE, auto_send: true, reply: "Geri ödenmez.", sources: [SOURCE] },
    });
  });
  await page.goto("/");
  await expect(page.getByText("0/11")).toBeVisible(); // measured results on the start page
  await page.getByRole("button", { name: "Bu soruyu sor" }).click();
  await expect(page.getByText("Geri ödenmez.")).toBeVisible();
  expect(sent).toEqual({
    text: "Kaydımı sildirdim, bu dönem ödediğim harcın iadesini alabilir miyim?",
    language: "tr",
  });
});

for (const language of ["tr", "en"]) {
  test(`the start page fits the screen (${language})`, async ({ page }) => {
    // A long English source title once stretched a grid column: sideways scrolling on phones,
    // a squeezed results column on desktops.
    await page.addInitScript((lang) => localStorage.setItem("language", lang), language);
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    // The emulated screen width, not window.innerWidth: a phone browser widens that to fit the page.
    const screen = page.viewportSize()?.width ?? 0;
    const pageWidth = await page.evaluate(() => document.documentElement.scrollWidth);
    expect(pageWidth).toBeLessThanOrEqual(screen);
    if (screen >= 1024) {
      // Side by side on a wide screen: the results column must keep room for its numbers.
      const title = language === "tr" ? "Ölçülen sonuçlar" : "Measured results";
      const results = page.locator("section", { has: page.getByRole("heading", { name: title }) });
      expect((await results.boundingBox())?.width ?? 0).toBeGreaterThanOrEqual(250);
    }
  });
}

test("a screen reader hears that the answer arrived", async ({ page }) => {
  await askWithAnswer(page, { auto_send: true, reply: "Program OBS'de ilan edilir." });
  await expect(page.getByRole("status")).toHaveText("Cevap geldi.");
  await expect(page.getByRole("heading", { level: 1 })).toHaveCount(1);
});
