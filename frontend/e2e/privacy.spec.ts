// Before a student sends anything, the page says where the text goes, in one plain sentence without
// a vendor's name (the README names it, with its terms). The API is faked.
import { expect, type Locator, type Page, test } from "@playwright/test";
import type { TicketOut } from "../src/lib/types";

const NOTICE = {
  tr: "Mesajınız harici bir yapay zekâ hizmetinde işlenir. Şifre, doğrulama kodu, kimlik numarası gibi kişisel bilgiler yazmayın.",
  en: "Your message is processed by an external AI service. Do not write personal data such as passwords, verification codes or ID numbers.",
};

const VAGUE: TicketOut = {
  ticket_id: 42,
  category: "it_support",
  priority: "low",
  office: "it",
  office_contact: {
    phone: "0228 214 10 71",
    email: "bidb@bilecik.edu.tr",
    source: "https://bilecik.edu.tr/bidb",
  },
  auto_send: false,
  first_help: false,
  reply: null,
  sources: [],
  general_help: null,
  follow_up: "Hangi sistemde sorun yaşıyorsunuz?",
  emergency: false,
  access_code: "secret-code-1234567890",
  reasons: [{ code: "not_covered" }],
  top_score: 0.5,
  min_score: 0.65,
};

/** WCAG contrast of the text against the page background (the colors are oklch, so a canvas turns
 *  them into sRGB; see-through layers are painted on top of each other first). */
function contrast(element: Locator) {
  return element.evaluate((node) => {
    const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    if (!canvas) throw new Error("no canvas");
    const paint = (color: string) => {
      canvas.fillStyle = color;
      canvas.fillRect(0, 0, 1, 1);
      return [...canvas.getImageData(0, 0, 1, 1).data].slice(0, 3);
    };
    const luminance = (rgb: number[]) => {
      const [r = 0, g = 0, b = 0] = rgb.map((value) => {
        const c = value / 255;
        return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
      });
      return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    };
    const layers: string[] = [];
    for (let e: Element | null = node; e; e = e.parentElement) {
      layers.unshift(getComputedStyle(e).backgroundColor);
    }
    let background = paint("white");
    for (const layer of layers) background = paint(layer);
    const text = paint(getComputedStyle(node).color);
    const [low = 0, high = 0] = [luminance(text), luminance(background)].sort((a, b) => a - b);
    return (high + 0.05) / (low + 0.05);
  });
}

async function expectReadable(page: Page, notice: Locator) {
  await expect(notice).toBeVisible();
  expect(await contrast(notice)).toBeGreaterThanOrEqual(4.5);
  const sideways = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth,
  );
  expect(sideways).toBe(false);
}

for (const language of ["tr", "en"] as const) {
  for (const colorScheme of ["light", "dark"] as const) {
    test(`says an external AI service reads the text, wherever it is typed (${language}, ${colorScheme})`, async ({
      page,
    }) => {
      await page.emulateMedia({ colorScheme });
      await page.setViewportSize({ width: 320, height: 740 });
      await page.route("**/api/tickets", (route) => route.fulfill({ json: VAGUE }));
      await page.goto("/");
      await page.getByRole("button", { name: language, exact: true }).click();

      // The start screen: read out with the input box, before anything is sent.
      const input = page.getByRole("textbox");
      await expectReadable(page, page.getByText(NOTICE[language]));
      await expect(input).toHaveAccessibleDescription(NOTICE[language]);

      await input.fill("yardım");
      await input.press("Enter");

      // A started chat: the added details and the next message both go to the model too.
      const boxes = page.getByRole("textbox");
      await expect(boxes).toHaveCount(2);
      for (const box of await boxes.all()) {
        await expect(box).toHaveAccessibleDescription(NOTICE[language]);
      }
      const notices = page.getByText(NOTICE[language]);
      await expect(notices).toHaveCount(2);
      for (const notice of await notices.all()) await expectReadable(page, notice);
      await expect(page.locator("body")).not.toContainText(/google|gemini/i);
    });
  }
}
