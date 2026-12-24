// Staff on a phone: the message and the reply box come first, and the queue shows each ticket's
// age. The API is faked.
import { expect, type Page, test } from "@playwright/test";
import type { Staff, StoredTicket } from "../src/client/types.gen";

const ADMIN: Staff = {
  id: 1,
  email: "admin@bilecik.edu.tr",
  name: "Admin",
  role: "admin",
  office: null,
  demo: false,
};
const TICKET: StoredTicket = {
  id: 42,
  created_at: new Date(Date.now() - 3 * 3_600_000).toISOString(),
  language: "tr",
  text: "Harç iadesi alabilir miyim?",
  category: "billing",
  priority: "medium",
  escalate: false,
  ai_reason: "Fee refund question.",
  office: "fees",
  auto_send: false,
  reasons: [{ code: "not_covered" }],
  top_score: 0.71,
  draft: "Taslak cevap.",
  covered: true,
  sources: [],
  general_help: "Dekontunuzu saklayın.",
  status: "open",
  final_reply: null,
  handled_at: null,
  demo: false,
  feedback: null,
  human_requested_at: null,
};
const MESSAGE = "Öğrencinin mesajı";
const REPLY = "Cevabınız";
const WHY = "Neden otomatik gönderilmedi";
const ANALYSIS = "Yapay zekâ analizi";
const HISTORY = "Geçmiş";
const HELP = "Yapay zekânın genel tavsiyesi";
const SOURCES = "Taslağın kullandığı kaynaklar";

async function staff(page: Page, path: string) {
  await page.route("**/api/auth/me", (route) => route.fulfill({ json: ADMIN }));
  await page.route("**/api/staff/tickets?*", (route) => route.fulfill({ json: [TICKET] }));
  await page.route("**/api/staff/tickets/42", (route) => route.fulfill({ json: TICKET }));
  await page.route("**/api/staff/tickets/42/history", (route) => route.fulfill({ json: [] }));
  await page.goto(path);
}

/** The panel titles as they are read (the page's order) and as they are seen (top to bottom). */
async function panels(page: Page) {
  const titles = page.getByRole("main").getByRole("heading", { level: 2 });
  await expect(titles).toHaveCount(7);
  const read = await titles.allTextContents();
  const places = await titles.evaluateAll((nodes) =>
    nodes.map((node) => {
      const box = node.getBoundingClientRect();
      return { title: node.textContent, x: Math.round(box.x), y: box.y };
    }),
  );
  const seen = places.sort((a, b) => a.x - b.x || a.y - b.y).map((place) => place.title);
  return { read, seen };
}

test("on a phone the reply box follows the student's message, as read and as seen", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await staff(page, "/staff/tickets/42");
  const order = [MESSAGE, REPLY, WHY, ANALYSIS, HISTORY, HELP, SOURCES];
  expect(await panels(page)).toEqual({ read: order, seen: order });
  await page.getByRole("link", { name: "Kuyruğa dön" }).focus();
  await page.keyboard.press("Tab");
  await expect(page.getByRole("textbox", { name: REPLY })).toBeFocused();
});

test("on a desktop the ticket page keeps its two columns", async ({ page }) => {
  await page.setViewportSize({ width: 1280, height: 800 });
  await staff(page, "/staff/tickets/42");
  const order = [MESSAGE, WHY, ANALYSIS, HISTORY, REPLY, HELP, SOURCES];
  expect(await panels(page)).toEqual({ read: order, seen: order });
});

test("an edited reply survives turning a tablet from wide to narrow", async ({ page }) => {
  await page.setViewportSize({ width: 1180, height: 820 });
  await staff(page, "/staff/tickets/42");
  await page.getByRole("textbox", { name: REPLY }).fill("Düzeltilmiş cevap.");
  await page.setViewportSize({ width: 820, height: 1180 });
  await expect(page.getByRole("textbox", { name: REPLY })).toHaveValue("Düzeltilmiş cevap.");
});

for (const width of [320, 390, 1280]) {
  test(`the queue shows each ticket's age once at ${width} px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 800 });
    await staff(page, "/staff");
    const age = page.getByRole("main").getByText("3 saat önce").filter({ visible: true });
    await expect(age).toHaveCount(1);
    await expect(age).toBeInViewport({ ratio: 1 });
  });
}

for (const width of [320, 390]) {
  test(`no dot is left hanging where a queue row wraps (${width} px)`, async ({ page }) => {
    await page.setViewportSize({ width, height: 844 });
    await staff(page, "/staff");
    const dots = page.getByRole("main").locator("span[aria-hidden]", { hasText: "·" });
    await expect(dots.first()).toBeVisible();
    const hanging = await dots.evaluateAll((nodes) =>
      nodes.filter((node) => {
        const next = node.nextElementSibling?.getBoundingClientRect();
        const box = node.getBoundingClientRect();
        return box.width > 0 && (!next || next.y > box.bottom - 2);
      }),
    );
    expect(hanging).toHaveLength(0);
  });
}
