import { expect, test, type Page } from "@playwright/test";
import type { Corpus, Job, QueueStatus } from "../src/analysis/api";

const overview = "/api/analysis/overview";
const queue = "/api/analysis/jobs";
const game = {
  white_name: "Player",
  black_name: "Opponent",
  played_on: "2026-12-01",
};
const timing = {
  search_ms: 15_000,
  reuse_ms: 0,
  database_ms: 20,
  processing_ms: 15,
};
const emptyEta = { active: null, elapsed: null };

async function setup(page: Page) {
  const corpus: Corpus = {
    total: 1,
    eligible: 0,
    partial: 0,
    without_analysis: 1,
    excluded: 0,
    providers: { pgn: 1, lichess: 0, chess_com: 0 },
    recent: [
      {
        ...game,
        id: "game",
        provider: "pgn",
        user_color: "white",
        white_rating: null,
        black_rating: null,
        coverage: "without_analysis",
        time_control: null,
        result: null,
        has_job: false,
      },
    ],
  };
  const status: QueueStatus = {
    paused: false,
    counts: {
      queued: 0,
      running: 0,
      paused: 0,
      failed: 0,
      completed: 0,
      cancelled: 0,
    },
    eta: emptyEta,
  };
  const job: Job = {
    game,
    sequence: 1,
    status: "running",
    priority: 0,
    reason: null,
    run: { id: "run", game_id: "game", failure: null, incomplete_reason: null },
    progress: {
      standard: { completed: 2, total: 5 },
      critical: { completed: 0, total: null },
    },
    performance: {
      standard: { ...timing, interrupted: timing },
      critical: { ...timing, interrupted: timing },
    },
    eta: { active: { low_ms: 60_000, high_ms: 180_000 }, elapsed: null },
  };
  const state = {
    jobs: [] as Job[],
    code: 200,
    reads: 0,
    engineAvailable: false,
    commands: [] as unknown[],
  };
  await page.route("**/api/configuration", (route) =>
    route.fulfill({
      json: {
        configuration: {
          profile: {
            display_name: "Analysis review",
            chess_com_username: null,
            rating: null,
          },
          schedule: { days: ["monday"], session_minutes: 30 },
          campaign: null,
          revision: 1,
        },
      },
    }),
  );
  await page.route(`**${overview}`, (route) => {
    state.reads += 1;
    return route.fulfill({
      status: state.code,
      json:
        state.code === 200
          ? corpus
          : {
              detail:
                state.code === 503
                  ? "Backup restoration in progress."
                  : "Backend error.",
            },
    });
  });
  await page.route("**/api/engines", (route) =>
    route.fulfill({
      json: {
        host: { supported: true },
        job: null,
        selected: state.engineAvailable
          ? {
              status: "available",
              installation: { name: "Stockfish", reported_version: "19" },
            }
          : null,
      },
    }),
  );
  await page.route("**/api/engines/resources", (route) =>
    route.fulfill({
      json: {
        requested: { profile: "eco" },
        error: null,
        resolved: state.engineAvailable
          ? { profile: "eco", effective: { threads: 2, hash_mib: 128 } }
          : null,
      },
    }),
  );
  await page.route("**/api/engines/benchmarks/active", (route) =>
    route.fulfill({ status: 404, json: {} }),
  );
  await page.route(`**${queue}/**`, async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (route.request().method() === "GET")
      return route.fulfill({ json: status });
    const body = route.request().postDataJSON();
    state.commands.push(body);
    if (path.endsWith("/status")) status.paused = body.paused;
    else if (path.endsWith("/standard")) {
      corpus.recent[0].has_job = true;
      state.jobs = [job];
    } else {
      switch (body.action) {
        case "pause":
          job.status = "paused";
          job.reason = "thermal_critical";
          break;
        case "resume":
          job.status = "running";
          job.reason = null;
          break;
        case "priority":
          job.priority = body.priority;
          break;
        case "cancel":
          job.status = "cancelled";
          break;
        case "retry":
        case "reanalyze":
          job.status = "running";
          job.reason = null;
          break;
      }
    }
    return route.fulfill({ json: path.endsWith("/status") ? status : job });
  });
  await page.route(`**${queue}?*`, (route) => {
    const query = new URL(route.request().url()).searchParams;
    return route.fulfill({
      json: state.jobs
        .filter(
          ({ sequence, status }) =>
            sequence > Number(query.get("after")) &&
            (query.get("active_only") !== "true" ||
              ["queued", "running", "paused"].includes(status)),
        )
        .slice(0, Number(query.get("limit"))),
    });
  });
  return { corpus, job, state, status };
}

test("overview handles import-only, queue commands, independent progress and ETA", async ({
  page,
}) => {
  const { job, state } = await setup(page);
  state.engineAvailable = true;
  await page.goto("/analysis");
  await expect(
    page.getByRole("heading", { name: "Analysis overview" }),
  ).toBeVisible();
  await expect(page.getByText("Queue is empty.")).toBeVisible();
  await expect(page.getByText("2 / 128 MiB")).toBeVisible();

  await page
    .getByRole("button", { name: "Analyze Player vs Opponent" })
    .click();
  await expect(
    page.getByRole("progressbar", { name: "Standard positions" }),
  ).toHaveAttribute("value", "2");
  await expect(
    page.getByText("Critical candidates · 0 processed, total unknown"),
  ).toBeVisible();
  await expect(page.getByText("Active time remaining · 1–3 min")).toBeVisible();
  await expect(
    page.getByText("Queue-relative ETA · Unavailable").first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Pause queue", exact: true }).click();
  await expect(
    page.getByText("Queue-relative ETA · Unavailable while paused"),
  ).toBeVisible();
  await page.getByRole("button", { name: "Resume queue", exact: true }).click();
  const controls = page.getByRole("group", {
    name: /Controls for Player vs Opponent/,
  });
  await controls.getByRole("button", { name: "Pause", exact: true }).click();
  await expect(
    page.getByText("Paused because the engine reached its thermal limit."),
  ).toBeVisible();
  await controls.getByRole("button", { name: "Resume", exact: true }).click();
  await controls.getByRole("spinbutton", { name: "Priority" }).fill("40");
  await controls.getByRole("button", { name: "Set priority" }).click();
  await expect.poll(() => job.priority).toBe(40);
  await controls.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(page.getByText("No active jobs.")).toBeVisible();
  await page.getByRole("combobox", { name: "Show" }).selectOption("all");
  await controls
    .getByRole("button", { name: "Reanalyze", exact: true })
    .click();
  expect(state.commands).toEqual([
    { game_id: "game" },
    { paused: true },
    { paused: false },
    { action: "pause" },
    { action: "resume" },
    { action: "priority", priority: 40 },
    { action: "cancel" },
    { action: "reanalyze" },
  ]);
});

test("narrow viewport, keyboard navigation, pagination, errors and polling cleanup", async ({
  page,
}) => {
  const { corpus, job, state, status } = await setup(page);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.clock.install();
  corpus.total = 0;
  corpus.without_analysis = 0;
  corpus.recent = [];
  state.code = 503;
  await page.goto("/analysis");
  await expect(
    page.getByText(/Temporarily unavailable.*Backup restoration/),
  ).toBeVisible();
  state.code = 200;
  await page.getByRole("button", { name: "Retry loading analysis" }).focus();
  await page.keyboard.press("Enter");
  await expect(page.getByText(/No imported games/)).toBeVisible();
  await expect(page.getByText("No engine selected")).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );

  job.status = "failed";
  job.reason = "Search failed.";
  state.jobs = Array.from({ length: 11 }, (_, i) =>
    i === 0
      ? job
      : {
          ...job,
          sequence: i + 1,
          run: { ...job.run, id: `run-${i + 1}` },
        },
  );
  status.counts.failed = 11;
  await page.clock.fastForward(12_100);
  await expect(page.getByRole("button", { name: "Next" })).toBeEnabled();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByRole("group", { name: /job 11/ })).toBeVisible();
  await page.getByRole("button", { name: "Previous" }).click();
  await page
    .getByRole("group", { name: /job 1$/ })
    .getByRole("button", { name: "Retry" })
    .click();
  await expect.poll(() => state.commands.at(-1)).toEqual({ action: "retry" });
  state.code = 500;
  await page.clock.fastForward(12_100);
  await expect(page.getByText("Backend error.")).toBeVisible();
  await page.getByRole("button", { name: "Engine Settings" }).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/\/settings\?tab=engine$/);
  const stopped = state.reads;
  await page.clock.fastForward(30_000);
  expect(state.reads).toBe(stopped);
});
