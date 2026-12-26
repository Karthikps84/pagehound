import { expect, test, type Page } from "@playwright/test";
import path from "node:path";

const PDF = path.join(__dirname, "orchard.pdf");

async function upload(page: Page, file: string) {
  await page.goto("/");
  await expect(page.getByText("Upload a document to start")).toBeVisible();
  await page.locator("input[type=file][multiple]").setInputFiles(file);
  await expect(page.getByText("indexed: orchard.pdf")).toBeVisible();
  await page.getByTitle("Close").click(); // the file list opens after an upload
}

async function ask(page: Page, question: string) {
  await page.getByPlaceholder("Ask a question…").fill(question);
  await page.getByRole("button", { name: "Send" }).click();
}

// Nothing may stick out sideways or sit below the screen, or a phone cannot reach it.
async function expectFitsTheScreen(page: Page) {
  const size = page.viewportSize()!;
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(size.width);
  for (const control of [page.getByRole("button", { name: "Send" }), page.getByRole("button", { name: /Indexed docs/ })]) {
    await expect(control).toBeInViewport({ ratio: 1 });
  }
}

test("a citation opens the cited page with the passage highlighted", async ({ page }) => {
  await upload(page, PDF);
  await ask(page, "How many crates of apples did the north orchard produce?");

  await page.getByTitle("Show orchard.pdf p.2").click();

  const viewer = page.getByRole("dialog", { name: "Source: orchard.pdf" });
  await expect(viewer).toContainText("page 2");
  await expect(viewer.locator("[data-highlight]").first()).toBeVisible();
  await expect(viewer.locator("[data-strong]").first()).toBeVisible(); // the sentence the answer rests on
  await expect(viewer.getByRole("status")).toHaveCount(0);

  await page.keyboard.press("Escape");
  await expect(viewer).toHaveCount(0);
});

test("a source card opens the same viewer, and a deleted file is gone", async ({ page }) => {
  await upload(page, PDF);
  await ask(page, "What were the apple totals?");

  await page.getByRole("button", { name: /Show sources/ }).click();
  await page.getByRole("button", { name: /orchard\.pdf · p\.2/ }).click();
  await expect(page.getByRole("dialog").locator("[data-highlight]").first()).toBeVisible();
  await page.getByRole("dialog").getByRole("button", { name: "Close" }).click();

  await page.getByRole("button", { name: /Indexed docs/ }).click();
  page.once("dialog", (dialog) => dialog.accept());
  await page.getByRole("button", { name: "Delete orchard.pdf" }).click();
  await expect(page.getByText("Deleted orchard.pdf")).toBeVisible();
});

test("the page fits the screen, before and after a long answer", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Upload a document to start")).toBeVisible();
  await expectFitsTheScreen(page);

  await upload(page, PDF);
  for (const question of ["apples?", "north orchard crates?", "south orchard crates?"]) {
    await ask(page, question);
    await expect(page.getByRole("button", { name: "Send" })).toBeVisible();
  }
  await expect(page.getByTitle("Show orchard.pdf p.2").nth(2)).toBeVisible();
  await expectFitsTheScreen(page);
});
