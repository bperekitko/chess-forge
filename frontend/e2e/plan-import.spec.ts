import { readFile } from "node:fs/promises";
import { text } from "node:stream/consumers";
import { expect, test } from "@playwright/test";

const origin = "http://127.0.0.1:18767";
test.use({ baseURL: origin });

test("exports local context and explicitly approves a previewed file offline", async ({
  page,
  context,
  request,
}) => {
  const unexpected: string[] = [];
  await context.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.origin === origin) return route.fallback();
    unexpected.push(url.href);
    return route.abort();
  });
  const result = await request.post("/api/configuration", {
    headers: { Origin: origin },
    data: {
      profile: { display_name: "Import demo", rating: 1350 },
      schedule: { days: ["wednesday", "friday"], session_minutes: 30 },
    },
  });
  expect(result.ok()).toBeTruthy();
  await page.goto("/training");
  const pending = page.waitForEvent("download");
  await page.getByRole("link", { name: "Export Training Context" }).click();
  const download = await pending;
  expect(download.suggestedFilename()).toMatch(
    /^chessforge-training-context-\d{4}-\d{2}-\d{2}\.json$/,
  );
  const exported = JSON.parse(await text(await download.createReadStream()));
  expect(exported.document_type).toBe("chessforge.training_context");
  expect(exported.schema_version).toBe(2);
  expect(exported.training_history).toEqual([]);
  expect(exported.game_performance.status).toBe("empty");
  expect(exported.profile).toEqual({ rating: 1350 });
  expect(exported.schedule.weekly_budget_minutes).toBe(60);
  expect(exported.active_plan).toBeNull();

  const file = JSON.parse(
    await readFile(
      new URL("../../schemas/examples/training-plan-v1.json", import.meta.url),
      "utf8",
    ),
  );
  file.phases[0].weeks[0].missions[0].exercises[0].resource_id =
    exported.resources.find(
      (item: { name: string }) => item.name === "Chess.com Puzzles",
    ).id;
  const upload = (document: object) =>
    page.getByLabel("Training plan JSON file").setInputFiles({
      name: "weekly-plan.json",
      mimeType: "application/json",
      buffer: Buffer.from(JSON.stringify(document)),
    });
  const open = page.getByRole("button", { name: "Import Training Plan" });
  const visualize = page.getByRole("button", { name: "Validate and preview" });
  const approve = page.getByRole("button", {
    name: "Approve and save inactive plan",
  });
  await open.click();
  await upload({ ...file, schema_version: 2 });
  await visualize.click();
  await expect(
    page.getByRole("alert").getByRole("listitem").first(),
  ).toContainText("/schema_version");
  await expect(page.getByRole("alert")).toBeFocused();
  await expect(approve).toHaveCount(0);

  await upload(file);
  await visualize.click();
  await expect(
    page.getByRole("progressbar", { name: /Budget for week/ }),
  ).toHaveAttribute("aria-valuetext", "15 min planned / 60 min available");
  await expect(
    page.getByRole("heading", { name: "Validation passed" }),
  ).toBeFocused();
  await expect(approve).toBeDisabled();
  await page.getByRole("button", { name: "Cancel import" }).click();
  await expect(
    page.getByText("Create a training plan to schedule your first mission."),
  ).toBeVisible();

  await open.click();
  await upload(file);
  await visualize.click();
  await page.getByRole("button", { name: "Go to approval" }).click();
  await expect(
    page.getByRole("heading", { name: "Review & approval" }),
  ).toBeFocused();
  await page.keyboard.press("Tab");
  const prerequisite = page.getByRole("checkbox", {
    name: /I can use Chess.com Puzzles/,
  });
  await expect(prerequisite).toBeFocused();
  await prerequisite.press("Space");
  await expect(approve).toBeEnabled();
  await approve.click();
  await expect(
    page.getByRole("heading", { name: "Program details" }),
  ).toBeFocused();
  await expect(page.getByLabel("Program name")).toHaveValue(
    "Example weekly plan",
  );
  await page
    .locator("summary")
    .filter({ hasText: "Additional program details" })
    .click();
  await expect(page.getByLabel("Rationale")).toHaveValue(file.rationale);
  await page
    .getByRole("button", { name: "Edit mission on 2027-01-06" })
    .click();
  const confirmation = page.getByRole("checkbox", {
    name: "Confirm I can use Chess.com Puzzles",
  });
  await expect(confirmation).toBeChecked();
  await page.getByLabel("Mission date").fill("2027-01-08");
  await expect(confirmation).not.toBeChecked();
  await confirmation.check();
  await page.getByRole("button", { name: "Apply mission" }).click();
  await page.getByRole("button", { name: "Save training plan" }).click();
  await expect(page.getByText("Plan saved.")).toBeVisible();
  await page.getByRole("button", { name: "Back to programs" }).click();
  await expect(
    page.getByRole("heading", { name: /Example weekly plan inactive/ }),
  ).toHaveCount(1);
  expect(unexpected).toEqual([]);
});
