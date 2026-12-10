import { readFile } from "node:fs/promises";
import { join } from "node:path";
import { expect, test } from "@playwright/test";

test("completes setup and edits configuration offline with the real local API", async ({
  page,
  context,
  baseURL,
}) => {
  const externalRequests: string[] = [];
  await context.route("**/*", (route) => {
    const url = route.request().url();
    if (new URL(url).origin === baseURL) return route.fallback();
    externalRequests.push(url);
    return route.abort();
  });
  await page.goto("/settings");
  await expect(
    page.getByRole("heading", { name: "Set up ChessForge" }),
  ).toBeVisible();
  await expect(page.getByRole("navigation")).toHaveCount(0);
  await expect(
    page.getByRole("heading", { name: "Player Profile" }),
  ).toBeFocused();
  await expect(page.getByLabel("Display name")).toHaveValue("");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(
    page.getByText("Enter a display name of 1–80 characters."),
  ).toBeVisible();
  await expect(page.getByLabel("Display name")).toBeFocused();
  await page.getByLabel("Display name").fill("Offline Player");
  await page.getByLabel("Display name").press("Enter");
  await expect(
    page.getByRole("heading", { name: "Training Schedule" }),
  ).toBeFocused();
  const progress = page.getByRole("list", { name: "Setup progress" });
  await expect(progress.locator('[aria-current="step"]')).toContainText(
    "Schedule",
  );
  await expect(progress.locator('[data-complete="true"]')).toHaveCount(1);
  await expect(page.getByLabel("Session duration (minutes)")).toHaveValue("");
  await expect(page.getByRole("checkbox", { checked: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Continue" }).press("Enter");
  await expect(
    page.getByRole("group", { name: "Choose your regular training days." }),
  ).toBeFocused();
  await page.getByRole("checkbox", { name: "Wednesday" }).check();
  await page.getByRole("button", { name: "Continue" }).press("Enter");
  await expect(page.getByLabel("Session duration (minutes)")).toBeFocused();
  await page.getByRole("checkbox", { name: "Saturday" }).check();
  await page.getByLabel("Session duration (minutes)").fill("37");
  await expect(page.getByText("74 min", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Back" }).click();
  await expect(page.getByLabel("Display name")).toHaveValue("Offline Player");
  await expect(page.getByLabel("Chess.com username")).toHaveValue("");
  await expect(page.getByLabel("Current rating")).toHaveValue("");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(page.getByLabel("Session duration (minutes)")).toHaveValue("37");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(
    page.getByRole("heading", { name: "Optional Campaign" }),
  ).toBeFocused();
  await expect(page.getByLabel("Campaign goal")).toHaveCount(0);
  await page.getByRole("button", { name: "Skip campaign" }).press("Enter");
  await expect(
    page.getByRole("heading", { name: "Configuration Summary" }),
  ).toBeFocused();
  await expect(page.getByText("None", { exact: true })).toBeVisible();

  let releasePost!: () => void;
  const delayed = new Promise<void>((resolve) => {
    releasePost = resolve;
  });
  let postCount = 0;
  let fail = true;
  await page.route("**/api/configuration", async (route) => {
    if (route.request().method() !== "POST") return route.fallback();
    postCount++;
    if (!fail) return route.fallback();
    await delayed;
    await route.fulfill({ status: 503 });
  });
  await page.getByRole("button", { name: "Confirm and save" }).click();
  const saving = page.getByRole("button", { name: "Saving…" });
  await expect(saving).toBeDisabled();
  await expect(
    page.getByRole("status", { name: "Setup save status" }),
  ).toHaveText("Saving configuration…");
  await page
    .locator("form")
    .evaluate((form: HTMLFormElement) => form.requestSubmit());
  releasePost();
  await expect(page.getByRole("alert")).toContainText(
    "Your entries are still here",
  );
  await expect(page.getByRole("alert")).toBeFocused();
  await expect(page.getByText("Offline Player", { exact: true })).toBeVisible();
  expect(postCount).toBe(1);

  fail = false;
  await page.getByRole("button", { name: "Confirm and save" }).click();
  await expect(page).toHaveURL("/");
  await expect(
    page.getByRole("heading", { name: "Overview", level: 1 }),
  ).toBeFocused();
  await expect(page.getByText("Offline Player", { exact: true })).toBeVisible();
  await page.goto("/settings");

  const saveStatus = page.getByRole("status", { name: "Settings save status" });
  let releasePut!: () => void;
  const pendingWrite = new Promise<void>((resolve) => {
    releasePut = resolve;
  });
  const putRequests: { revision: number; profile: { display_name: string } }[] =
    [];
  let refuseWrite = false;
  let conflict = false;
  await page.route("**/api/configuration", async (route) => {
    if (route.request().method() !== "PUT") return route.fallback();
    putRequests.push(route.request().postDataJSON());
    if (putRequests.length === 1) await pendingWrite;
    if (refuseWrite) return route.fulfill({ status: 503 });
    if (conflict) return route.fulfill({ status: 409 });
    return route.fallback();
  });
  const name = page.getByLabel("Display name");
  await name.fill("First edit");
  await expect.poll(() => putRequests.length).toBe(1);
  await name.fill("Latest edit");
  await page.getByLabel("Chess.com username").fill("test_user");
  await page.getByLabel("Current rating").fill("1530");
  await page.getByLabel("Session duration (minutes)").fill("40");
  await page.getByRole("checkbox", { name: "Include a campaign" }).check();
  await page.getByLabel("Campaign goal").fill("Practice calculation");
  await page.getByLabel("Target date").fill("2028-03-01");
  await page.getByLabel("Preferred time control").fill("15+10");
  expect(putRequests).toHaveLength(1);
  releasePut();
  await expect.poll(() => putRequests.length).toBe(2);
  await expect(saveStatus).toHaveText("Saved");
  expect(
    putRequests.map((item) => [item.revision, item.profile.display_name]),
  ).toEqual([
    [1, "First edit"],
    [2, "Latest edit"],
  ]);

  refuseWrite = true;
  await name.fill("Saved after retry");
  await expect(saveStatus).toContainText("Unable to save");
  await expect(name).toHaveValue("Saved after retry");
  refuseWrite = false;
  await page.getByRole("button", { name: "Retry save" }).click();
  await expect(saveStatus).toHaveText("Saved");
  await page.reload();
  await expect(name).toHaveValue("Saved after retry");
  await expect(page.getByLabel("Chess.com username")).toHaveValue("test_user");
  await expect(page.getByLabel("Current rating")).toHaveValue("1530");
  await expect(page.getByLabel("Session duration (minutes)")).toHaveValue("40");
  await expect(page.getByLabel("Campaign goal")).toHaveValue(
    "Practice calculation",
  );
  await expect(page.getByLabel("Preferred time control")).toHaveValue("15+10");
  await page.setViewportSize({ width: 320, height: 800 });
  const duration = page.getByLabel("Session duration (minutes)");
  await duration.fill("0");
  await expect(duration).toHaveAttribute("aria-invalid", "true");
  await expect(saveStatus).toContainText("Fix validation errors");
  await page.getByLabel("Preferred time control").scrollIntoViewIfNeeded();
  await expect(saveStatus).toBeInViewport();
  await duration.fill("40");
  await expect(saveStatus).toHaveText("Saved");

  conflict = true;
  await name.fill("Conflicting local edit");
  await expect(saveStatus).toContainText("Settings changed in another window");
  await expect(name).toHaveValue("Conflicting local edit");
  conflict = false;
  await page
    .getByRole("button", { name: "Discard edits and load saved settings" })
    .click();
  await expect(saveStatus).toHaveText("Saved");
  await expect(name).toHaveValue("Saved after retry");
  await page.setViewportSize({ width: 1280, height: 720 });
  await expect(
    page.getByRole("heading", { name: "Set up ChessForge" }),
  ).toHaveCount(0);
  const settingsTabs = page.getByRole("tablist", { name: "Settings sections" });
  await settingsTabs.getByRole("tab", { name: "Configuration" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(
    settingsTabs.getByRole("tab", { name: "Game Sources" }),
  ).toBeFocused();
  await page.keyboard.press("ArrowRight");
  await expect(
    settingsTabs.getByRole("tab", { name: "Backup & Recovery" }),
  ).toHaveAttribute("aria-selected", "true");
  const changeLocation = page.getByRole("button", {
    name: "Change Backup Location",
  });
  await changeLocation.press("Enter");
  const folder = page.getByLabel("Backup folder");
  await expect(folder).toBeFocused();
  const originalFolder = await folder.inputValue();
  const retention = page.getByRole("spinbutton", { name: "Daily retention" });
  const initialRetention = await retention.inputValue();
  await retention.fill("8");
  await folder.fill("relative-folder");
  await page.getByRole("button", { name: "Save Backup Location" }).click();
  await expect(page.getByRole("alert")).toContainText("absolute");
  await expect(folder).toBeFocused();
  await expect(folder).toHaveAttribute("aria-invalid", "true");

  await folder.fill(originalFolder);
  await page.getByRole("button", { name: "Save Backup Location" }).click();
  await expect(page.getByText("Backup location saved.")).toBeVisible();
  await expect(changeLocation).toBeFocused();
  await expect(retention).toHaveValue("8");
  const storedBackups = async () =>
    (await page.request.get("/api/backups")).json();
  expect((await storedBackups()).policy.daily_keep).toBe(
    Number(initialRetention),
  );

  await changeLocation.click();
  await folder.fill("unsaved-relative-folder");
  await page.getByRole("button", { name: "Save Backup Policy" }).click();
  await expect(page.getByText("Backup policy saved.")).toBeVisible();
  expect((await storedBackups()).location).toBe(originalFolder);
  expect((await storedBackups()).policy.daily_keep).toBe(8);
  await expect(folder).toHaveValue("unsaved-relative-folder");
  await changeLocation.click();
  await page.getByRole("button", { name: "Create Backup" }).click();
  await expect(page.getByText("Backup created and verified.")).toBeVisible();
  const manualBackup = page.getByRole("button", {
    name: /Restore Manual backup from/,
  });
  await expect(manualBackup).toBeVisible();
  const externalFile = page.getByLabel("External backup ZIP");
  await externalFile.setInputFiles({
    name: "invalid.zip",
    mimeType: "application/zip",
    buffer: Buffer.from("invalid"),
  });
  await expect(page.getByRole("alert")).toBeFocused();
  await expect(
    page.getByRole("button", { name: "Confirm Restore" }),
  ).toHaveCount(0);
  const archive = (await storedBackups()).backups.find(
    ({ manifest }: { manifest: { type: string } }) =>
      manifest.type === "manual",
  );
  const bytes = await readFile(
    join(
      originalFolder,
      `chessforge-manual-${archive.manifest.id.replaceAll("-", "")}.zip`,
    ),
  );
  await externalFile.setInputFiles({
    name: "verified.zip",
    mimeType: "application/zip",
    buffer: bytes,
  });
  await expect(
    page.getByRole("heading", { name: "Confirm restore" }),
  ).toBeFocused();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Restore Backup", exact: true }),
  ).toBeFocused();

  await settingsTabs.getByRole("tab", { name: "Configuration" }).click();
  await name.fill("Changed after backup");
  await expect(saveStatus).toHaveText("Saved");
  await settingsTabs.getByRole("tab", { name: "Backup & Recovery" }).click();
  await manualBackup.click();
  await expect(
    page.getByRole("heading", { name: "Confirm restore" }),
  ).toBeFocused();
  await expect(
    page.getByText(/Restoring replaces the current profile/),
  ).toBeVisible();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(manualBackup).toBeFocused();
  await manualBackup.click();
  await page.getByRole("button", { name: "Confirm Restore" }).click();
  await expect(name).toHaveValue("Saved after retry");
  await settingsTabs.getByRole("tab", { name: "Backup & Recovery" }).click();
  await expect(
    page.getByRole("button", { name: /Restore Pre-Restore backup from/ }),
  ).toBeVisible();
  const download = page.waitForEvent("download");
  await page.getByRole("button", { name: "Export All Data" }).click();
  expect((await download).suggestedFilename()).toBe("chessforge-data-v1.json");

  const staleSetup = await context.newPage();
  await staleSetup.route(
    "**/api/configuration",
    (route) => route.fulfill({ json: { configuration: null } }),
    { times: 1 },
  );
  await staleSetup.goto("/");
  await staleSetup.getByLabel("Display name").fill("Another setup draft");
  await staleSetup.getByRole("button", { name: "Continue" }).press("Enter");
  await staleSetup.getByRole("checkbox", { name: "Monday" }).check();
  await staleSetup.getByLabel("Session duration (minutes)").fill("25");
  await staleSetup.getByRole("button", { name: "Continue" }).press("Enter");
  await staleSetup
    .getByRole("button", { name: "Skip campaign" })
    .press("Enter");
  const conflictResponse = staleSetup.waitForResponse(
    (response) =>
      response.url().endsWith("/api/configuration") &&
      response.request().method() === "POST",
  );
  await staleSetup
    .getByRole("button", { name: "Confirm and save" })
    .press("Enter");
  expect((await conflictResponse).status()).toBe(409);
  await expect(staleSetup.getByRole("alert")).toBeFocused();
  await staleSetup
    .getByRole("button", { name: "Open saved setup" })
    .press("Enter");
  await expect(
    staleSetup.getByRole("heading", { name: "Overview", level: 1 }),
  ).toBeFocused();
  await expect(
    staleSetup.getByText("Saved after retry", { exact: true }),
  ).toBeVisible();
  await staleSetup.close();
  expect(externalRequests).toEqual([]);
});
