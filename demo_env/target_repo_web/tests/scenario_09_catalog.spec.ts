import { test, expect } from "@playwright/test";

test("Scenario 09: catalog filtering and detail route parity", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  page.on("pageerror", (err) => errors.push(err.message));

  await page.goto("/catalog.html");
  await expect(page.getByTestId("catalog-list")).toContainText("Rust tree-sitter");

  await page.getByTestId("level-filter").selectOption("intermediate");
  await expect(page.getByTestId("catalog-list")).toContainText("Pydantic V2");

  await page.getByTestId("detail-pydantic-v2").click();
  await expect(page.getByTestId("detail-view")).toContainText("Migrating Services to Pydantic V2");

  expect(errors).toEqual([]);
});
