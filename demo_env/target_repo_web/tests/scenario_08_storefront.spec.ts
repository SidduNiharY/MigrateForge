import { test, expect } from "@playwright/test";

test("Scenario 08: storefront filter, add to cart, and checkout parity", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  page.on("pageerror", (err) => errors.push(err.message));

  await page.goto("/products.html");
  await page.getByTestId("category-filter").selectOption("keyboards");
  await expect(page.getByTestId("product-grid")).toContainText("Mechanical");

  await page.getByTestId("add-kb-1").click();
  await expect(page.getByTestId("cart-count")).toHaveText("1");

  await page.goto("/cart.html");
  await expect(page.getByTestId("cart-total")).toContainText("$149.00");
  await page.getByTestId("checkout-btn").click();
  await expect(page.getByTestId("checkout-message")).toContainText("Order placed");

  expect(errors).toEqual([]);
});
