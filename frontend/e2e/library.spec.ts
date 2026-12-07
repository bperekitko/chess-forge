import { expect, test } from "@playwright/test";
import { testConfiguration } from "../src/profile/testConfiguration";

test("manages the local library with external requests blocked and opens a resource explicitly", async ({
  page,
  context,
  baseURL,
}) => {
  const externalRequests: string[] = [];
  await context.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin === baseURL) return route.fallback();
    externalRequests.push(url.href);
    if (url.href === "https://lichess.org/training") {
      return route.fulfill({
        contentType: "text/html",
        body: "<title>External resource</title>",
      });
    }
    return route.abort();
  });
  await page.route("**/api/configuration", (route) =>
    route.fulfill({ json: { configuration: testConfiguration } }),
  );
  await page.goto("/");
  await page.getByRole("link", { name: "Library", exact: true }).click();
  await expect(page).toHaveURL("/library");

  const categories = page.getByRole("list", { name: "Training categories" });
  await expect(
    categories.getByRole("button", { name: /Tactics.*3 resources/ }),
  ).toBeVisible();
  await categories.getByRole("button", { name: /Tactics/ }).click();
  const results = page.getByRole("list", { name: "Training resources" });
  await expect(results.getByRole("heading")).toHaveCount(3);
  await page.getByRole("button", { name: "Browse categories" }).click();
  await page
    .getByRole("button", { name: "All resources", exact: true })
    .click();
  const filters = page.getByRole("group", {
    name: "Filter training resources",
  });
  await expect(results.getByRole("heading")).toHaveCount(6);
  await filters.getByText("More filters").click();
  await filters.getByLabel("Access model").selectOption("free");
  await expect(results.getByRole("heading")).toHaveText([
    "Lichess Practice",
    "Lichess Puzzles",
  ]);
  await filters.getByLabel("Access model").selectOption("");

  await page.getByRole("button", { name: "Add Resource" }).press("Enter");
  const editor = page.getByRole("group", { name: "Resource details" });
  await expect(editor.getByLabel("Name", { exact: true })).toBeFocused();
  await editor.getByLabel("Name", { exact: true }).fill("Rook Endgame Notes");
  await editor.getByLabel("Resource type").selectOption("material");
  await editor.getByLabel("Training category").fill("Endgames");
  await editor.getByLabel("Text reference").fill("Notebook, page 17");
  await editor
    .getByRole("combobox", { name: "Availability", exact: true })
    .selectOption("available");
  await editor.getByLabel("Access or ownership").selectOption("owned");
  await editor.getByLabel("External URL").fill("file:///tmp/notes");
  await page.getByRole("button", { name: "Save resource" }).click();
  await expect(page.getByRole("alert")).toHaveText(/absolute HTTP or HTTPS/);
  await expect(editor.getByLabel("External URL")).toBeFocused();
  await expect(editor.getByLabel("External URL")).toHaveAttribute(
    "aria-invalid",
    "true",
  );
  await editor.getByLabel("External URL").clear();
  await page.getByRole("button", { name: "Save resource" }).click();
  await expect(
    results.getByRole("heading", { name: "Rook Endgame Notes" }),
  ).toBeFocused();

  await page.reload();
  await filters.getByLabel("Search by name").fill("rook");
  await expect(results.getByRole("heading")).toHaveText(["Rook Endgame Notes"]);
  await expect(results.getByText("Notebook, page 17")).toBeVisible();
  await expect(results.getByText("Owned")).toBeVisible();
  const edit = page.getByRole("button", { name: "Edit Rook Endgame Notes" });
  await edit.press("Enter");
  await expect(editor.getByLabel("Name", { exact: true })).toBeFocused();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(edit).toBeFocused();
  await edit.click();
  await page
    .locator("summary")
    .filter({ hasText: "Additional resource details" })
    .click();
  await editor.getByLabel("Recommended skill level").fill("Intermediate");
  await editor.getByLabel("Name", { exact: true }).fill("Rook Final Positions");
  await editor
    .getByRole("combobox", { name: "Availability", exact: true })
    .selectOption("unavailable");
  await page.getByRole("button", { name: "Save resource" }).click();
  await filters.getByText("More filters").click();
  await filters.getByLabel("Availability").selectOption("unavailable");
  await expect(results.getByRole("heading")).toHaveText([
    "Rook Final Positions",
  ]);
  const archive = page.getByRole("button", {
    name: "Archive Rook Final Positions",
  });
  await archive.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Archive Rook Final Positions?" }),
  ).toBeFocused();
  await page.getByRole("button", { name: "Cancel archive" }).click();
  await expect(archive).toBeFocused();
  await archive.click();
  await page.getByRole("button", { name: "Confirm archive" }).click();
  await expect(filters.getByLabel("Search by name")).toBeFocused();
  await expect(
    page.getByRole("heading", { name: "No resources match" }),
  ).toBeVisible();
  await page.getByLabel("Show archived resources").check();
  await expect(
    page.getByRole("list", { name: "Archived resources" }).getByRole("heading"),
  ).toHaveText(["Rook Final Positions"]);
  await expect(
    page
      .getByRole("list", { name: "Archived resources" })
      .getByText("Intermediate"),
  ).toBeVisible();
  await page.getByLabel("Show archived resources").uncheck();
  await filters.getByLabel("Search by name").clear();
  await filters.getByLabel("Availability").selectOption("");
  expect(externalRequests).toEqual([]);

  const open = context.waitForEvent("page");
  await page
    .getByRole("link", { name: "Open Lichess Puzzles (new tab)" })
    .click();
  const external = await open;
  await expect(external).toHaveURL("https://lichess.org/training");
  expect(externalRequests).toEqual(["https://lichess.org/training"]);
  expect(await external.evaluate(() => window.opener)).toBeNull();
  await external.close();
});
