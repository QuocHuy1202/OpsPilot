import { expect, test } from "@playwright/test";

const EMAIL = process.env.E2E_EMAIL || "investigator@opspilot.local";
const PASSWORD = process.env.E2E_PASSWORD || "";
const SCREENSHOT_DIR = process.env.E2E_SCREENSHOT_DIR || "./e2e-screenshots";

test.describe("OpsPilot Redesigned UI & i18n End-to-End Suite", () => {
  test("login, EN/VI switch, assistant landing, overview, services, monitoring, tasks, reports, themes, mobile", async ({
    page,
  }) => {
    test.skip(!PASSWORD, "E2E_PASSWORD env var is required to authenticate against live API");

    await page.goto("/login");
    // Switch to English first for consistent assertions, then test Vietnamese switch
    await page.getByRole("button", { name: "EN", exact: true }).click();
    await expect(page.getByRole("heading", { name: /Sign in to OpsPilot/i })).toBeVisible();
    await page.getByLabel(/Email/i).fill(EMAIL);
    await page.getByLabel(/Password/i).fill(PASSWORD);
    await page.getByRole("button", { name: /Sign in/i }).click();

    // Primary landing page is now AI Assistant ("/")
    await expect(page).toHaveURL(/\/$/);
    // Dismiss onboarding modal if shown
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible({ timeout: 5000 });
    await dialog.getByRole("button", { name: /Skip guide|Bỏ qua hướng dẫn/i }).last().click();
    await expect(dialog).toBeHidden();
    await page.getByRole("button", { name: /New conversation/i }).click();
    await expect(page.getByText(/How can I help your operations today/i)).toBeVisible();
    await page.screenshot({ path: `${SCREENSHOT_DIR}/after-01-assistant-en.png` });

    // Test Vietnamese greeting ("xin chao") in default Antigravity Interactive mode -> waits for Antigravity AI via MCP
    await page.getByRole("button", { name: "VI", exact: true }).click();
    await expect(page.getByText(/Hôm nay tôi có thể giúp gì/i)).toBeVisible();
    await page.screenshot({ path: `${SCREENSHOT_DIR}/after-02-assistant-vi.png` });

    await page.getByPlaceholder(/Nhập câu hỏi/i).fill("xin chao");
    await page.getByRole("button", { name: /^Gửi$/i }).click();
    await expect(page.getByText(/Đang chờ Antigravity AI/i)).toBeVisible({ timeout: 15_000 });

    // Switch to deterministic_test for immediate offline NLU & tool synthesis checks
    await page.getByLabel("Execution runtime").selectOption("deterministic_test");

    await page.getByPlaceholder(/Nhập câu hỏi/i).fill("xin chao");
    await page.getByRole("button", { name: /^Gửi$/i }).click();
    await expect(page.getByText(/Xin chào! Tôi là OpsPilot/i)).toBeVisible({ timeout: 15_000 });

    await page.getByPlaceholder(/Nhập câu hỏi/i).fill("kiểm tra hệ thống xem có ổn không");
    await page.getByRole("button", { name: /^Gửi$/i }).click();
    await expect(page.getByText(/Đã kiểm tra sức khỏe cho/i)).toBeVisible({ timeout: 15_000 });
    await page.screenshot({ path: `${SCREENSHOT_DIR}/after-03-assistant-vi-health.png` });

    // Overview Dashboard (switch back to EN for English link assertions)
    await page.getByRole("button", { name: "EN", exact: true }).click();
    await page.getByRole("link", { name: /Overview/i }).click();
    await expect(page).toHaveURL(/\/overview/);
    await expect(page.getByRole("heading", { name: /System Overview/i })).toBeVisible();
    await page.screenshot({ path: `${SCREENSHOT_DIR}/after-04-overview.png` });

    // Services, Monitoring, Scheduled Tasks, Reports
    await page.getByRole("link", { name: /Services/i }).click();
    await expect(page).toHaveURL(/\/services/);
    await page.screenshot({ path: `${SCREENSHOT_DIR}/after-05-services.png` });

    await page.getByRole("link", { name: /Monitoring/i }).click();
    await expect(page).toHaveURL(/\/monitoring/);
    await page.screenshot({ path: `${SCREENSHOT_DIR}/after-06-monitoring.png` });

    await page.getByRole("link", { name: /Scheduled Tasks/i }).click();
    await expect(page).toHaveURL(/\/scheduled-tasks/);

    await page.getByRole("link", { name: /Reports/i }).click();
    await expect(page).toHaveURL(/\/reports/);

    // Light theme + Vietnamese + Mobile 390x844
    await page.getByRole("button", { name: "VI", exact: true }).click();
    await page.getByRole("button", { name: "Toggle color theme" }).click();
    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({ path: `${SCREENSHOT_DIR}/after-07-mobile-light-vi.png` });
  });
});
