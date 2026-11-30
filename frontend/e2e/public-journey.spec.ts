import { expect, test } from "@playwright/test";

test("visitor can reach the account creation form", async ({ page }) => {
  const response = await page.goto("/");

  expect(response).not.toBeNull();
  expect(response?.headers()["content-security-policy"]).toContain(
    "frame-ancestors 'none'",
  );
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.getByRole("link", { name: "Get started" }).click();
  await expect(page).toHaveURL(/\/register$/);
  await expect(page.getByRole("heading", { name: "Get started as a" })).toBeVisible();
  await page.getByRole("button", { name: /Candidate/ }).click();
  await expect(
    page.getByRole("heading", { name: "Create your candidate account" }),
  ).toBeVisible();
  await expect(page.getByLabel("Email address")).toBeVisible();
  const password = page.getByLabel(/Password/);
  await expect(password).toBeVisible();
  await expect(password).toHaveAttribute("minlength", "8");
  await expect(password).toHaveAttribute(
    "pattern",
    "(?=.*[A-Z])(?=.*[0-9])(?=.*[^A-Za-z0-9\\s]).{8,128}",
  );
  await expect(page.getByText("Use at least 12 characters.")).toHaveCount(0);
});

test("referrer signup clearly requires a company email", async ({ page }) => {
  await page.goto("/register");
  await page.getByRole("button", { name: /Referrer/ }).click();

  await expect(
    page.getByRole("heading", { name: "Create your referrer account" }),
  ).toBeVisible();
  await expect(page.getByLabel("Company email address")).toHaveAttribute(
    "placeholder",
    "you@company.com",
  );
  await expect(page.getByText(/company-issued email address/i)).toBeVisible();
});

test("auth skip link is keyboard reachable and moves focus to main content", async ({
  page,
}) => {
  await page.goto("/login");
  const skipLink = page.getByRole("link", { name: "Skip to content" });

  await page.keyboard.press("Tab");
  await expect(skipLink).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator("#auth-content")).toBeFocused();
});
