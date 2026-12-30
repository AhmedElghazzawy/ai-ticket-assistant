// What an independent check of the live site found on 2026-12-26. The API is faked.
import { expect, type Page, test } from "@playwright/test";
import type { TicketOut, TicketStatusOut } from "../src/client/types.gen";

const CONTACT = {
  phone: "0228 214 10 71",
  email: "ogrenciisleri@bilecik.edu.tr",
  source: "https://bilecik.edu.tr/ogrenciisleri",
};
const SOURCE = {
  id: "belgeler_hesaplar.tr#6",
  title: "Belgeler",
  section: "Kimlik kartı kaybolursa",
  source: "Öğrenci İşleri SSS",
  url: "https://bilecik.edu.tr/ogrenciisleri/Icerik/kart",
  web: false,
};
const UNREAD: TicketOut = {
  ticket_id: 42,
  category: "other",
  priority: "high",
  office: "duty",
  office_contact: CONTACT,
  auto_send: false,
  first_help: false,
  reply: null,
  sources: [],
  general_help: null,
  follow_up: null,
  emergency: false,
  access_code: "secret-code-1234567890",
  reasons: [{ code: "assistant_down" }],
  top_score: 0,
  min_score: 0.65,
};
const LATER: TicketStatusOut = {
  ticket_id: 42,
  status: "auto_sent",
  office: "student_affairs",
  reply: "Dekontla Öğrenci İşleri'ne gelin: https://bilecik.edu.tr/ogrenciisleri.",
  first_help: false,
  sources: [SOURCE],
  general_help: "Kartın fotoğrafını saklayın.",
  general_answer: false,
  office_contact: CONTACT,
  handled_at: null,
  human_requested: false,
};

async function ask(page: Page, answer: TicketOut) {
  await page.route("**/api/tickets", (route) => route.fulfill({ json: answer }));
  await page.goto("/");
  await page.getByRole("textbox").fill("Şarj istasyonu var mı?");
  await page.getByRole("textbox").press("Enter");
  await expect(page.getByText("Talep no #42")).toBeVisible();
}

async function openMyTickets(page: Page, status: TicketStatusOut) {
  const saved = [{ id: 42, code: "x", question: "Kart?", createdAt: "2026-12-26T10:00:00Z" }];
  await page.addInitScript(
    (tickets) => localStorage.setItem("my-tickets", JSON.stringify(tickets)),
    saved,
  );
  await page.route("**/api/tickets/lookup", (route) => route.fulfill({ json: status }));
  await page.goto("/my-tickets");
}

test("when no model answers, the page says that a person has the message", async ({ page }) => {
  await ask(page, UNREAD);
  await expect(page.getByText("Mesajınız bir personele iletildi")).toBeVisible();
  await expect(page.getByText("Tekrar göndermenize gerek yok")).toBeVisible();
  await expect(page.getByText(/hemen 112'yi arayın/)).toBeVisible(); // nobody has read it yet
  await expect(page.getByRole("link", { name: "0228 214 10 71" })).toBeVisible();
  // No check ran, so none may be shown as passed; and no draft exists.
  await expect(page.getByText("Nasıl karar verildi?")).toHaveCount(0);
  await expect(page.getByText("taslak")).toHaveCount(0);
});

test("a screen reader hears that the message went to a person, not that an answer came", async ({
  page,
}) => {
  await ask(page, UNREAD);
  await expect(page.getByRole("status").first()).toHaveText("İlgili birime iletildi");
});

test("my tickets keeps the sources, the advice and the contact of an answer", async ({ page }) => {
  await openMyTickets(page, LATER);
  await expect(page.getByText("Resmî belgelere dayanarak yanıtlandı")).toBeVisible();
  await expect(page.getByRole("link", { name: /Kimlik kartı kaybolursa/ })).toHaveAttribute(
    "href",
    SOURCE.url,
  );
  await expect(page.getByText("Kartın fotoğrafını saklayın.")).toBeVisible();
  await expect(page.getByText(/resmî belgelerinden değil/)).toBeVisible(); // its label stays with it
  await expect(page.getByRole("link", { name: CONTACT.phone })).toBeVisible();
});

test("my tickets never says that an office answered a general question", async ({ page }) => {
  await openMyTickets(page, {
    ...LATER,
    reply: null,
    sources: [],
    general_help: "Asal sayılar yalnızca 1'e ve kendisine bölünür.",
    general_answer: true,
  });
  await expect(page.getByText("Yanıtlandı · yapay zekâ, genel bilgi")).toBeVisible();
  await expect(page.getByText("Asal sayılar yalnızca")).toBeVisible();
  await expect(page.getByRole("link", { name: CONTACT.phone })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Bir uzmana gönder" })).toBeVisible();
});

test("my tickets shows first help as first help, still waiting for a person", async ({ page }) => {
  await openMyTickets(page, { ...LATER, status: "open", first_help: true });
  await expect(page.getByText("Personel inceliyor")).toBeVisible();
  await expect(page.getByText("Resmî belgelere göre")).toBeVisible();
  await expect(page.getByText("Resmî belgelere dayanarak yanıtlandı")).toHaveCount(0);
  await expect(page.getByText(/Cevap verildiğinde burada görünecek/)).toBeVisible();
});

test("a web address inside an answer can be opened, without the full stop after it", async ({
  page,
}) => {
  await openMyTickets(page, LATER);
  const link = page.getByRole("link", {
    name: "https://bilecik.edu.tr/ogrenciisleri",
    exact: true,
  });
  await expect(link).toHaveAttribute("href", "https://bilecik.edu.tr/ogrenciisleri");
});

test("the keyboard stays in the input box after the first question", async ({ page }) => {
  await ask(page, UNREAD);
  await expect(page.getByRole("textbox")).toBeFocused();
});

test("the keyboard also stays when the send button is reached with Tab", async ({ page }) => {
  await page.route("**/api/tickets", (route) => route.fulfill({ json: UNREAD }));
  await page.goto("/");
  await page.getByRole("textbox").fill("Şarj istasyonu var mı?");
  await page.getByRole("textbox").press("Tab");
  await page.keyboard.press("Enter");
  await expect(page.getByText("Talep no #42")).toBeVisible();
  await expect(page.getByRole("textbox")).toBeFocused();
});

test("the tab title and a login error follow the chosen language", async ({ page }) => {
  await page.route("**/api/auth/options", (route) => route.fulfill({ json: { demo: false } }));
  await page.route("**/api/auth/login", (route) =>
    route.fulfill({ status: 401, json: { detail: "x" } }),
  );
  await page.goto("/staff/login");
  await page.getByLabel("E-posta").fill("a@bilecik.edu.tr");
  await page.getByLabel("Şifre").fill("wrong");
  await page.getByRole("button", { name: "Giriş yap" }).click();
  await expect(page.getByRole("alert")).toHaveText("E-posta veya şifre hatalı.");
  await page.getByRole("button", { name: "en", exact: true }).click();
  await expect(page.getByRole("alert")).toHaveText("Wrong e-mail or password.");
  await expect(page).toHaveTitle("BŞEÜ Student Helpdesk");
});

test("the theme menu closes after a choice", async ({ page }) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Koyu" }).click();
  await page.getByRole("menuitemradio", { name: "Açık" }).click();
  await expect(page.getByRole("menu")).toHaveCount(0);
});

test("a score just under the limit is not shown as equal to it", async ({ page }) => {
  await ask(page, {
    ...UNREAD,
    reasons: [{ code: "weak_match", score: 0.6499, min: 0.65 }],
    top_score: 0.6499,
  });
  await page.getByRole("button", { name: "Nasıl karar verildi?" }).click();
  await expect(page.getByText("Güçlü bir belge bulunamadı: 0,64 < 0,65.")).toBeVisible();
});
