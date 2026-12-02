import { expect, test } from "@playwright/test";

test("loads the built frontend and reads the local API without external network access", async ({
  page,
  baseURL,
}) => {
  const externalRequests: string[] = [];
  await page.route("**/*", (route) => {
    const url = route.request().url();
    if (new URL(url).origin === baseURL) return route.continue();
    externalRequests.push(url);
    return route.abort();
  });

  const health = page.waitForResponse(
    (response) => response.url() === `${baseURL}/api/health`,
  );
  await page.goto("/");
  expect(await (await health).json()).toEqual({ status: "ok" });
  await expect(page.getByRole("heading", { name: "ChessForge" })).toBeVisible();
  await expect(page.getByRole("status")).toHaveText("Backend connected");
  expect(externalRequests).toEqual([]);
});
