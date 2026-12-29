import { expect, test, type Page } from "@playwright/test";

async function onboard(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Create an account" }).click();
  await page.getByLabel("Email").fill(`e2e-${Date.now()}@example.com`);
  await page.getByLabel("Password").fill("long-enough-password");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel(/Alex Morgan/).check();
  await page.getByRole("button", { name: "Start finding jobs" }).click();
  await expect(page.getByRole("heading", { name: "Job inbox" })).toBeVisible();
}
const openDraft = async (page: Page) => {
  await page.getByRole("link", { name: "Review proposal" }).first().click();
  await expect(page.getByRole("heading", { name: "Proposal studio" })).toBeVisible();
};
const outage = (page: Page, on: boolean) => page.request.post(`http://127.0.0.1:8081/admin/down/${on}`, { headers: { Authorization: "Bearer dev-gigsim-token" } });

test("onboarding fills the inbox with analysed jobs", async ({ page }) => {
  await onboard(page);
  await expect(page.getByRole("link", { name: "Review proposal" }).first()).toBeVisible();
  await page.getByRole("button", { name: "Skipped" }).click();
  await expect(page.getByText(/High risk/).first()).toBeVisible();
});

test("a claim shows its evidence, approval survives a refresh and submits", async ({ page }) => {
  await onboard(page);
  await openDraft(page);
  const claim = page.getByTestId("claim").first();
  await claim.hover();
  await expect(claim.getByRole("tooltip")).toContainText("supported");
  await page.reload();
  await page.getByRole("button", { name: "Approve and submit" }).click();
  await expect(page.getByText("Approved. GigBid is sending it now.")).toBeVisible();
  await expect(page.locator(".badge").first()).toHaveText(/Submitted|Viewed|Replied|Lost/);
});

test("rejecting needs a reason and shows it in analytics", async ({ page }) => {
  await onboard(page);
  await openDraft(page);
  await page.getByRole("button", { name: "Reject" }).click();
  await expect(page.getByRole("button", { name: "Confirm rejection" })).toBeDisabled();
  await page.getByLabel("Why do you reject it?").fill("Price too low");
  await page.getByRole("button", { name: "Confirm rejection" }).click();
  await expect(page.getByText("Rejected. Nothing was sent.")).toBeVisible();
  await page.getByRole("link", { name: "Analytics" }).click();
  await expect(page.getByText("Price too low (1)")).toBeVisible();
});

test("an edited draft is checked again before it is sent", async ({ page }) => {
  await onboard(page);
  await openDraft(page);
  const url = page.url();
  await page.getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("Cover letter text").fill("I will start with your data. I guarantee success. Write to me at me@example.com today.");
  await page.getByRole("button", { name: "Save edit and submit" }).click();
  await expect(page.getByText("Approved. GigBid is sending it now.")).toBeVisible();
  await expect(page.locator(".badge").first()).toHaveText(/Submitted|Viewed|Replied|Lost/);
  await page.goto(url);
  await expect(page.locator(".letter").first()).toContainText("I will start with your data.");
  await expect(page.locator(".letter").first()).not.toContainText(/guarantee|me@example.com/);
});

test("an outage shows a banner and clears by itself", async ({ page }) => {
  await onboard(page);
  try {
    await outage(page, true);
    await expect(page.getByText("Marketplace unavailable.")).toBeVisible();
  } finally {
    await outage(page, false);
  }
  await expect(page.getByText("Marketplace unavailable.")).toBeHidden();
});

test("the run viewer shows every node, also on a phone", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 800 });
  await onboard(page);
  await expect(page.getByRole("link", { name: "Review proposal" }).first()).toBeVisible();
  await page.getByRole("link", { name: "Agent runs" }).click();
  await page.locator("tr", { hasText: "Needs your approval" }).first().getByRole("link").click();
  for (const node of ["analyst", "risk", "fit", "critic", "compliance"]) await expect(page.locator(".timeline b", { hasText: new RegExp(`^${node}$`) }).first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1)).toBe(true);
});
