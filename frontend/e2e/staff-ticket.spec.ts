// The staff ticket page with the API faked: the history shows who did what.
import { expect, test } from "@playwright/test";
import type { Staff, StoredTicket, TicketEvent } from "../src/client/types.gen";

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
  created_at: "2026-11-14T10:00:00Z",
  language: "tr",
  text: "Harç iadesi alabilir miyim?",
  category: "billing",
  priority: "medium",
  escalate: false,
  ai_reason: "Fee refund question.",
  office: "it",
  auto_send: false,
  reasons: [{ code: "not_covered" }],
  top_score: 0.71,
  draft: "Taslak cevap.",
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

const HISTORY: TicketEvent[] = [
  {
    at: "2026-11-14T10:00:00Z",
    kind: "created",
    staff_name: null,
    from_office: null,
    to_office: "fees",
  },
  {
    at: "2026-11-14T10:05:00Z",
    kind: "reassigned",
    staff_name: "Ayşe",
    from_office: "fees",
    to_office: "it",
  },
];

test("the staff ticket page shows who moved the ticket and where", async ({ page }) => {
  await page.route("**/api/auth/me", (route) => route.fulfill({ json: ADMIN }));
  await page.route("**/api/staff/tickets?*", (route) => route.fulfill({ json: [TICKET] }));
  await page.route("**/api/staff/tickets/42", (route) => route.fulfill({ json: TICKET }));
  await page.route("**/api/staff/tickets/42/history", (route) => route.fulfill({ json: HISTORY }));
  await page.goto("/staff/tickets/42");
  await expect(page.getByText("Geçmiş")).toBeVisible();
  await expect(page.getByText("Talep oluşturuldu")).toBeVisible();
  await expect(page.getByText(/Başka birime aktarıldı: .*Harçlar.* → Bilgi İşlem/)).toBeVisible();
  await expect(page.getByText(/^Ayşe · /)).toBeVisible();
});

test("staff see that a source is a university web page, not a checked document", async ({
  page,
}) => {
  const withPage: StoredTicket = {
    ...TICKET,
    reasons: [{ code: "web_source" }],
    sources: [
      {
        id: "web#1",
        title: "Yatay geçiş ile kayıt silme",
        section: "Yatay geçiş ile kayıt silme",
        source: "bilecik.edu.tr (web page, not checked by helpdesk staff)",
        url: "https://bilecik.edu.tr/ogrenciisleri/Icerik/x",
        web: true,
      },
    ],
  };
  await page.route("**/api/auth/me", (route) => route.fulfill({ json: ADMIN }));
  await page.route("**/api/staff/tickets?*", (route) => route.fulfill({ json: [withPage] }));
  await page.route("**/api/staff/tickets/42", (route) => route.fulfill({ json: withPage }));
  await page.route("**/api/staff/tickets/42/history", (route) => route.fulfill({ json: HISTORY }));
  await page.goto("/staff/tickets/42");
  await expect(page.getByText("Üniversite web sayfası · personel kontrol etmedi")).toBeVisible();
  await expect(page.getByText(/sitesindeki bir sayfaya dayanıyor/)).toBeVisible(); // the reason
});

for (const [language, send, note] of [
  [
    "tr",
    "Cevabı gönder",
    "Talep kapatıldı. Öğrenci cevabınızı, talebi gönderdiği tarayıcıda Taleplerim sayfasında görebilir.",
  ],
  [
    "en",
    "Send reply",
    "The ticket is closed. The student can read your reply under My tickets, in the browser they sent it from.",
  ],
] as const) {
  test(`after replying, staff read where the student sees it (${language})`, async ({ page }) => {
    await page.addInitScript((value) => localStorage.setItem("language", value), language);
    await page.route("**/api/auth/me", (route) => route.fulfill({ json: ADMIN }));
    await page.route("**/api/staff/tickets?*", (route) => route.fulfill({ json: [TICKET] }));
    await page.route("**/api/staff/tickets/42", (route) => route.fulfill({ json: TICKET }));
    await page.route("**/api/staff/tickets/42/history", (route) =>
      route.fulfill({ json: HISTORY }),
    );
    await page.route("**/api/staff/tickets/42/reply", (route) =>
      route.fulfill({ json: { ...TICKET, status: "handled", final_reply: "Cevap." } }),
    );
    await page.goto("/staff/tickets/42");
    await page.getByRole("textbox").fill("Cevap.");
    await page.getByRole("button", { name: send }).click();
    await expect(page.getByText(note)).toBeVisible();
  });
}

test("the Turkish staff ticket page has Turkish words and decimals", async ({ page }) => {
  const ticket: StoredTicket = {
    ...TICKET,
    reasons: [{ code: "escalation" }, { code: "weak_match", score: 0.61, min: 0.65 }],
    general_help: "Dekontunuzu saklayın.",
  };
  await page.route("**/api/auth/me", (route) => route.fulfill({ json: ADMIN }));
  await page.route("**/api/staff/tickets?*", (route) => route.fulfill({ json: [ticket] }));
  await page.route("**/api/staff/tickets/42", (route) => route.fulfill({ json: ticket }));
  await page.route("**/api/staff/tickets/42/history", (route) => route.fulfill({ json: HISTORY }));
  await page.goto("/staff/tickets/42");
  await expect(page.getByText("Belge eşleşmesi zayıf (0,610 < 0,650).")).toBeVisible();
  await expect(
    page.getByText("İnsan incelemesi kuralı geçerli: bu talebi bir personel yanıtlamalı."),
  ).toBeVisible();
  await expect(page.getByRole("main")).not.toContainText(/escalat|yükseltme/i);
});

// The longest office name, at the widths of a small phone and a laptop.
for (const [language, office, label] of [
  ["tr", "Öğrenci İşleri, İstatistik Disiplin ve Harçlar Şube Müdürlüğü", "Birimi değiştir"],
  ["en", "Student Affairs, Fees Office (Harçlar Şube Müdürlüğü)", "Reassign office"],
] as const) {
  for (const width of [320, 390, 1024, 1280]) {
    test(`the office picker shows the whole name (${language}, ${width} px)`, async ({ page }) => {
      await page.setViewportSize({ width, height: 800 });
      await page.addInitScript((value) => localStorage.setItem("language", value), language);
      const ticket: StoredTicket = { ...TICKET, office: "fees" };
      await page.route("**/api/auth/me", (route) => route.fulfill({ json: ADMIN }));
      await page.route("**/api/staff/tickets?*", (route) => route.fulfill({ json: [ticket] }));
      await page.route("**/api/staff/tickets/42", (route) => route.fulfill({ json: ticket }));
      await page.route("**/api/staff/tickets/42/history", (route) =>
        route.fulfill({ json: HISTORY }),
      );
      await page.goto("/staff/tickets/42");
      const value = page.getByRole("combobox", { name: label }).getByText(office);
      await expect(value).toBeVisible();
      const cut = await value.evaluate(
        (node) => node.scrollWidth > node.clientWidth || node.scrollHeight > node.clientHeight,
      );
      expect(cut).toBe(false);
      const box = await value.boundingBox();
      const picker = await page.getByRole("combobox", { name: label }).boundingBox();
      expect((box?.y ?? 0) + (box?.height ?? 999)).toBeLessThanOrEqual(
        (picker?.y ?? 0) + (picker?.height ?? 0),
      );
    });
  }
}
