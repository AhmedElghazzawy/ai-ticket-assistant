// A forwarded student is told where the staff reply will appear: the app has no address to write
// to. The API is faked.
import { expect, type Page, test } from "@playwright/test";
import type { TicketStatusOut } from "../src/client/types.gen";
import type { TicketOut } from "../src/lib/types";

const PLACE = {
  tr: "Personelin cevabı bu tarayıcıda Taleplerim sayfasında görünür.",
  en: "The staff reply will appear in this browser under My tickets.",
};
const NOT_SAVED =
  "Bu tarayıcı talebinizi kaydedemedi, bu yüzden cevap burada görünemez. Cevap için birimle doğrudan iletişime geçin.";

const FORWARDED: TicketOut = {
  ticket_id: 42,
  category: "campus_life",
  priority: "medium",
  office: "sks",
  office_contact: {
    phone: "0228 214 10 71",
    email: "sks@bilecik.edu.tr",
    source: "https://bilecik.edu.tr/sks",
  },
  auto_send: false,
  first_help: false,
  reply: null,
  sources: [],
  general_help: null,
  follow_up: null,
  emergency: false,
  access_code: "secret-code-1234567890",
  reasons: [{ code: "not_covered" }],
  top_score: 0.7,
  min_score: 0.65,
};
const OPEN: TicketStatusOut = {
  ticket_id: 42,
  status: "open",
  office: "sks",
  reply: null,
  first_help: false,
  sources: [],
  general_help: null,
  general_answer: false,
  office_contact: {
    phone: "0228 214 10 71",
    email: "x@bilecik.edu.tr",
    source: "https://bilecik.edu.tr",
  },
  handled_at: null,
  human_requested: false,
};

async function ask(page: Page, answer: Partial<TicketOut>, language: "tr" | "en" = "tr") {
  await page.route("**/api/tickets", (route) =>
    route.fulfill({ json: { ...FORWARDED, ...answer } }),
  );
  await page.context().route("**/api/tickets/lookup", (route) => route.fulfill({ json: OPEN }));
  await page.goto("/");
  await page.getByRole("button", { name: language, exact: true }).click();
  await page.getByRole("textbox").fill("Yurtla ilgili bir sorunum var.");
  await page.getByRole("textbox").press("Enter");
}

for (const language of ["tr", "en"] as const) {
  test(`a forwarded ticket says where the reply appears and links there (${language})`, async ({
    page,
  }) => {
    await ask(page, {}, language);
    await expect(page.getByRole("main").getByText(PLACE[language])).toBeVisible();
    const link = page.getByRole("main").getByRole("link", {
      name: language === "tr" ? "Taleplerim" : "My tickets",
    });
    const opened = page.waitForEvent("popup", { timeout: 5000 });
    await link.click();
    const myTickets = await opened;
    await expect(myTickets).toHaveURL(/\/my-tickets$/);
    await expect(myTickets.getByText("#42")).toBeVisible();
    // The chat stays open: "My tickets" does not repeat the help it shows.
    await expect(page.getByText(PLACE[language])).toBeVisible();
  });
}

test("in an emergency the 112 line stays above the line about the reply", async ({ page }) => {
  await ask(page, { emergency: true, priority: "urgent" });
  const call = await page.getByRole("link", { name: /112/ }).boundingBox();
  const reply = await page.getByText(PLACE.tr).boundingBox();
  expect(call?.y ?? 9999).toBeLessThan(reply?.y ?? 0);
});

test("a ticket sent on to a specialist says where the reply appears", async ({ page }) => {
  await page.route("**/api/tickets/42/human", (route) => route.fulfill({ json: OPEN }));
  await ask(page, { auto_send: true, reply: "Cevap.", reasons: [] });
  await expect(page.getByText("bir personel inceleyip cevaplar.")).toBeVisible();
  await page.getByRole("button", { name: "Bir uzmana gönder" }).click();
  await expect(page.getByRole("status").filter({ hasText: PLACE.tr })).toBeVisible();
});

test("a browser that cannot save the ticket is not promised a reply there", async ({ page }) => {
  await page.addInitScript(() => {
    const save = Storage.prototype.setItem;
    Storage.prototype.setItem = function (key, value) {
      if (key === "my-tickets") throw new Error("storage is full or blocked");
      save.call(this, key, value);
    };
  });
  await ask(page, {});
  await expect(page.getByText(NOT_SAVED)).toBeVisible();
  await expect(page.getByText(PLACE.tr)).toHaveCount(0);
});
