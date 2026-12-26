// Keyboard, screen reader and touch: what a student needs besides what the page looks like.
import { expect, type Page, test } from "@playwright/test";
import type { TicketOut } from "../src/lib/types";

const EMERGENCY: TicketOut = {
  ticket_id: 42,
  category: "campus_life",
  priority: "urgent",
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
  emergency: true,
  access_code: "secret-code-1234567890",
  reasons: [{ code: "urgent" }],
  top_score: 0.7,
  min_score: 0.65,
};

async function ask(page: Page, question: string) {
  await page.getByRole("textbox").last().fill(question);
  await page.getByRole("textbox").last().press("Enter");
}

/** The focus outline around the main input, and its contrast with the page behind it. */
function focusOutline(page: Page) {
  return page.locator(".glow-input").evaluate((node) => {
    const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    if (!canvas) throw new Error("no canvas");
    const luminance = (color: string) => {
      canvas.fillStyle = color;
      canvas.fillRect(0, 0, 1, 1);
      const [r = 0, g = 0, b = 0] = [...canvas.getImageData(0, 0, 1, 1).data].map((value) => {
        const c = value / 255;
        return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const style = getComputedStyle(node);
    const [low = 0, high = 0] = [
      luminance(style.outlineColor),
      luminance(getComputedStyle(document.body).backgroundColor),
    ].sort((a, b) => a - b);
    return {
      width: style.outlineStyle === "none" ? 0 : Number.parseFloat(style.outlineWidth),
      contrast: (high + 0.05) / (low + 0.05),
    };
  });
}

for (const theme of ["light", "dark"] as const) {
  test(`the main input shows a clear keyboard focus (${theme})`, async ({ page }) => {
    await page.addInitScript((value) => localStorage.setItem("theme", value), theme);
    await page.goto("/");
    expect((await focusOutline(page)).width).toBe(0);
    await page.getByRole("textbox").focus();
    await expect.poll(async () => (await focusOutline(page)).width).toBeGreaterThanOrEqual(2);
    expect((await focusOutline(page)).contrast).toBeGreaterThanOrEqual(3);
  });
}

test("a screen reader hears the 112 line when an emergency reply arrives", async ({ page }) => {
  let emergency = true;
  await page.route("**/api/tickets", (route) =>
    route.fulfill({ json: { ...EMERGENCY, emergency } }),
  );
  await page.goto("/");
  await ask(page, "Birinci soru");
  const heard = page.getByRole("main").getByRole("status").first();
  await expect(heard).toHaveText(
    "Acil bir tehlike varsa hemen 112'yi arayın. İlgili birime iletildi",
  );
  emergency = false;
  await ask(page, "İkinci soru");
  await expect(heard).toHaveText("İlgili birime iletildi");
});

test("the 112 line is also heard when the follow-up answer is the emergency", async ({ page }) => {
  await page.route("**/api/tickets", (route) =>
    route.fulfill({
      json: { ...EMERGENCY, emergency: false, priority: "low", follow_up: "Ne oldu?" },
    }),
  );
  await page.route("**/api/tickets/42/details", (route) => route.fulfill({ json: EMERGENCY }));
  await page.goto("/");
  await ask(page, "Yardım");
  await page.getByRole("textbox", { name: "Cevabınızı buraya yazın" }).fill("Tehlikedeyim.");
  await page.getByRole("button", { name: "Cevabı gönder" }).click();
  await expect(page.getByRole("main").getByRole("status").first()).toContainText("112");
});

for (const width of [320, 390, 1280]) {
  test(`the language buttons are easy to tap without a taller header (${width} px)`, async ({
    page,
  }) => {
    await page.setViewportSize({ width, height: 740 });
    await page.goto("/");
    expect((await page.getByRole("banner").boundingBox())?.height).toBeLessThanOrEqual(57);
    for (const name of ["tr", "en"]) {
      const button = page.getByRole("button", { name, exact: true });
      const reached = await button.evaluate((node) => {
        const box = node.getBoundingClientRect();
        const x = box.x + box.width / 2;
        const y = box.y + box.height / 2;
        return [y - 20, y, y + 20].every((at) => document.elementFromPoint(x, at) === node);
      });
      expect(reached).toBe(true);
    }
  });
}

/** Whether the focused element, or something inside it, is what is on top at its middle. */
function focusInSight(page: Page) {
  return page.evaluate(() => {
    const node = document.activeElement;
    if (!node || node === document.body) return true;
    const box = node.getBoundingClientRect();
    const top = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
    return node.contains(top);
  });
}

for (const key of ["Tab", "Shift+Tab"]) {
  test(`${key} never lands behind the header or the input box that stays on screen`, async ({
    page,
  }) => {
    const long = Array(40).fill("Bölümünüze yedi gün içinde başvurun.").join(" ");
    await page.route("**/api/tickets", (route) =>
      route.fulfill({
        json: {
          ...EMERGENCY,
          emergency: false,
          priority: "low",
          general_help: long,
          follow_up: "Hangi sistem?",
        },
      }),
    );
    await page.goto("/");
    await ask(page, "Sistem açılmıyor.");
    await expect(page.getByText("Talep no #42")).toBeVisible();
    // From the end of the page that keyboard user is taken up and down through everything.
    await page.getByRole("textbox").last().focus();
    for (let step = 0; step < 16; step++) {
      await page.keyboard.press(key);
      expect(await focusInSight(page), `step ${step}`).toBe(true);
    }
  });
}
