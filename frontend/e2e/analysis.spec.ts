import { expect, test, type Page } from "@playwright/test";
import type {
  Corpus,
  Job,
  LibraryGame,
  QueueStatus,
} from "../src/analysis/api";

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
      waiting_ms: 5_000,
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
        resolved: null,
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
  await expect(page.getByText("Stockfish", { exact: true })).toBeVisible();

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
  await expect(page.getByText(/Recorded active processing/)).toBeVisible();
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
  await expect(
    page
      .getByRole("group", { name: /job 1$/ })
      .getByRole("button", { name: "Pause", exact: true }),
  ).toBeEnabled();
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

test("Games navigation, page selection, confirmation and diagnostic controls", async ({
  page,
}) => {
  const { corpus, state } = await setup(page);
  const recent = corpus.recent[0];
  const games: LibraryGame[] = [
    {
      ...recent,
      id: "fresh-game",
      providers: ["pgn", "lichess"],
      active_job: null,
      has_completed_run: false,
      included_in_diagnostics: true,
    },
    {
      ...recent,
      id: "completed-game",
      black_name: "Historical opponent",
      coverage: "eligible",
      providers: ["pgn"],
      active_job: null,
      has_completed_run: true,
      included_in_diagnostics: true,
    },
  ];
  let query = new URLSearchParams();
  let restore = false;
  let conflict = true;
  const batches: unknown[] = [];
  await page.route("**/api/games?*", (route) => {
    query = new URL(route.request().url()).searchParams;
    if (restore)
      return route.fulfill({
        status: 503,
        json: { detail: "Restoring a backup." },
      });
    const filtered = query.get("q") === "missing";
    return route.fulfill({
      json: {
        games: filtered
          ? []
          : Number(query.get("page")) === 1
            ? games
            : games.slice(1),
        total: filtered ? 0 : 26,
      },
    });
  });
  await page.route("**/api/analysis/jobs/standard/batch", (route) => {
    batches.push(route.request().postDataJSON());
    if (conflict)
      return route.fulfill({
        status: 409,
        json: { detail: "An active job already exists." },
      });
    games[1].active_job = "queued";
    return route.fulfill({ status: 201, json: [] });
  });
  await page.route("**/api/games/fresh-game/diagnostics", (route) => {
    games[0].included_in_diagnostics = route.request().postDataJSON().included;
    return route.fulfill({ status: 204 });
  });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto("/analysis");
  await page.getByRole("link", { name: "View all games" }).click();
  await expect(page).toHaveURL(/\/analysis\/games$/);
  await expect(
    page.getByRole("heading", { name: "Game library" }),
  ).toBeVisible();
  await page.goBack();
  await expect(
    page.getByRole("heading", { name: "Analysis overview" }),
  ).toBeVisible();
  await page.goForward();
  await page.reload();
  const results = page.getByRole("region", { name: "Game library results" });
  await expect(results.getByText("Lichess", { exact: true })).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);

  const all = page.getByRole("checkbox", {
    name: "Select all games on this page",
  });
  await all.focus();
  await page.keyboard.press("Space");
  await expect(page.getByText("26 games · 2 selected")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Analyze / reanalyze selected" }),
  ).toBeDisabled();
  await expect(
    page.getByRole("button", { name: "Engine Settings" }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Next" }).click();
  await expect(page.getByText("Page 2 of 2")).toBeVisible();
  await expect(page.getByText("26 games · 0 selected")).toBeVisible();

  state.engineAvailable = true;
  await page.reload();
  await expect(page.getByText("Page 1 of 2")).toBeVisible();
  await page.getByRole("textbox", { name: "Time control" }).fill("600+5");
  await page
    .getByRole("combobox", { name: "Color", exact: true })
    .selectOption("white");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect
    .poll(() => [query.get("time_control"), query.get("color")])
    .toEqual(["600+5", "white"]);
  await page
    .getByRole("button", {
      name: "Exclude Player vs Opponent from diagnostics",
    })
    .click();
  await expect(
    page.getByRole("button", {
      name: "Include Player vs Opponent in diagnostics",
    }),
  ).toBeVisible();

  await all.check();
  const analyze = page.getByRole("button", {
    name: "Analyze / reanalyze selected",
  });
  page.once("dialog", (dialog) => dialog.dismiss());
  await analyze.click();
  expect(batches).toEqual([]);
  page.once("dialog", (dialog) => dialog.accept());
  await analyze.click();
  await expect(page.getByRole("alert")).toHaveText(
    "An active job already exists.",
  );
  conflict = false;
  page.once("dialog", (dialog) => dialog.accept());
  await analyze.click();
  expect(batches.at(-1)).toEqual([
    { game_id: "fresh-game", fresh: false },
    { game_id: "completed-game", fresh: true },
  ]);
  await expect(page.getByText("queued", { exact: true })).toBeVisible();
  await expect(
    results.getByText("Fully analyzed", { exact: true }),
  ).toBeVisible();
  await page
    .getByRole("checkbox", { name: /Select Player vs Historical opponent/ })
    .check();
  await expect(analyze).toBeDisabled();
  await expect(
    page.getByText("Deselect games with active jobs before starting analysis."),
  ).toBeVisible();

  restore = true;
  await page.getByRole("searchbox", { name: "Search players" }).fill("missing");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page.getByRole("alert")).toHaveText("Restoring a backup.");
  restore = false;
  await page.getByRole("button", { name: "Retry" }).click();
  await expect(page.getByText("No matching games.")).toBeVisible();

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByRole("button", { name: "Reset", exact: true }).click();
  await expect(
    page.getByRole("columnheader", { name: "Diagnostics" }),
  ).toBeVisible();
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(1440);
});

test("replays deep links, synchronizes evidence and preserves run history", async ({
  page,
}) => {
  const { corpus } = await setup(page);
  const gameId = "00000000-0000-4000-8000-000000000001";
  const completeId = "00000000-0000-4000-8000-000000000002";
  const failedId = "00000000-0000-4000-8000-000000000003";
  const runningId = "00000000-0000-4000-8000-000000000004";
  const path = `/analysis/games/${gameId}`;
  const api = `/api/games/${gameId}`;
  corpus.recent[0].id = gameId;
  const detail = {
    ...corpus.recent[0],
    user_color: "black",
    primary_source: { provider: "pgn", pgn_filename: "custom.pgn" },
    opening: null,
    eco: null,
    termination: null,
    rated: null,
    time_class: null,
    notes: null,
    initial_clock_ms: 60_000,
    moves: [
      { san: "d5", uci: "d7d5", clock_remaining_ms: 42000, elapsed_ms: null },
      { san: "exd6", uci: "e5d6", clock_remaining_ms: null, elapsed_ms: null },
      { san: "Kf7", uci: "e8f7", clock_remaining_ms: null, elapsed_ms: null },
      { san: "a8=Q", uci: "a7a8q", clock_remaining_ms: null, elapsed_ms: null },
    ],
  };
  const makeRun = (
    id: string,
    status: string,
    eligibility: string,
    created_at_ms: number,
  ) => ({
    id,
    game_id: gameId,
    status,
    created_at_ms,
    engine_name: "TestFish",
    engine_version: "1",
    engine_sha256: "a".repeat(64),
    failure: status === "failed" ? "Search interrupted" : null,
    incomplete_reason: null,
    job_status: status === "incomplete" ? "running" : null,
    coverage: {
      eligibility,
      comparable: eligibility === "eligible",
      positions_total: 5,
      positions_recorded: 3,
      positions_eligible: 3,
      moves_recorded: 2,
    },
  });
  const complete = makeRun(completeId, "completed", "eligible", 1);
  const failed = makeRun(failedId, "failed", "partial", 2);
  const active = makeRun(runningId, "incomplete", "partial", 3);
  const reads: string[] = [];
  let runs = [active, failed, complete];
  function observation(
    position_index: number,
    cp: number | null,
    mate: number | null = null,
  ) {
    return {
      id: `standard-${position_index}`,
      position_index,
      purpose: "standard",
      root_move: null,
      eligibility: "eligible",
      terminal_outcome: null,
      lines: [
        {
          rank: 1,
          pv: position_index === 0 ? ["d7d5"] : [],
          cp,
          mate,
          mate_winner: mate === null ? null : "black",
          bound: null,
        },
      ],
    };
  }
  let gameFails = true;
  let replayFails = true;
  let historyFails = true;
  let evidenceFails = true;
  const unavailable = { status: 503, json: { detail: "Read failed." } };
  await page.route(`**${api}`, (route) =>
    route.fulfill(gameFails ? unavailable : { json: detail }),
  );
  await page.route(`**${api}/analysis`, (route) =>
    route.fulfill(historyFails ? unavailable : { json: runs }),
  );
  await page.route(`**${api}/replay`, (route) =>
    route.fulfill(
      replayFails
        ? unavailable
        : {
            json: [
              ["4k3/P2p4/8/4P3/8/8/8/4K3", "black", 23],
              ["4k3/P7/8/3pP3/8/8/8/4K3", "white", 24],
              ["4k3/P7/3P4/8/8/8/8/4K3", "black", 24],
              ["8/P4k2/3P4/8/8/8/8/4K3", "white", 25],
              ["Q7/5k2/3P4/8/8/8/8/4K3", "black", 25],
            ].map(([placement, turn, fullmove]) => ({
              placement,
              turn,
              fullmove,
              check_square: null,
              mate: false,
            })),
          },
    ),
  );
  await page.route("**/api/analysis/runs/*", (route) => {
    const id = route.request().url().split("/").at(-1);
    const run = runs.find((entry) => entry.id === id);
    if (evidenceFails) return route.fulfill(unavailable);
    reads.push(id ?? "");
    return route.fulfill({
      json: {
        run,
        principal_variations: {
          "standard-0": ["d5"],
          reference: ["Kf7", "a8=Q"],
          forced: ["d5"],
        },
        comparable_plies: run === complete ? [1] : [],
        positions:
          run === complete
            ? [
                observation(0, 23),
                observation(1, 1234),
                observation(3, null, -2),
                {
                  ...observation(4, null),
                  terminal_outcome: "white",
                  terminal_reason: "checkmate",
                },
                {
                  ...observation(2, 900),
                  id: "other-root",
                  purpose: "critical_reference",
                },
                {
                  ...observation(0, 85),
                  id: "reference",
                  purpose: "critical_reference",
                  lines: [
                    { ...observation(0, 85).lines[0], pv: ["e8f7", "a7a8q"] },
                  ],
                },
                {
                  ...observation(0, 30),
                  id: "forced",
                  purpose: "critical_played",
                  root_move: "d7d5",
                },
              ]
            : [observation(0, -26)],
        moves:
          run === complete
            ? [
                {
                  ply: 1,
                  before_id: "standard-0",
                  after_id: "standard-1",
                  verification_reference_id: "reference",
                  verification_id: "forced",
                  verification_status: "verified",
                  verified_classification: "mistake",
                  preliminary_classification: "blunder",
                  unresolved_reason: null,
                },
                {
                  ply: 2,
                  before_id: "standard-1",
                  after_id: "missing",
                  verification_status: "verified",
                  verified_classification: "blunder",
                },
                {
                  ply: 3,
                  before_id: "missing",
                  after_id: "standard-3",
                  verification_status: "pending",
                  preliminary_classification: "inaccuracy",
                },
              ]
            : run === failed
              ? [
                  {
                    ply: 1,
                    before_id: "standard-0",
                    after_id: "missing",
                    verification_reference_id: "missing",
                    verification_id: null,
                    verification_status: "unresolved",
                    preliminary_classification: "inaccuracy",
                    verified_classification: null,
                    unresolved_reason: "active_search_budget",
                  },
                ]
              : [],
        critical: [],
      },
    });
  });
  await page.route("**/api/games?*", (route) =>
    route.fulfill({
      json: {
        games: [
          {
            ...detail,
            providers: ["pgn"],
            active_job: null,
            has_completed_run: true,
            included_in_diagnostics: true,
          },
        ],
        total: 1,
      },
    }),
  );
  await page.route(/https?:\/\/(?!127\.0\.0\.1)/, (route) => route.abort());
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${path}?ply=1`);
  const evaluation = page.locator(".viewer-value");
  await expect(page.getByText("Read failed.").first()).toBeVisible();
  gameFails = false;
  await page.getByRole("button", { name: "Retry game request" }).click();
  await expect(
    page.getByRole("button", { name: "Retry run history" }),
  ).toBeVisible();
  replayFails = false;
  await page.getByRole("button", { name: "Retry game request" }).click();
  historyFails = false;
  await page.getByRole("button", { name: "Retry run history" }).click();
  await expect(
    page.getByRole("button", { name: "Retry evidence request" }),
  ).toBeVisible();
  evidenceFails = false;
  await page.getByRole("button", { name: "Retry evidence request" }).click();
  await expect(evaluation).toHaveText("+12.34");
  await expect(
    page.getByRole("button", { name: "23… d5, Mistake" }),
  ).toHaveAttribute("aria-current", "step");
  const review = page.getByRole("tabpanel", { name: "Review" });
  await expect(review).toContainText("1 confirmed · 1 suspected");
  await expect(review).toContainText("2 of 2 of your moves");
  await expect(review.getByRole("heading", { name: "Blunder" })).toHaveCount(0);
  await expect(review.getByRole("heading", { name: "Mistake" })).toBeVisible();
  await expect(
    review.getByRole("heading", { name: "Inaccuracy" }),
  ).toBeVisible();
  const suspected = review.getByRole("button", {
    name: "24… Kf7, Suspected Inaccuracy",
  });
  await expect(suspected).toHaveAttribute("data-suspected", "true");
  await suspected.click();
  await expect(page).toHaveURL(`${path}?ply=3`);
  await review.getByRole("button", { name: "23… d5, Mistake" }).click();
  await expect(page).toHaveURL(`${path}?ply=1`);
  const reviewTab = page.getByRole("tab", { name: "Review" });
  const movesTab = page.getByRole("tab", { name: "Moves" });
  await reviewTab.focus();
  await page.keyboard.press("ArrowRight");
  await expect(movesTab).toBeFocused();
  await expect(page).toHaveURL(`${path}?ply=1`);
  const movesPanel = page.getByRole("tabpanel", { name: "Moves" });
  await movesPanel.getByRole("button", { name: "24. exd6, Blunder" }).click();
  await expect(page).toHaveURL(`${path}?ply=2`);
  await movesPanel.getByRole("button", { name: "23… d5, Mistake" }).click();
  await reviewTab.click();

  await expect(page.locator(".viewer-square").first()).toHaveAttribute(
    "data-square",
    "h1",
  );
  await expect(page.locator("[data-square=d5]")).toHaveAttribute(
    "data-last",
    "true",
  );
  await expect(page.getByLabel("black recorded clock")).toHaveText("0:42");
  await expect(page.getByLabel("white recorded clock")).toHaveText("1:00");
  const pv = page.getByText("Kf7 a8=Q", { exact: true });
  const comparison = page.getByText(
    /Same-position comparison · Best \+0.85 · Played \+0.30/,
  );
  await expect(pv).toBeHidden();
  await expect(comparison).toBeHidden();
  await expect(page.getByText(/Engine SHA-256/)).toBeHidden();
  await page.getByText("Evidence details", { exact: true }).click();
  await expect(pv).toBeVisible();
  await expect(comparison).toBeVisible();
  await expect(page.getByText(/Engine SHA-256/)).toBeVisible();
  await page.getByText("Evidence details", { exact: true }).click();
  await page.getByRole("button", { name: "Preview best move" }).click();
  await expect(
    page.getByRole("group", { name: /Board at ply 0/ }),
  ).toBeVisible();
  await expect(page.getByLabel("black recorded clock")).toHaveText("1:00");
  const arrow = page.getByRole("img", {
    name: "Best move arrow from e8 to f7",
  });
  await expect(arrow.locator("line")).toHaveAttribute("x1", "3.5");
  await expect(arrow.locator("line")).toHaveAttribute("y1", "7.5");
  await page.getByRole("button", { name: "Flip board" }).click();
  await expect(arrow.locator("line")).toHaveAttribute("x1", "4.5");
  await expect(arrow.locator("line")).toHaveAttribute("y1", "0.5");
  await page.getByRole("button", { name: "Flip board" }).click();
  await page.getByRole("button", { name: "Return to played position" }).click();
  await expect(arrow).toHaveCount(0);
  await expect(page).toHaveURL(`${path}?ply=1`);
  await expect(
    page.getByRole("button", { name: "23… d5, Mistake" }),
  ).toHaveAttribute("aria-current", "step");
  await expect
    .poll(() =>
      page
        .locator(".viewer-board img")
        .evaluateAll((pieces) =>
          pieces.every(
            (piece) =>
              piece instanceof HTMLImageElement &&
              piece.complete &&
              piece.naturalWidth > 0,
          ),
        ),
    )
    .toBe(true);
  for (const color of ["w", "b"]) {
    for (const piece of "KQRBNP")
      expect(
        (await page.request.get(`/assets/chessnut/${color}${piece}.svg`)).ok(),
      ).toBe(true);
  }
  expect(
    await page.evaluate(() => document.documentElement.scrollWidth),
  ).toBeLessThanOrEqual(390);
  let previousBoardWidth = 0;
  for (const [width, height] of [
    [390, 844],
    [1920, 1080],
    [2560, 1440],
    [3840, 2160],
  ]) {
    await page.setViewportSize({ width, height });
    const board = (await page.locator(".viewer-board").boundingBox())!;
    expect(board.width).toBeGreaterThan(previousBoardWidth + 250);
    expect(board.width).toBeLessThanOrEqual(height);
    expect(Math.abs(board.width - board.height)).toBeLessThan(1);
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    previousBoardWidth = board.width;
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole("button", { name: "Flip board" }).click();
  await expect(page.locator(".viewer-square").first()).toHaveAttribute(
    "data-square",
    "a8",
  );
  await page.keyboard.press("ArrowRight");
  await expect(evaluation).toHaveText("Unavailable");
  await expect(
    page.getByRole("img", { name: "White pawn on d6" }),
  ).toBeVisible();
  expect(await page.locator(".viewer-score").count()).toBe(1);
  const timeline = page.getByRole("img", {
    name: "White-centric evaluation timeline",
  });
  const box = (await timeline.boundingBox())!;
  await timeline.click({
    position: { x: (box.width * 476) / 640, y: box.height / 2 },
  });
  await expect(evaluation).toHaveText("Black mates in 2");
  await page.keyboard.press("End");
  await expect(evaluation).toHaveText("White wins · checkmate");
  await page.getByRole("button", { name: "Previous error" }).click();
  await expect(evaluation).toHaveText("Black mates in 2");
  await page.getByRole("button", { name: "Previous error" }).click();
  await expect(evaluation).toHaveText("+12.34");

  await page.getByLabel("Analysis run").selectOption(failedId);
  await expect(evaluation).toHaveText("Unavailable");
  await expect(page.getByText(/Search interrupted/)).toBeHidden();
  await page.getByText("Evidence details", { exact: true }).click();
  await expect(page.getByText(/Search interrupted/)).toBeVisible();
  await page.getByText("Evidence details", { exact: true }).click();
  await expect(
    page.getByRole("button", { name: "23… d5, Suspected Inaccuracy" }),
  ).toBeVisible();
  await expect(
    page.getByText("d5 (preliminary)", { exact: true }),
  ).toBeVisible();
  const reason = page.getByText(
    "The run used its search time before verification could finish.",
  );
  await expect(reason).toBeHidden();
  await expect(
    page.getByText("active_search_budget", { exact: true }),
  ).toBeHidden();
  await expect(review).toContainText("0 confirmed · 1 suspected");
  await expect(review).toContainText("1 of 2 of your moves");
  await expect(page.getByText(/Partial evidence/)).toBeVisible();
  await page.getByText("Evidence details", { exact: true }).click();
  await expect(reason).toBeVisible();
  await expect(
    page.getByText("active_search_budget", { exact: true }),
  ).toBeVisible();
  await page.getByText("Evidence details", { exact: true }).click();
  await page.getByRole("button", { name: "Preview best move" }).click();
  await page.goBack();
  await expect(evaluation).toHaveText("+12.34");
  await expect(
    page.getByRole("button", { name: "Preview best move" }),
  ).toBeVisible();
  expect(reads).toEqual([completeId, failedId]);
  await page.goForward();
  await page.reload();
  await expect(page.getByLabel("Analysis run")).toHaveValue(failedId);
  await page.keyboard.press("Home");
  await expect(evaluation).toHaveText("-0.26");
  await page.getByRole("button", { name: "Play replay" }).click();
  await expect(page).toHaveURL(/ply=1$/);
  await page.getByRole("button", { name: "Pause replay" }).click();
  await page.waitForTimeout(1000);
  await expect(page).toHaveURL(/ply=1$/);

  await page.goto(`${path}?run=00000000-0000-4000-8000-000000000099&ply=999`);
  await expect(page.getByText(/Invalid ply reference/)).toBeVisible();
  await expect(page.getByText(/Invalid analysis run reference/)).toBeVisible();
  await page.getByRole("button", { name: "Go to first position" }).click();
  await expect(
    page.getByRole("group", { name: /Board at ply 0/ }),
  ).toBeVisible();
  await page.getByRole("link", { name: "← Game library" }).click();
  await page.getByRole("link", { name: /Player.*Opponent/ }).click();
  await expect(page).toHaveURL(path);
  await page.getByLabel("Analysis run").selectOption(runningId);
  await expect(evaluation).toHaveText("-0.26");
  await page.getByRole("button", { name: "Play replay" }).click();
  await page.getByRole("link", { name: "← Game library" }).click();
  const lastRead = reads.length;
  await page.waitForTimeout(4300);
  await expect(page).toHaveURL("/analysis/games");
  expect(reads).toHaveLength(lastRead);

  runs = [];
  await page.goto("/analysis");
  await page.getByRole("link", { name: "Player vs Opponent" }).click();
  await expect(page.getByLabel("Analysis run")).toHaveValue("");
  await expect(evaluation).toHaveText("Unavailable");
  await expect(page.getByText("Analysis unavailable.")).toBeVisible();
  await expect(page.getByLabel("white recorded clock")).toHaveText("1:00");
  await page.getByRole("link", { name: "← Analysis overview" }).click();
  await expect(page).toHaveURL("/analysis");
  await page.getByRole("link", { name: "View all games" }).click();
  await expect(page).toHaveURL("/analysis/games");
  await page.getByRole("link", { name: /Player.*Opponent/ }).click();
  await expect(page).toHaveURL(path);
  await expect(
    page.getByRole("group", { name: /Board at ply 0/ }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "← Game library" }),
  ).toBeVisible();
});
