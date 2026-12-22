import { expect, test } from "@playwright/test";
import { localDate, monday, offsetDay } from "../src/planner/plans";

const origin = "http://127.0.0.1:18768";
test.use({ baseURL: origin });

test("runs today's mission, survives refresh and keeps changes inside the session", async ({
  page,
  context,
  request,
}) => {
  await context.route("**/*", (route) =>
    new URL(route.request().url()).origin === origin
      ? route.fallback()
      : route.abort(),
  );
  const now = new Date();
  const day = localDate(now);
  const from = monday(day);
  const until = offsetDay(from, 6);
  const scheduleDay = new Intl.DateTimeFormat("en", { weekday: "long" })
    .format(now)
    .toLowerCase();
  const headers = { Origin: origin };
  const profile = await request.post("/api/configuration", {
    headers,
    data: {
      profile: { display_name: "Demo Session", rating: 1350 },
      campaign: {
        goal: "Practice calculation",
        target_date: until,
        time_control: "15+10",
      },
      schedule: { days: [scheduleDay], session_minutes: 15 },
    },
  });
  expect(profile.ok()).toBeTruthy();

  const resources = await request.get("/api/resources");
  const resource = (await resources.json()).find(
    (entry: { name: string }) => entry.name === "Lichess Puzzles",
  );
  const exercises = [
    "Calculate variations",
    "Endgame technique",
    "Find candidate moves",
  ].map((name) => ({ name, exercise_type: "study", minutes: 5 }));
  const created = await request.post("/api/planner/plans", {
    headers,
    data: {
      name: "Session demo",
      starts_on: from,
      ends_on: until,
      status: "active",
      phases: [
        {
          name: "Practice",
          starts_on: from,
          ends_on: until,
          weeks: [
            {
              starts_on: from,
              missions: [
                {
                  day,
                  exercises: [
                    {
                      ...exercises[0],
                      resource_id: resource.id,
                      instructions: "Compare three candidate moves.",
                      completion_criteria: "Verify all lines.",
                      result_metrics: "Number of correct lines.",
                      repetition_rules: "Review missed ideas.",
                    },
                    exercises[1],
                    { ...exercises[2], guided_scenario: "guided_practice" },
                  ],
                },
              ],
            },
          ],
        },
      ],
    },
  });
  expect(created.ok()).toBeTruthy();
  const original = await created.json();

  await page.goto("/");
  const metric = (label: string) =>
    page
      .getByText(label, { exact: true })
      .locator("xpath=following-sibling::dd");
  await expect(
    page.getByText("Practice calculation", { exact: true }),
  ).toBeVisible();
  await expect(metric("Current rating")).toHaveText("1350");
  await expect(metric("Training Streak")).toHaveText(/0\s*training days/);
  await expect(
    page.getByRole("progressbar", { name: "Weekly completion" }),
  ).toHaveAttribute("value", "0");
  await expect(
    page.getByRole("region", {
      name: `Training activity heatmap for ${day.slice(0, 4)}`,
    }),
  ).toBeVisible();
  const desktopViewport = page.viewportSize()!;
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Start Training" }).press("Enter");
  const currentExercise = page.getByRole("heading", {
    name: "Calculate variations",
  });
  await expect(currentExercise).toBeFocused();
  await page.evaluate(() => window.scrollTo(0, 0));
  await expect(currentExercise).toBeInViewport({ ratio: 1 });
  await expect(page.getByRole("timer")).toBeInViewport({ ratio: 1 });
  await expect(
    page.getByRole("button", { name: "Complete exercise" }),
  ).toBeInViewport({ ratio: 1 });
  await page.setViewportSize(desktopViewport);
  const controlGeometry = () =>
    page.evaluate(() =>
      [".session-clock", ".session-main-actions .button-primary"].map(
        (selector) => {
          const rect = document
            .querySelector(selector)!
            .getBoundingClientRect();
          return [
            Math.round(rect.left + scrollX),
            Math.round(rect.top + scrollY),
            Math.round(rect.width),
          ];
        },
      ),
    );
  const initialControls = await controlGeometry();
  const timer = page.getByRole("timer");
  await expect(timer).toHaveText(/Time left/);
  const initialTime = await timer.textContent();
  await expect(timer).not.toHaveText(initialTime!);
  expect(await controlGeometry()).toEqual(initialControls);
  await expect(page.getByText("Verify all lines.")).toBeVisible();
  await page
    .getByText("Exercise metrics and repetition rules", { exact: true })
    .click();
  await expect(page.getByText("Number of correct lines.")).toBeVisible();
  await expect(page.getByText("Review missed ideas.")).toBeVisible();
  await expect(
    page.getByRole("link", { name: /Lichess Puzzles/ }),
  ).toHaveAttribute("href", resource.url);

  await page.getByRole("button", { name: "Pause timer" }).click();
  await expect(
    page.getByRole("button", { name: "Resume timer" }),
  ).toBeVisible();
  expect(await controlGeometry()).toEqual(initialControls);
  await page
    .getByRole("button", { name: "Result, difficulty and notes" })
    .click();
  let rejectAutosave = true;
  await context.route("**/records/*", (route) =>
    rejectAutosave
      ? route.fulfill({ status: 503, json: { detail: "Offline in test" } })
      : route.fallback(),
  );
  await page.getByRole("textbox", { name: "Result" }).fill("2");
  await page.getByLabel("Difficulty").selectOption("4");
  await page
    .getByRole("textbox", { name: "Notes" })
    .fill("Check the last line.");
  await expect(page.getByRole("alert")).toHaveText(/Could not save/);
  expect(await controlGeometry()).toEqual(initialControls);
  await page.reload();
  rejectAutosave = false;
  await expect(
    page.getByRole("button", { name: "Resume timer" }),
  ).toBeVisible();
  await expect(page.getByRole("textbox", { name: "Result" })).toHaveValue("2");
  await expect(page.getByLabel("Difficulty")).toHaveValue("4");
  await expect(page.getByRole("textbox", { name: "Notes" })).toHaveValue(
    "Check the last line.",
  );
  await page.getByRole("textbox", { name: "Notes" }).fill("Save from Library.");
  await page.getByRole("link", { name: "Library" }).click();
  await expect
    .poll(
      async () =>
        (await (await request.get("/api/planner/sessions")).json()).exercises[0]
          .notes,
    )
    .toBe("Save from Library.");
  await page.getByRole("link", { name: "Overview" }).click();
  await expect(page.getByRole("textbox", { name: "Notes" })).toHaveValue(
    "Save from Library.",
  );
  await page.getByRole("button", { name: "Resume timer" }).click();
  await page.getByRole("button", { name: "Complete exercise" }).click();

  await expect(
    page.getByRole("heading", { name: "Endgame technique" }),
  ).toBeVisible();
  expect(await controlGeometry()).toEqual(initialControls);
  await page.getByText("Adjust remaining exercises").click();
  await page
    .getByRole("spinbutton", { name: "Minutes for Find candidate moves" })
    .fill("2");
  const last = page
    .getByRole("listitem")
    .filter({ hasText: "Find candidate moves" });
  await last.getByRole("button", { name: "Apply duration" }).click();
  await last.getByRole("button", { name: "Move up" }).click();
  await expect(
    page.getByRole("heading", { name: "Find candidate moves" }),
  ).toBeVisible();
  await expect(page.getByRole("timer")).toHaveText(
    /Time left 2:00|Time left 1:59/,
  );
  await page
    .getByRole("button", { name: "Result, difficulty and notes" })
    .click();
  await page
    .getByRole("textbox", { name: "Notes" })
    .fill("Remember this candidate.");
  await last.getByRole("button", { name: "Move down" }).click();
  await expect(
    page.getByRole("heading", { name: "Endgame technique" }),
  ).toBeVisible();
  await expect
    .poll(
      async () =>
        (await (await request.get("/api/planner/sessions")).json()).exercises,
    )
    .toContainEqual(
      expect.objectContaining({ notes: "Remember this candidate." }),
    );
  await last.getByRole("button", { name: "Move up" }).click();
  await expect(page.getByRole("textbox", { name: "Notes" })).toHaveValue(
    "Remember this candidate.",
  );

  const otherTab = await context.newPage();
  await otherTab.goto("/");
  await expect(
    otherTab.getByRole("button", { name: "Pause timer" }),
  ).toBeVisible();
  const firstTab = page;
  page = otherTab;
  await firstTab.close();
  const resourceTab = await context.newPage();
  await resourceTab.goto("about:blank");
  const started = (await (await request.get("/api/planner/sessions")).json())
    .active_ms;
  await expect
    .poll(
      async () =>
        (await (await request.get("/api/planner/sessions")).json()).active_ms,
      { timeout: 12_000 },
    )
    .toBeGreaterThan(started + 6500);
  expect(
    (await (await request.get("/api/planner/sessions")).json()).running,
  ).toBe(true);
  await page.close();
  await expect
    .poll(
      async () =>
        (await (await request.get("/api/planner/sessions")).json()).running,
      { timeout: 10_000 },
    )
    .toBe(false);
  page = await context.newPage();
  await page.goto("/");
  await expect(
    page.getByRole("button", { name: "Resume timer" }),
  ).toBeVisible();
  await expect(page.getByText("Step 1 of 3")).toBeVisible();
  const dashboardColumns = () =>
    page
      .locator(".dashboard-top")
      .evaluate(
        (row) => getComputedStyle(row).gridTemplateColumns.split(" ").length,
      );
  expect(await dashboardColumns()).toBe(1);
  await expect(
    page.getByRole("heading", { name: "Bonus Mission", exact: true }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Complete exercise" }),
  ).toHaveCount(0);
  await page.getByText("Step notes (optional)").click();
  await page
    .getByRole("textbox", { name: "Notes for Prepare" })
    .fill("Compare forcing replies.");
  await page.getByRole("button", { name: "Next step" }).press("Enter");
  await expect(
    page.getByRole("heading", { name: "Practice", exact: true }),
  ).toBeFocused();
  await expect(page.getByText("Progress saved", { exact: true })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Step 2 of 3")).toBeVisible();
  await page.getByRole("button", { name: "Previous step" }).click();
  await page.getByText("Step notes (optional)").click();
  await expect(
    page.getByRole("textbox", { name: "Notes for Prepare" }),
  ).toHaveValue("Compare forcing replies.");
  await page.getByRole("button", { name: "Resume timer" }).click();
  await page.getByRole("button", { name: "Skip exercise" }).click();
  await expect(
    page.getByRole("heading", { name: "Endgame technique" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Endgame technique" }),
  ).toBeFocused();
  expect(await dashboardColumns()).toBe(2);
  const endEarly = page.getByRole("button", { name: "End session early" });
  await endEarly.press("Enter");
  const keepTraining = page.getByRole("button", { name: "Keep training" });
  await expect(keepTraining).toBeFocused();
  await keepTraining.press("Enter");
  await expect(endEarly).toBeFocused();
  await endEarly.press("Enter");
  await page.getByRole("button", { name: "Confirm finish" }).press("Enter");

  await expect(
    page.getByRole("heading", { name: "Session summary" }),
  ).toBeFocused();
  await expect(page.getByText("33.33%")).toBeVisible();
  await expect(metric("Lifetime sessions")).toHaveText("1");
  await expect(
    page.getByRole("heading", { name: "Completed (1)" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Skipped (1)" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Unfinished (1)" }),
  ).toBeVisible();
  await expect(page.getByText("Notes: Save from Library.")).toBeVisible();
  await expect(page.getByText("Difficulty: 4/5")).toBeVisible();
  await page.getByText("Guided progress · Step 1 of 3").click();
  await expect(page.getByText("Compare forcing replies.")).toBeVisible();
  await page.getByRole("link", { name: "Calendar" }).click();
  const calendarLabel = new Intl.DateTimeFormat("en-GB", {
    dateStyle: "full",
    timeZone: "UTC",
  }).format(new Date(`${day}T00:00:00Z`));
  const calendarDay = page.getByRole("button", {
    name: `${calendarLabel}, Partial`,
    exact: true,
  });
  await expect(calendarDay).toBeVisible();
  await page.getByRole("button", { name: "Previous week" }).click();
  await expect(calendarDay).toHaveCount(0);
  await page.getByRole("button", { name: "Next week" }).click();
  await page.getByRole("button", { name: "Today", exact: true }).click();
  await page.getByRole("button", { name: "Month", exact: true }).click();
  await page.getByRole("button", { name: "Previous month" }).click();
  await page.getByRole("button", { name: "Next month" }).click();
  await expect(calendarDay).toBeVisible();
  await page.getByRole("button", { name: "Year", exact: true }).click();
  await page.getByRole("button", { name: "Next year" }).click();
  await page.getByRole("button", { name: "Previous year" }).click();
  await page.getByRole("button", { name: "Today", exact: true }).click();
  await calendarDay.focus();
  const firstDayOfYear = day.endsWith("-01-01");
  await calendarDay.press(firstDayOfYear ? "ArrowDown" : "ArrowUp");
  await expect(calendarDay).not.toBeFocused();
  await page
    .locator(".calendar-annual-day[tabindex='0']")
    .press(firstDayOfYear ? "ArrowUp" : "ArrowDown");
  await expect(calendarDay).toBeFocused();
  await expect(page.locator(".calendar-annual-day[tabindex='0']")).toHaveCount(
    1,
  );
  await expect(
    page.getByRole("heading", { name: "Original scheduled mission" }),
  ).toBeVisible();
  const correct = page.getByRole("button", { name: "Correct session" });
  const correctionHeading = page.getByRole("heading", {
    name: "Correct session",
  });
  await correct.click();
  await expect(correctionHeading).toBeFocused();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(correct).toBeFocused();
  await correct.click();
  const exerciseFields = page.getByRole("group", {
    name: "Calculate variations",
  });
  await exerciseFields
    .getByRole("textbox", { name: "Notes" })
    .fill("Corrected from Calendar");
  await exerciseFields
    .getByRole("spinbutton", { name: "Actual active time (seconds)" })
    .fill("75");
  await page.getByRole("button", { name: "Save correction" }).click();
  await expect(
    page.getByRole("heading", { name: "Recorded session" }),
  ).toBeFocused();
  await expect(page.getByText("Corrected", { exact: true })).toBeVisible();
  await page
    .getByText("Guided progress · Step 1 of 3")
    .filter({ visible: true })
    .first()
    .click();
  await expect(
    page.getByText("Compare forcing replies.").filter({ visible: true }),
  ).toBeVisible();
  await page.getByText("Result and notes", { exact: true }).first().click();
  await expect(
    page.getByText("Notes: Corrected from Calendar").filter({ visible: true }),
  ).toBeVisible();
  await page.getByText("History of changes (1)", { exact: true }).click();
  await page
    .locator("summary")
    .filter({ hasText: /· Correction$/ })
    .click();
  await page
    .locator("details")
    .filter({
      has: page.getByText("Notes: Save from Library.", { exact: true }),
    })
    .locator(":scope > summary")
    .filter({ hasText: /^Result and notes$/ })
    .click();
  await expect(
    page.getByText("Notes: Save from Library.").filter({ visible: true }),
  ).toBeVisible();
  await page.getByRole("link", { name: "Overview" }).click();
  await expect(page.getByText("Notes: Corrected from Calendar")).toBeVisible();
  await expect(page.getByText(/Partial · Corrected/)).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Session summary" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Reset session" }).click();
  await expect(
    page.getByText(/permanently discards.*recorded results/),
  ).toBeVisible();
  const cancelReset = page.getByRole("button", { name: "Cancel", exact: true });
  await expect(cancelReset).toBeFocused();
  await cancelReset.press("Enter");
  await expect(
    page.getByRole("button", { name: "Reset session" }),
  ).toBeFocused();
  await expect(page.getByText("Notes: Corrected from Calendar")).toBeVisible();
  await page.getByRole("button", { name: "Reset session" }).click();
  await page.getByRole("button", { name: "Confirm reset" }).click();
  await expect(metric("Lifetime sessions")).toHaveText("0");
  await expect(
    page.getByRole("heading", { name: "Today’s Mission" }),
  ).toBeFocused();
  await expect(
    page.getByRole("heading", { name: "Session summary" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Start Training" }).click();
  await expect(
    page.getByRole("heading", { name: "Calculate variations" }),
  ).toBeVisible();
  const restarted = await (await request.get("/api/planner/sessions")).json();
  expect(restarted.exercises[0]).toMatchObject({
    result: "",
    notes: "",
    difficulty: null,
  });
  for (const name of ["Endgame technique", "Find candidate moves"]) {
    await page.getByRole("button", { name: "Complete exercise" }).click();
    await expect(page.getByRole("heading", { name })).toBeVisible();
  }
  await expect(page.getByText("Step 1 of 3")).toBeVisible();
  await page.getByRole("button", { name: "Next step" }).click();
  await page.getByRole("button", { name: "Next step" }).click();
  await expect(page.getByText("No step notes recorded.")).toBeVisible();
  await page.getByRole("button", { name: "Complete exercise" }).click();
  await expect(metric("Training Streak")).toHaveText(/1\s*training days/);
  await expect(
    page.getByRole("progressbar", { name: "Weekly completion" }),
  ).toHaveAttribute("value", "1");
  await page.reload();
  await expect(metric("Lifetime sessions")).toHaveText("1");
  await expect(metric("Monthly consistency")).toHaveText(/100%/);
  expect(await (await request.get("/api/planner/plans")).json()).toEqual([
    original,
  ]);
  const duration = page.getByRole("spinbutton", { name: "Duration (minutes)" });
  await expect(duration).toHaveValue("15");
  await duration.fill("5");
  await page.getByRole("button", { name: "Generate Bonus Mission" }).click();
  await expect(page.getByRole("alert")).toHaveText(
    /No available exercise templates/,
  );
  await duration.fill("10");
  await page.getByRole("button", { name: "Generate Bonus Mission" }).click();
  await expect(
    page.getByRole("button", { name: "Regenerate Bonus Mission" }),
  ).toBeVisible();
  const bonusCard = page.locator("section").filter({
    has: page.getByRole("heading", { name: "Today’s Mission" }),
  });
  await expect(
    bonusCard.getByText("Bonus Training", { exact: true }),
  ).toBeVisible();
  await expect(
    bonusCard.getByRole("heading", { name: "Today’s Mission" }),
  ).toBeFocused();
  await expect(
    bonusCard.getByRole("button", { name: "Start Bonus Mission" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(bonusCard).toHaveCount(0);
  await expect(metric("Lifetime sessions")).toHaveText("1");
  await page.getByRole("button", { name: "Generate Bonus Mission" }).click();
  await bonusCard.getByRole("button", { name: "Start Bonus Mission" }).click();
  await expect(page.getByRole("timer")).toBeVisible();
  await page.getByRole("button", { name: "Complete exercise" }).click();
  await expect(metric("Lifetime sessions")).toHaveText("2");
  await expect(metric("Training Streak")).toHaveText(/1\s*training days/);
  await expect(metric("Monthly consistency")).toHaveText(/100%/);
  const startRegular = page.getByRole("button", {
    name: "Start Training",
    exact: true,
  });
  await expect(startRegular).toHaveCount(0);
  await page.reload();
  await expect(
    page.getByRole("heading", { name: "Session summary" }),
  ).toBeVisible();
  await expect(startRegular).toHaveCount(0);
  await expect(metric("Lifetime sessions")).toHaveText("2");
  await page.getByRole("link", { name: "Calendar" }).click();
  await expect(
    page.getByRole("heading", { name: "Bonus Mission", exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Reset session" }).click();
  await page.getByRole("button", { name: "Confirm reset" }).click();
  await expect(
    page.getByRole("heading", { name: "Bonus Mission", exact: true }),
  ).toHaveCount(0);
  await page.getByRole("link", { name: "Overview" }).click();
  await expect(metric("Lifetime sessions")).toHaveText("1");
  await expect(metric("Training Streak")).toHaveText(/1\s*training days/);
});
