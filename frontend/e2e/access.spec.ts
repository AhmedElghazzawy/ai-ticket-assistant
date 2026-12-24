// Keyboard, screen reader and touch: what a student needs besides what the page looks like.
import { expect, type Page, test } from "@playwright/test";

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
