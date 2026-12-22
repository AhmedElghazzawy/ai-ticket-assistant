// When something goes wrong, the page says what happened and nothing the person wrote is lost.
import { expect, type Page, test } from "@playwright/test";
import type { Staff, StoredTicket } from "../src/client/types.gen";

const OFFICER: Staff = {
  id: 2,
  email: "ayse@bilecik.edu.tr",
  name: "Ayşe",
  role: "staff",
  office: "fees",
  demo: false,
};

const TICKET: StoredTicket = {
  id: 42,
  created_at: "2026-11-14T10:00:00Z",
  language: "tr",
  text: "İade ne zaman yatar?",
  category: "billing",
  priority: "medium",
  escalate: false,
  ai_reason: "Fee refund question.",
  office: "fees",
  auto_send: false,
  reasons: [{ code: "not_covered" }],
  top_score: 0.71,
  draft: "",
  covered: false,
  sources: [],
  general_help: "",
  status: "open",
  final_reply: null,
  handled_at: null,
  demo: false,
  feedback: null,
  human_requested_at: null,
};

async function openStaffTicket(page: Page, reassignStatus: number) {
  let moved = false;
  await page.route("**/api/auth/me", (route) => route.fulfill({ json: OFFICER }));
  await page.route("**/api/staff/tickets?*", (route) => route.fulfill({ json: [TICKET] }));
  await page.route("**/api/staff/tickets/42/history", (route) => route.fulfill({ json: [] }));
  await page.route("**/api/staff/tickets/42", (route) => {
    if (route.request().method() === "PATCH") {
      moved = reassignStatus === 200;
      return route.fulfill({ status: reassignStatus, json: { ...TICKET, office: "it" } });
    }
    return moved // another office's ticket: the server answers as if it did not exist
      ? route.fulfill({ status: 404, json: { detail: "No such ticket" } })
      : route.fulfill({ json: TICKET });
  });
  await page.goto("/staff/tickets/42");
  await page.getByRole("combobox", { name: "Birimi değiştir" }).click();
  await page.getByRole("option", { name: /Bilgi İşlem/ }).click();
}

test("a failed question can be asked again without typing it again", async ({ page }) => {
  const asked: string[] = [];
  await page.route("**/api/tickets", (route) => {
    asked.push(route.request().postDataJSON().text);
    return route.fulfill({ status: 503, json: { detail: "busy" } });
  });
  await page.goto("/");
  await page.getByRole("textbox").fill("Sınav programı nerede?");
  await page.getByRole("textbox").press("Enter");
  await expect(page.getByRole("alert")).toContainText("Şu anda cevap veremiyoruz");
  await page.getByRole("button", { name: "Tekrar dene" }).click();
  await expect.poll(() => asked).toEqual(["Sınav programı nerede?", "Sınav programı nerede?"]);
  await expect(page.getByText("Sınav programı nerede?")).toHaveCount(1); // the same turn, not a copy
});

for (const [status, message] of [
  [503, "Durum şu anda alınamadı"],
  [404, "Bu talep artık görüntülenemiyor"],
] as const) {
  test(`my tickets tells a busy server from a removed ticket (${status})`, async ({ page }) => {
    await page.addInitScript(() =>
      localStorage.setItem(
        "my-tickets",
        JSON.stringify([
          { id: 42, code: "x", question: "Harç?", createdAt: "2026-11-14T10:00:00Z" },
        ]),
      ),
    );
    await page.route("**/api/tickets/lookup", (route) =>
      route.fulfill({ status, json: { detail: "x" } }),
    );
    await page.goto("/my-tickets");
    await expect(page.getByText(message)).toBeVisible();
  });
}

test("staff are told when a ticket could not be moved", async ({ page }) => {
  await openStaffTicket(page, 500);
  await expect(page.getByText("Talep aktarılamadı")).toBeVisible();
  await expect(page).toHaveURL(/\/staff\/tickets\/42$/);
});

test("after moving a ticket away, office staff return to their queue", async ({ page }) => {
  await openStaffTicket(page, 200);
  await expect(page.getByText("Talep aktarıldı")).toBeVisible();
  await expect(page).toHaveURL(/\/staff$/);
});

test.describe("search in an English browser", () => {
  test.use({ locale: "en-GB" });
  for (const words of ["iade", "İADE", "YATAR"]) {
    test(`"${words}" finds the Turkish ticket`, async ({ page }) => {
      await page.route("**/api/auth/me", (route) => route.fulfill({ json: OFFICER }));
      await page.route("**/api/staff/tickets?*", (route) => route.fulfill({ json: [TICKET] }));
      await page.goto("/staff");
      await page.getByRole("textbox", { name: "Taleplerde ara…" }).fill(words);
      await expect(page.getByText(TICKET.text)).toBeVisible();
      await page.getByRole("textbox", { name: "Taleplerde ara…" }).fill("burs");
      await expect(page.getByText(TICKET.text)).toBeHidden();
    });
  }
});

test("an unknown address offers the way back", async ({ page }) => {
  await page.goto("/no-such-page");
  await expect(page.getByRole("heading", { name: "Sayfa bulunamadı" })).toBeVisible();
  await page.getByRole("link", { name: "Ana sayfaya dön" }).click();
  await expect(page).toHaveURL(/\/$/);
});
