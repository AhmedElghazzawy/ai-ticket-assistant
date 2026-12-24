// Where the chat scrolls: an answer is read from its start, and the waiting card stays in sight.
// The API is faked.
import { expect, type Page, test } from "@playwright/test";
import type { TicketOut } from "../src/lib/types";

const HEADER = 56; // the sticky header's height in px
const LONG = Array(90).fill("Mazeret sınavı için bölümünüze yedi gün içinde başvurun.").join(" ");
const WAITING = "Yapay zekâ talebiniz üzerinde çalışıyor";

const ANSWER: TicketOut = {
  ticket_id: 42,
  category: "academic_records",
  priority: "low",
  office: "student_affairs",
  office_contact: {
    phone: "0228 214 10 71",
    email: "ogrenciisleri@bilecik.edu.tr",
    source: "https://bilecik.edu.tr/ogrenciisleri",
  },
  auto_send: true,
  first_help: false,
  reply: LONG,
  sources: [],
  general_help: null,
  follow_up: null,
  emergency: false,
  access_code: "secret-code-1234567890",
  reasons: [],
  top_score: 0.78,
  min_score: 0.65,
};

/** Answers wait until the test releases them, so the waiting state can be looked at. */
async function heldApi(page: Page) {
  const waiting: ((response: { status?: number; json: unknown }) => void)[] = [];
  await page.route("**/api/tickets", async (route) => {
    const response = await new Promise<{ status?: number; json: unknown }>((done) =>
      waiting.push(done),
    );
    await route.fulfill(response);
  });
  await page.goto("/");
  return async (json: unknown = ANSWER, status = 200) => {
    await expect.poll(() => waiting.length).toBeGreaterThan(0);
    waiting.shift()?.({ status, json });
  };
}

async function ask(page: Page, question: string) {
  await page.getByRole("textbox").last().fill(question);
  await page.getByRole("textbox").last().press("Enter");
}

/** Waits for scrolling to end: a smooth scroll passes through the right place on its way. */
async function settle(page: Page) {
  await page.evaluate(
    () =>
      new Promise<void>((done) => {
        let last = -1;
        let still = 0;
        const check = () => {
          still = window.scrollY === last ? still + 1 : 0;
          last = window.scrollY;
          if (still > 20) done();
          else requestAnimationFrame(check);
        };
        check();
      }),
  );
}

/** The whole waiting card is on screen, not behind the input box that sticks to the bottom. */
async function expectWaitingCardInSight(page: Page) {
  const card = page.getByText(WAITING, { exact: true }).last().locator("xpath=../..");
  await expect(card).toBeInViewport({ ratio: 1 });
  await settle(page);
  const cardBox = await card.boundingBox();
  const inputBox = await page.getByRole("textbox").last().boundingBox();
  expect((cardBox?.y ?? 9999) + (cardBox?.height ?? 0)).toBeLessThanOrEqual(inputBox?.y ?? 0);
}

/** The question starts just below the header. */
async function expectAtTheTop(page: Page, question: string) {
  await settle(page);
  const top = (await page.getByRole("main").getByText(question).boundingBox())?.y ?? -1;
  expect(top).toBeGreaterThanOrEqual(HEADER);
  expect(top).toBeLessThan(HEADER + 40);
}

test("each answer is shown from the start of its question", async ({ page }) => {
  const release = await heldApi(page);
  for (const question of ["Birinci sorum: sınava giremedim.", "İkinci sorum: raporum var."]) {
    await ask(page, question);
    await expectWaitingCardInSight(page);
    await release();
    await expect(page.getByText("Talep no #42")).toHaveCount(
      question.startsWith("Birinci") ? 1 : 2,
    );
    await expectAtTheTop(page, question);
  }
});

test("a failed long question is shown from its start, and so is the answer after trying again", async ({
  page,
}) => {
  const release = await heldApi(page);
  const question = `Uzun sorum: ${"sınav günü hastaydım ve raporum var. ".repeat(50)}`.trim();
  await ask(page, question);
  await release({ detail: "busy" }, 503);
  await expectAtTheTop(page, question);
  await page.getByRole("button", { name: "Tekrar dene" }).click();
  await expectWaitingCardInSight(page);
  await release();
  await expect(page.getByText("Talep no #42")).toBeVisible();
  await expectAtTheTop(page, question);
});

test("the answer that replaces the follow-up question is shown from its start", async ({
  page,
}) => {
  await page.route("**/api/tickets/42/details", (route) => route.fulfill({ json: ANSWER }));
  const release = await heldApi(page);
  await ask(page, "Sistem açılmıyor.");
  await release({
    ...ANSWER,
    auto_send: false,
    reply: null,
    general_help: LONG,
    follow_up: "Hangi sistem?",
  });
  await page.getByRole("textbox", { name: "Cevabınızı buraya yazın" }).fill("OBS");
  await page.getByRole("button", { name: "Cevabı gönder" }).click();
  await expect(page.getByText("Resmî belgelere dayanarak yanıtlandı")).toBeVisible();
  await expectAtTheTop(page, "Sistem açılmıyor.");
});

test("an arriving answer leaves the typing student alone, without motion if they ask so", async ({
  page,
}) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.addInitScript(() => {
    const scroll = Element.prototype.scrollIntoView;
    const behaviors: string[] = [];
    Object.assign(window, { behaviors });
    Element.prototype.scrollIntoView = function (options) {
      behaviors.push(typeof options === "object" ? (options.behavior ?? "auto") : "auto");
      scroll.call(this, options);
    };
  });
  const release = await heldApi(page);
  await ask(page, "Birinci sorum.");
  const composer = page.getByRole("textbox");
  await composer.click();
  await composer.pressSequentially("yeni bir şey");
  await release();
  await expect(page.getByText("Talep no #42")).toBeVisible();
  await expectAtTheTop(page, "Birinci sorum.");
  await expect(composer).toBeFocused();
  await expect(composer).toHaveValue("yeni bir şey");
  const behaviors = await page.evaluate(
    () => (window as unknown as { behaviors: string[] }).behaviors,
  );
  expect(behaviors.length).toBeGreaterThan(0);
  expect(behaviors).not.toContain("smooth");
});
