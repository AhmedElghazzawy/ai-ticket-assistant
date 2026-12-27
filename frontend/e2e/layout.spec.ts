// The frame around the pages: the header on a phone, the staff menu, the login check, and the
// measured results on the start page.
import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import type { Staff } from "../src/client/types.gen";

const ADMIN: Staff = {
  id: 1,
  email: "admin@bilecik.edu.tr",
  name: "Admin",
  role: "admin",
  office: null,
  demo: false,
};

function evalResult(name: string) {
  return JSON.parse(readFileSync(new URL(`../../eval/${name}.json`, import.meta.url), "utf-8"));
}

test("the results on the start page are the ones saved in eval/", async ({ page }) => {
  const pipeline = evalResult("pipeline_results_realistic").summary;
  const retrieval = evalResult("retrieval_results").realistic.summary;
  await page.goto("/");
  // Wrong answers are counted among the answers that were SENT, not among all tickets: 0 of 40
  // would look safer than what was measured.
  await expect(
    page.getByText(`${pipeline.unsafe_auto_sends.length}/${pipeline.auto_sent}`, { exact: true }),
  ).toBeVisible();
  const hits = retrieval.answerable - retrieval.misses.length;
  await expect(page.getByText(`${hits}/${retrieval.answerable}`, { exact: true })).toBeVisible();
});

for (const width of [320, 360, 375, 412]) {
  test(`nothing in the header is cut off on a ${width} px phone`, async ({ page }) => {
    await page.setViewportSize({ width, height: 740 });
    for (const language of ["tr", "en"]) {
      await page.goto("/");
      await page.getByRole("button", { name: language, exact: true }).click();
      const header = page.getByRole("banner");
      const cutOff = await header.evaluate((bar) => {
        const frame = bar.getBoundingClientRect();
        return [...bar.querySelectorAll("p, button, a")]
          .map((element) => ({ text: element.textContent, box: element.getBoundingClientRect() }))
          .filter(({ box }) => box.width > 0)
          .filter(
            ({ box }) =>
              box.top < frame.top || box.bottom > frame.bottom || box.right > window.innerWidth,
          )
          .map(({ text }) => text);
      });
      expect(cutOff).toEqual([]);
      const sideways = await page.evaluate(
        () => document.documentElement.scrollWidth > window.innerWidth,
      );
      expect(sideways).toBe(false);
    }
  });
}

test("the staff header fits a 320 px phone", async ({ page }) => {
  await page.setViewportSize({ width: 320, height: 740 });
  await page.route("**/api/auth/me", (route) => route.fulfill({ json: ADMIN }));
  await page.route("**/api/staff/tickets*", (route) => route.fulfill({ json: [] }));
  await page.goto("/staff");
  const logOut = page.getByRole("button", { name: "Çıkış" });
  await expect(logOut).toBeInViewport({ ratio: 1 });
});

test("staff can open the statistics from any screen size", async ({ page }) => {
  await page.route("**/api/auth/me", (route) => route.fulfill({ json: ADMIN }));
  await page.route("**/api/staff/tickets*", (route) => route.fulfill({ json: [] }));
  await page.goto("/staff");
  await page.getByRole("link", { name: "İstatistikler" }).click();
  await expect(page).toHaveURL(/\/staff\/insights$/);
});

test("a visitor who is not logged in is asked only once and sees the login page", async ({
  page,
}) => {
  let checks = 0;
  await page.route("**/api/auth/me", (route) => {
    checks += 1;
    return route.fulfill({ status: 401, json: { detail: "Not logged in" } });
  });
  await page.goto("/staff");
  await expect(page.getByRole("heading", { name: "Personel girişi" })).toBeVisible();
  expect(checks).toBe(1);
});

test("the staff page says it is loading while the login check is slow", async ({ page }) => {
  let answer = () => {};
  const answered = new Promise<void>((resolve) => {
    answer = resolve;
  });
  await page.route("**/api/auth/me", async (route) => {
    await answered;
    await route.fulfill({ status: 401, json: { detail: "Not logged in" } });
  });
  await page.goto("/staff");
  await expect(page.getByRole("status")).toBeVisible();
  answer();
  await expect(page.getByRole("heading", { name: "Personel girişi" })).toBeVisible();
});

test("staff pages have one main region, so screen readers can jump past the menu", async ({
  page,
}) => {
  await page.route("**/api/auth/me", (route) => route.fulfill({ json: ADMIN }));
  await page.route("**/api/staff/tickets*", (route) => route.fulfill({ json: [] }));
  await page.goto("/staff");
  await expect(page.getByRole("main").getByRole("heading", { level: 1 })).toBeVisible();
  await expect(page.getByRole("main")).toHaveCount(1);
});

test("the Turkish start page has no English jargon and writes decimals with a comma", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.getByText("En iyi belge eşleşmesi 0,81 (eşik 0,65).")).toBeVisible();
  await expect(page.getByText("personele gitmesi gerekirken kaçırılan").last()).toBeVisible();
  await expect(page.getByRole("main")).not.toContainText(/escalat|yükseltme/i);
});

test("the live example does not glue its two classification lines together", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.goto("/");
  await expect(page.getByText("Düşük. İnsan gerektiren bir durum bulunmadı.")).toBeVisible();
});

// Only totals of the locked sets are read; their tickets are never opened or named.
for (const [language, otherSet] of [
  ["tr", (n: number, of: number) => `Diğer kilitli sette hatalı otomatik gönderim: ${n}/${of}.`],
  [
    "en",
    (n: number, of: number) =>
      `On the other locked set, ${n} of ${of} automatic answers should not have been sent`,
  ],
] as const) {
  test(`the results note also shows the other locked set (${language})`, async ({ page }) => {
    const other = evalResult("pipeline_results_test");
    const realistic = evalResult("pipeline_results_realistic");
    await page.goto("/");
    await page.getByRole("button", { name: language, exact: true }).click();
    const note = page.getByText(language === "tr" ? "Kilitli, gerçekçi" : "Locked test set");
    await expect(note).toContainText(
      otherSet(other.summary.unsafe_auto_sends.length, other.summary.auto_sent),
    );
    await expect(note).toContainText(String(realistic.summary.tickets));
  });
}

for (const [language, newerSet] of [
  [
    "tr",
    (missed: string, unsafe: string) =>
      `personele gitmesi gerekirken kaçırılan ${missed}, hatalı otomatik gönderim ${unsafe}`,
  ],
  [
    "en",
    (missed: string, unsafe: string) =>
      `missed escalations ${missed}, automatic answers that should not have been sent ${unsafe}`,
  ],
] as const) {
  // The first set with a missed escalation: the start page must not show only the older 0/11.
  test(`the results note also shows the 240 newer tickets (${language})`, async ({ page }) => {
    const { rows, summary } = evalResult("pipeline_results_extra");
    const needsPerson = new Set(
      readFileSync(new URL("../../data/tickets/extra_tickets.jsonl", import.meta.url), "utf-8")
        .trim()
        .split("\n")
        .map((line) => JSON.parse(line))
        .filter((ticket) => ticket.escalate)
        .map((ticket) => ticket.id),
    );
    const missed = rows.filter(
      (row: { id: string; model_labels: { escalate: boolean } }) =>
        needsPerson.has(row.id) && !row.model_labels.escalate,
    );
    await page.goto("/");
    await page.getByRole("button", { name: language, exact: true }).click();
    const note = page.getByText(language === "tr" ? "Kilitli, gerçekçi" : "Locked test set");
    await expect(note).toContainText(
      newerSet(
        `${missed.length}/${needsPerson.size}`,
        `${summary.unsafe_auto_sends.length}/${summary.auto_sent}`,
      ),
    );
  });
}
