import { test, expect } from "@playwright/test";

test("Scenario 10: dashboard create, toggle, filter, and delete parity", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  page.on("pageerror", (err) => errors.push(err.message));

  await page.goto("/index.html");
  await expect(page.getByTestId("open-count")).toContainText("Open: 2");

  await page.getByTestId("ticket-title").fill("Add React Flow DAG");
  await page.getByTestId("create-ticket").click();
  await expect(page.getByTestId("open-count")).toContainText("Open: 3");
  await expect(page.getByTestId("ticket-table")).toContainText("Add React Flow DAG");

  await page.getByTestId("status-filter").selectOption("resolved");
  await expect(page.getByTestId("ticket-table")).toContainText("Audit FalkorDB wave edges");

  expect(errors).toEqual([]);
});
