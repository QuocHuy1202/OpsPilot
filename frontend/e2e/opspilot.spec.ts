import { expect, test } from "@playwright/test";

const EMAIL = process.env.E2E_EMAIL || "investigator@opspilot.local";
const PASSWORD = process.env.E2E_PASSWORD || "";
const SCREENSHOT_DIR = process.env.E2E_SCREENSHOT_DIR || "./e2e-screenshots";

test.describe("OpsPilot Phase 14 End-to-End Browser Suite", () => {
  test("login, assistant, monitoring, notifications, agent studio, approvals, and themes", async ({
    page,
  }) => {
    test.skip(!PASSWORD, "E2E_PASSWORD env var is required to authenticate against live API");

    await page.goto("/login");
    await expect(page.getByRole("heading", { name: /Sign in to your workspace/i })).toBeVisible();
    await page.getByLabel(/Email/i).fill(EMAIL);
    await page.getByLabel(/Password/i).fill(PASSWORD);
    await page.getByRole("button", { name: /Sign in/i }).click();

    await expect(page).toHaveURL(/\/$/);
    await page.screenshot({ path: `${SCREENSHOT_DIR}/01-dashboard.png` });

    // Assistant Page
    await page.getByRole("link", { name: /AI Assistant/i }).click();
    await expect(page).toHaveURL(/\/assistant/);
    await page.getByRole("button", { name: /New Conversation/i }).click();

    const input = page.getByPlaceholder(/Ask OpsPilot to check health/i);
    await input.fill("Check health of orders-api-sandbox");
    await page.getByRole("button", { name: /^Send$/i }).click();
    await expect(page.getByText(/Executed `check_service_health`/i)).toBeVisible({
      timeout: 15_000,
    });
    await page.screenshot({ path: `${SCREENSHOT_DIR}/02-assistant-health.png` });

    // Persistence across reload
    await page.reload();
    await expect(page.getByText(/Executed `check_service_health`/i)).toBeVisible({
      timeout: 10_000,
    });

    // Runtime waiting state in antigravity_interactive
    await page.getByLabel("Execution runtime").selectOption("antigravity_interactive");
    await page
      .getByPlaceholder(/Ask OpsPilot to check health/i)
      .fill("Investigate why orders-api-sandbox is slow");
    await page.getByRole("button", { name: /^Send$/i }).click();
    await expect(page.getByText(/Waiting for Antigravity MCP/i)).toBeVisible({ timeout: 15_000 });
    await page.screenshot({ path: `${SCREENSHOT_DIR}/03-assistant-waiting.png` });

    // Monitoring Center & Notification Bell
    await page.getByRole("link", { name: /Monitoring/i }).click();
    await expect(page).toHaveURL(/\/monitoring/);
    await expect(page.getByText(/Proactive Monitoring, Alerts/i)).toBeVisible();
    await page.screenshot({ path: `${SCREENSHOT_DIR}/04-monitoring.png` });

    await page.getByRole("button", { name: "Notifications" }).click();
    await expect(page.getByText("Notifications", { exact: true })).toBeVisible();

    // Investigations, Agent Studio, Approvals
    await page.getByRole("link", { name: /Investigations/i }).click();
    await expect(page).toHaveURL(/\/investigations/);
    await page.screenshot({ path: `${SCREENSHOT_DIR}/05-investigations.png` });

    await page.getByRole("link", { name: /Agent Studio/i }).click();
    await expect(page).toHaveURL(/\/agent-studio/);
    await page.screenshot({ path: `${SCREENSHOT_DIR}/06-agent-studio.png` });

    await page.getByRole("link", { name: /Approvals/i }).click();
    await expect(page).toHaveURL(/\/approvals/);

    // Theme toggle & responsive viewport
    await page.getByRole("button", { name: "Toggle color theme" }).click();
    await page.setViewportSize({ width: 390, height: 844 });
    await page.screenshot({ path: `${SCREENSHOT_DIR}/07-mobile-light.png` });
  });
});
