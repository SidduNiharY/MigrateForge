import { expect, test } from "@playwright/test";

test.describe("MigrateForge War-Room Studio Smoke", () => {
  test("renders War-Room Studio, Wizard, Provider Guard, Wave DAG, Screenshots, and HITL actions", async ({
    page,
  }) => {
    await page.goto("/");

    // Studio Header & Provider Bar
    await expect(page.getByText("MigrateForge")).toBeVisible();
    await expect(page.getByTestId("provider-privacy-bar")).toBeVisible();
    await expect(page.getByTestId("provider-badge-ollama")).toBeVisible();

    // Verify restricted clearance auto-fallback notice appears
    await page
      .getByLabel("Persona clearance level")
      .selectOption("restricted");
    await expect(page.getByTestId("restricted-clearance-notice")).toBeVisible();

    // Verify Wave DAG & Code Diff Viewer
    await expect(page.getByTestId("wave-dag-canvas")).toBeVisible();
    await expect(page.getByTestId("code-diff-viewer")).toBeVisible();

    if (process.env.PLAYWRIGHT_SCREENSHOT_PATH) {
      await page.setViewportSize({ width: 1440, height: 900 });
      await page.screenshot({
        path: process.env.PLAYWRIGHT_SCREENSHOT_PATH,
        fullPage: false,
      });
    }

    // Switch to Screenshots tab & toggle desktop/mobile
    await page.getByTestId("inspector-tab-screenshots").click();
    await expect(page.getByTestId("screenshot-comparator")).toBeVisible();
    await page.getByTestId("viewport-mobile-btn").click();
    await expect(page.getByTestId("visual-diff-score-badge")).toContainText(
      "2.4%",
    );

    // Switch to Deprecation Hits & Metrics tabs
    await page.getByTestId("inspector-tab-hits").click();
    await expect(page.getByTestId("deprecation-hits-table")).toBeVisible();
    await page.getByTestId("inspector-tab-metrics").click();
    await expect(page.getByTestId("metrics-cost-charts")).toBeVisible();

    // Approve Wave 3 via HITL bar
    await expect(page.getByTestId("hitl-approve-btn")).toBeEnabled();
    await page.getByTestId("hitl-approve-btn").click();

    // Open Migration Configurator Wizard Modal
    await page.getByTestId("open-wizard-modal-btn").click();
    await expect(page.getByTestId("migration-wizard-form")).toBeVisible();
    await expect(page.getByTestId("scenario-card-scenario-01")).toBeVisible();
    await expect(page.getByTestId("scenario-card-scenario-08")).toBeVisible();
  });
});
