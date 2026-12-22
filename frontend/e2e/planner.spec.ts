import { expect, test } from "@playwright/test";
import { monday, offsetDay } from "../src/planner/plans";

const origin = "http://127.0.0.1:18766";
test.use({ baseURL: origin, timezoneId: "Europe/Warsaw" });

test("builds and activates a weekly program in a separate offline demo database", async ({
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
  const calendar = new Date("2026-12-06T23:15:00Z");
  await page.clock.setFixedTime(calendar);
  const day = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "Europe/Warsaw",
  }).format(calendar);
  const dayName = new Intl.DateTimeFormat("en", {
    weekday: "long",
    timeZone: "Europe/Warsaw",
  })
    .format(calendar)
    .toLowerCase();
  const next = offsetDay(day, 1);
  const start = monday(day);
  const end = offsetDay(day, 7);
  const response = await request.post("/api/configuration", {
    headers: { Origin: origin },
    data: {
      profile: { display_name: "Demo Planner" },
      schedule: { days: [dayName], session_minutes: 25 },
      campaign: {
        goal: "Endgame preparation",
        target_date: end,
        time_control: "15+10",
      },
    },
  });
  expect(response.ok()).toBeTruthy();
  await page.goto("/training");
  await page
    .getByRole("button", { name: "Exercise templates", exact: true })
    .click();
  await page.getByRole("button", { name: "Create exercise template" }).click();
  await page
    .getByRole("textbox", { name: "Exercise name" })
    .fill("Candidate moves");
  await page.getByRole("spinbutton", { name: "Planned minutes" }).fill("12");
  await page
    .getByRole("textbox", { name: "Instructions" })
    .fill("Compare three candidate moves.");
  await page.getByLabel("Guided scenario").selectOption("guided_practice");
  await page.getByRole("button", { name: "Save template" }).click();
  await expect(
    page.getByText("Candidate moves", { exact: true }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Programs", exact: true }).click();
  await page
    .getByRole("button", { name: "Create Training Plan", exact: true })
    .click();
  await page
    .getByRole("textbox", { name: "Program name" })
    .fill("Weekly calculation and endgames");
  await page
    .getByRole("combobox", { name: "Campaign" })
    .selectOption({ label: "Endgame preparation" });
  await page.getByLabel("Program start").fill(start);
  await page.getByLabel("Program end").fill(end);
  await page
    .getByRole("textbox", { name: "Program objective" })
    .fill("Practice tactics and endgames.");
  await page.getByRole("button", { name: `Add mission on ${day}` }).click();
  await page
    .getByRole("textbox", { name: "Mission objective" })
    .fill("Practice candidate selection.");
  await page
    .getByRole("combobox", { name: "Exercise template" })
    .selectOption({ label: "Candidate moves" });
  await page.getByRole("button", { name: "Add template exercise" }).click();
  const candidateScenario = page
    .getByRole("group", { name: "Exercise 1: Candidate moves" })
    .getByLabel("Guided scenario");
  await expect(candidateScenario).toHaveValue("guided_practice");
  await candidateScenario.selectOption("");
  await candidateScenario.selectOption("guided_practice");
  await page
    .getByRole("combobox", { name: "Exercise template" })
    .selectOption({ label: "Endgame practice" });
  await page.getByRole("button", { name: "Add template exercise" }).click();
  await page
    .getByRole("group", { name: "Exercise 2: Endgame practice" })
    .getByRole("button", { name: "Move up" })
    .click();
  await page.getByRole("button", { name: "Apply mission" }).click();
  await expect(
    page.getByRole("progressbar", { name: "Weekly budget used" }),
  ).toHaveAttribute("aria-valuetext", "22 min planned / 25 min available");
  await expect(
    page.getByRole("button", { name: `Edit mission on ${day}` }),
  ).toBeFocused();
  await page.getByRole("button", { name: "Save training plan" }).click();
  await expect(page.getByText("Plan saved.")).toBeVisible();
  const savedPrograms = await (await request.get("/api/planner/plans")).json();
  expect(
    savedPrograms[0].phases[0].weeks[0].missions[0].exercises[1]
      .guided_scenario,
  ).toBe("guided_practice");
  await page.getByRole("button", { name: "Back to programs" }).click();
  await page.getByRole("button", { name: "Activate", exact: true }).click();
  await expect(
    page.getByRole("heading", {
      name: /Weekly calculation and endgames active/,
    }),
  ).toBeVisible();

  await page.getByRole("link", { name: "Overview" }).click();
  await expect(
    page.getByText("22 minutes planned", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "View Details" }).click();
  await expect(page.getByText("Resource: Lichess Practice")).toBeVisible();
  await expect(page.getByText("Practice candidate selection.")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Start Training" }),
  ).toBeVisible();

  await page.getByRole("link", { name: "Training", exact: true }).click();
  await page
    .getByRole("button", { name: "Edit plan Weekly calculation and endgames" })
    .click();
  await page.getByRole("button", { name: `Edit mission on ${day}` }).click();
  await page.getByLabel("Mission date").fill(next);
  await page.getByRole("button", { name: "Apply mission" }).click();
  await expect(page.getByRole("alert")).toHaveText(/rest day/i);
  await page.getByLabel("Approve a one-day budget adjustment").check();
  await page
    .getByRole("spinbutton", { name: "Adjusted budget (minutes)" })
    .fill("22");
  await page.getByRole("button", { name: "Apply mission" }).click();
  await page.getByRole("button", { name: "Save training plan" }).click();
  await expect(page.getByText("Plan saved.")).toBeVisible();
  await page.reload();
  await page
    .getByRole("button", { name: "Edit plan Weekly calculation and endgames" })
    .click();
  if (monday(next) !== start)
    await page.getByRole("button", { name: "Next week" }).click();
  await expect(
    page.getByRole("button", { name: `Edit mission on ${next}` }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Back to programs" }).click();
  await page
    .getByRole("button", { name: "Exercise templates", exact: true })
    .click();
  const editTemplate = page.getByRole("button", {
    name: "Edit template Candidate moves",
  });
  const exerciseName = page.getByRole("textbox", { name: "Exercise name" });
  await editTemplate.press("Enter");
  await expect(exerciseName).toBeFocused();
  await page.getByRole("button", { name: "Cancel template edit" }).click();
  await expect(editTemplate).toBeFocused();
  await editTemplate.click();
  await exerciseName.fill("Candidate moves revised");
  await page
    .getByRole("textbox", { name: "Completion criteria" })
    .fill("Explain a candidate move.");
  await page.getByRole("button", { name: "Save template" }).click();
  const savedTemplate = page.getByRole("heading", {
    name: "Candidate moves revised",
    exact: true,
  });
  await expect(savedTemplate).toBeFocused();

  const archiveTemplate = page.getByRole("button", {
    name: "Archive template Candidate moves revised",
  });
  await archiveTemplate.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Archive Candidate moves revised?" }),
  ).toBeFocused();
  await page.getByRole("button", { name: "Cancel archive" }).click();
  await expect(archiveTemplate).toBeFocused();
  await archiveTemplate.click();
  await page.getByRole("button", { name: "Confirm template archive" }).click();
  await expect(savedTemplate).toBeFocused();
  await expect(
    page.getByRole("button", { name: "Edit template Candidate moves revised" }),
  ).toHaveCount(0);

  await page.getByRole("button", { name: "Programs", exact: true }).click();
  await page
    .getByRole("button", { name: "Edit plan Weekly calculation and endgames" })
    .click();
  if (monday(next) !== start)
    await page.getByRole("button", { name: "Next week" }).click();
  const dayCard = page.getByRole("listitem").filter({
    has: page.getByRole("button", { name: `Edit mission on ${next}` }),
  });
  await dayCard.getByText("View exercises", { exact: true }).click();
  await expect(
    dayCard.getByText("Candidate moves", { exact: true }),
  ).toBeVisible();
  await expect(
    dayCard.getByText("Candidate moves revised", { exact: true }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Back to programs" }).click();
  const archive = page.getByRole("button", {
    name: "Archive plan Weekly calculation and endgames",
  });
  await archive.press("Enter");
  await expect(
    page.getByRole("heading", {
      name: "Archive Weekly calculation and endgames?",
    }),
  ).toBeFocused();
  await page.getByRole("button", { name: "Cancel archive" }).click();
  await expect(archive).toBeFocused();

  await archive.click();
  await page.getByRole("button", { name: "Confirm plan archive" }).click();
  await expect(
    page.getByRole("heading", { name: "Training programs" }),
  ).toBeFocused();
  await page.getByRole("checkbox", { name: "Show archived plans" }).check();
  const view = page.getByRole("button", {
    name: "View plan Weekly calculation and endgames",
  });
  await view.click();
  await expect(page.getByLabel("Program name")).toBeDisabled();
  await expect(
    page.getByRole("button", { name: "Save training plan" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Back to programs" }).click();
  await expect(view).toBeFocused();
  expect(unexpected).toEqual([]);
});
