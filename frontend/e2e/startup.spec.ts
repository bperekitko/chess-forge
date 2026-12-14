import { expect, test } from "@playwright/test";
import { testConfiguration } from "../src/profile/testConfiguration";

test.beforeEach(async ({ page }) => {
  await page.route("**/api/configuration", (route) =>
    route.fulfill({ json: { configuration: testConfiguration } }),
  );
});

test("loads the built frontend and reads the local API without external network access", async ({
  page,
  baseURL,
}) => {
  const externalRequests: string[] = [];
  await page.route("**/*", (route) => {
    const url = route.request().url();
    if (new URL(url).origin === baseURL) return route.fallback();
    externalRequests.push(url);
    return route.abort();
  });

  const health = page.waitForResponse(
    (response) => response.url() === `${baseURL}/api/health`,
  );
  await page.goto("/");
  expect(await (await health).json()).toEqual({ status: "ok" });
  await expect(page.getByText("ChessForge", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Overview", level: 1 }),
  ).toBeVisible();
  await expect(page.getByRole("status")).toHaveText("Backend connected");
  expect(externalRequests).toEqual([]);
});

test("supports direct routes, refresh and browser history", async ({
  page,
}) => {
  const sidebar = page.getByRole("complementary");
  await page.goto("/");
  const artwork = await sidebar.evaluate(
    (element) => getComputedStyle(element, "::before").backgroundImage,
  );
  expect(artwork).toContain("overview-sidebar");
  const backgroundSize = await sidebar.evaluate(
    (element) => getComputedStyle(element, "::before").backgroundSize,
  );
  expect(backgroundSize).toContain("cover");
  await page.setViewportSize({ width: 1280, height: 1200 });
  expect(
    await sidebar.evaluate(
      (element) => getComputedStyle(element, "::before").backgroundSize,
    ),
  ).toBe(backgroundSize);
  const assetUrl = artwork.match(/url\("([^"]+)"\)/)?.[1];
  expect(assetUrl).toBeTruthy();
  expect((await page.request.get(assetUrl!)).ok()).toBe(true);
  for (const [path, title, navLabel = title] of [
    ["/training", "Training"],
    ["/calendar", "Calendar"],
    ["/library", "Training Library", "Library"],
    ["/analysis", "Analysis overview", "Analysis"],
    ["/settings", "Settings"],
  ]) {
    expect((await page.goto(path))?.status()).toBe(200);
    const routeArtwork = await sidebar.evaluate(
      (element) => getComputedStyle(element, "::before").backgroundImage,
    );
    expect(routeArtwork).toBe(artwork);
    await expect(sidebar).toHaveCSS("width", "256px");
    await page.setViewportSize({ width: 1024, height: 768 });
    await expect(sidebar).toHaveCSS("width", "210px");
    await page.setViewportSize({ width: 390, height: 844 });
    await expect(sidebar).toHaveCSS("width", "390px");
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(390);
    await page.setViewportSize({ width: 1280, height: 1200 });
    await expect(sidebar.locator(".brand")).toHaveCSS("flex-direction", "row");
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
    await expect(
      page.getByRole("link", { name: navLabel, exact: true }),
    ).toHaveAttribute("aria-current", "page");
    expect((await page.reload())?.status()).toBe(200);
    await expect(page.getByRole("heading", { level: 1 })).toHaveText(title);
  }

  await page.getByRole("link", { name: "Overview" }).click();
  await expect(page).toHaveURL("/");
  await page.getByRole("link", { name: "Training" }).click();
  await expect(page).toHaveURL("/training");
  await page.goBack();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Overview");
  await page.goForward();
  await expect(page.getByRole("link", { name: "Training" })).toHaveAttribute(
    "aria-current",
    "page",
  );
  await expect(page.getByRole("heading", { level: 1 })).toBeFocused();
});

test("offers keyboard navigation and fits a narrow desktop window", async ({
  page,
}) => {
  await page.setViewportSize({ width: 720, height: 600 });
  await page.goto("/");
  const nav = page.getByRole("navigation");
  await expect(nav.getByRole("link")).toHaveCount(6);
  await expect(nav.getByRole("link", { name: "Analysis" })).toBeVisible();
  await expect(nav.getByRole("link", { name: "Skills" })).toHaveCount(0);

  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Skip to content" }),
  ).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.getByRole("main")).toBeFocused();

  // Start a new document so the preceding fragment navigation cannot retain focus.
  await page.goto("/?keyboard=1");
  await expect(nav.getByRole("link", { name: "Overview" })).toBeVisible();
  await page.keyboard.press("Tab");
  await expect(
    page.getByRole("link", { name: "Skip to content" }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  await expect(nav.getByRole("link", { name: "Overview" })).toBeFocused();
  await page.keyboard.press("Tab");
  const training = nav.getByRole("link", { name: "Training" });
  await expect(training).toBeFocused();
  await expect(training).toHaveCSS("outline-style", "solid");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("Training");
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    720,
  );
});

test("reports a lost backend connection and recovers automatically", async ({
  page,
}) => {
  await page.goto("/");
  const status = page.getByRole("status");
  await expect(status).toHaveText("Backend connected");
  await page.route("**/api/health", (route) => route.abort());
  await expect(status).toHaveText("Backend unavailable", { timeout: 12_000 });
  await expect(
    page.getByRole("button", { name: "Retry connection" }),
  ).toBeVisible();
  await page.unroute("**/api/health");
  await expect(status).toHaveText("Backend connected", { timeout: 12_000 });
});
