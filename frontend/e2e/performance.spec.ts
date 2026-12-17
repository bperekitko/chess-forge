import { expect, test } from "@playwright/test";

const path = "/api/analysis/performance";
const gameId = "123456781234123412341234567890ab";
const viewer =
  "/analysis/games/12345678-1234-1234-1234-1234567890ab?run=12345678-1234-1234-1234-1234567890cd";
const game = {
  id: gameId,
  white_name: "Player",
  black_name: "Opponent",
  date: "2026-02-05",
  color: "white",
  result: "1-0",
  termination: "normal",
  run_id: "run",
  top_loss_rank: 1,
  contributions: { loss: [1088, 10], score: [1, 1] },
  episodes: {},
};
const other = {
  ...game,
  id: "other",
  black_name: "Second opponent",
  top_loss_rank: null,
  contributions: { score: [0.5, 1] },
};
const cohort = {
  id: "rapid",
  population: 2,
  profiles: { standard: { identity: ["Stockfish", "18"], games: 1 } },
  dimensions: {
    provider: "chess_com",
    setting: "online",
    category: "rapid",
    control: "600",
    rated: true,
    variant: "standard",
    start_type: "standard",
  },
};
const lack = { value: null, denominator: 0, games: 0, supported: false };
const loss = { value: 5.44, denominator: 10, games: 1, supported: false };
const source = {
  population: 3,
  metrics: {
    score: {
      value: 75,
      numerator: 1.5,
      denominator: 2,
      games: 2,
      supported: false,
    },
    win: {
      value: 50,
      numerator: 1,
      denominator: 2,
      games: 2,
      supported: false,
    },
    draw: {
      value: 50,
      numerator: 1,
      denominator: 2,
      games: 2,
      supported: false,
    },
    loss_result: {
      value: 0,
      numerator: 0,
      denominator: 2,
      games: 2,
      supported: false,
    },
    time_forfeit: lack,
  },
  games: [
    { ...game, viewer_url: viewer.split("?")[0], cohort: "rapid" },
    { ...other, viewer_url: "/analysis/games/other", cohort: "blitz" },
  ],
  ratings: {},
};

test("shows unfiltered results, filters optionally, and opens only eligible contribution evidence", async ({
  page,
}) => {
  await page.route("**/api/configuration", (route) =>
    route.fulfill({
      json: {
        configuration: {
          profile: {
            display_name: "Player",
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
  await page.route("**/api/planner/context", (route) =>
    route.fulfill({
      json: {
        schedule: { days: ["monday"], session_minutes: 30 },
        campaign_id: null,
        campaign_goal: null,
      },
    }),
  );
  let expired = true;
  await page.route(`**${path}/evidence/**`, (route) => {
    expect(new URL(route.request().url()).pathname).toBe(
      `${path}/evidence/manifest/${gameId}`,
    );
    if (expired)
      return route.fulfill({ status: 409, json: { detail: "Reload report." } });
    return route.fulfill({
      json: {
        evidence: {
          viewer_url: viewer,
          moves: [
            {
              ply: 1,
              notation: "1.e4",
              viewer_url: `${viewer}&ply=1`,
              loss: 1088,
              metrics: ["loss", "concentration"],
              concentration_top: true,
            },
            {
              ply: 3,
              notation: "2.Nf3",
              viewer_url: `${viewer}&ply=3`,
              loss: 0,
              metrics: ["loss", "concentration"],
              concentration_top: false,
            },
          ],
          time_analytics: null,
        },
      },
    });
  });
  await page.route(`**${path}*`, (route) => {
    const url = new URL(route.request().url());
    if (url.pathname !== path) return route.fallback();
    expect(url.searchParams.get("dashboard")).toBe("true");
    if (url.searchParams.get("color") === "black")
      return route.fulfill({ json: { status: "empty", cohorts: {} } });
    return route.fulfill({
      json: {
        status: "ready",
        cohorts: { rapid: cohort, blitz: { ...cohort, id: "blitz" } },
        selected_cohort: "rapid",
        selected_profile: "standard",
        manifest_id: "manifest",
        method: { points_per_expectation: 2000 },
        current: {
          population: 2,
          analyzed_games: 1,
          games: [game, other],
          metrics: {
            loss,
            preliminary_major: lack,
            concentration: { ...loss, value: 80 },
            converted: lack,
            recovered: lack,
            missed: lack,
          },
          phase_analytics: {
            opening_snapshots: {},
            first_opening_error: { rate: lack, median_full_move: lack },
            paired_snapshot_change: lack,
            phases: { endgame: { loss: lack } },
          },
          time_analytics: {
            coverage: {},
            means: { debit_seconds: lack },
            rapid_vs_intermediate: {
              overall: {
                loss: {
                  adjusted: null,
                  supported: false,
                  sides: {
                    rapid: { common: lack },
                    intermediate: { common: lack },
                  },
                },
              },
            },
          },
        },
        source_results: { current: source },
      },
    });
  });
  await page.goto("/analysis/performance");
  await expect(page.getByText("All included games · 3")).toBeVisible();
  await expect(page.getByText("5.44 pp", { exact: true })).toBeVisible();
  await expect(page.getByText("75%", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("combobox", { name: "Player color" }),
  ).toBeHidden();

  await page
    .getByRole("button", {
      name: "Understand & Improve for Error concentration review",
    })
    .click();
  const dialog = page.getByRole("dialog", { name: "Error concentration" });
  await expect(
    dialog.getByRole("heading", { name: "What it means" }),
  ).toBeVisible();
  await expect(
    dialog.getByText("The share has no preferred direction", { exact: false }),
  ).toBeVisible();
  await expect(
    dialog.getByText("Hypotheses to check.", { exact: true }),
  ).toBeVisible();
  await expect(
    dialog.getByRole("heading", { name: "How to improve" }),
  ).toBeVisible();
  await expect(dialog.locator("details[open]")).toHaveCount(0);
  await expect(
    dialog.getByRole("button", { name: /Inspect game/ }),
  ).toHaveCount(0);
  await dialog.getByText("Methodology", { exact: true }).click();
  await expect(
    dialog.getByText("Share of total expected loss from the highest-loss 10%", {
      exact: false,
    }),
  ).toBeVisible();

  await dialog.getByRole("link", { name: "Tactical warm-up" }).click();
  await expect(
    page.getByRole("heading", { name: "Tactical warm-up" }),
  ).toBeFocused();
  await expect(
    page.getByText("Check the opponent's best reply.", { exact: false }),
  ).toBeVisible();
  await expect(
    page.getByRole("link", { name: "Open Lichess Puzzles" }),
  ).toHaveAttribute("href", "https://lichess.org/training");
  await page.goBack();

  await page
    .getByRole("button", {
      name: "Understand & Improve for Error concentration review",
    })
    .click();
  await dialog.getByText("Supporting evidence", { exact: true }).click();
  await expect(dialog.getByText("Player vs Second opponent")).toHaveCount(0);
  await dialog.getByRole("button", { name: /Inspect game/ }).click();
  await expect(dialog.getByRole("alert")).toContainText("expired");
  expired = false;
  await dialog.getByRole("button", { name: "Reload report" }).click();
  await page
    .getByRole("button", {
      name: "Understand & Improve for Error concentration review",
    })
    .click();
  await dialog.getByText("Supporting evidence", { exact: true }).click();
  await dialog.getByRole("button", { name: /Inspect game/ }).click();
  await expect(dialog.getByRole("link", { name: "2.Nf3" })).toHaveCount(0);
  await dialog.getByRole("link", { name: "1.e4" }).click();
  await expect(page).toHaveURL(/run=.+&ply=1$/);
  await page.getByRole("link", { name: "Performance", exact: true }).click();

  await page
    .getByRole("button", { name: "Phase quality", exact: true })
    .click();
  await page
    .locator(".performance-metric")
    .filter({ hasText: "Endgame loss" })
    .getByRole("button", {
      name: "Understand & Improve for Endgame loss",
    })
    .click();
  const endgameDialog = page.getByRole("dialog", { name: "Endgame loss" });
  await expect(
    endgameDialog.getByText("Lower loss is preferable", { exact: false }),
  ).toBeVisible();
  await endgameDialog.getByRole("link", { name: "Endgame practice" }).click();
  await expect(
    page.getByRole("heading", { name: "Endgame practice" }),
  ).toBeFocused();
  await expect(
    page.getByRole("link", { name: "Open Lichess Practice" }),
  ).toHaveAttribute("href", "https://lichess.org/practice");
  await page.goBack();

  await page.setViewportSize({ width: 390, height: 844 });
  for (const [tab, title] of [
    ["Phase quality", "Opening checkpoints"],
    ["Time management", "Time and decision quality"],
    ["Competitive results", "Results breakdown"],
    ["Overview", "Position outcomes"],
  ] as const) {
    await page.getByRole("button", { name: tab, exact: true }).click();
    await expect(
      page.getByRole("heading", { name: title, exact: true }),
    ).toBeVisible();
    expect(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= window.innerWidth,
      ),
    ).toBe(true);
    await expect(page.locator(".performance-metric")).toHaveCount(4);
    await expect(page.locator(".performance-panel")).toHaveCount(2);
    if (tab === "Time management") {
      await expect(
        page
          .locator(".performance-metric")
          .filter({ hasText: "Time losses" })
          .locator(".performance-number"),
      ).toHaveText("—");
    }
    if (tab === "Competitive results") {
      await expect(
        page
          .locator(".performance-metric")
          .filter({ hasText: "Losses" })
          .locator(".performance-number"),
      ).toHaveText("0");
    }
  }
  await page.locator(".performance-filter > summary").click();
  await page
    .getByRole("combobox", { name: "Player color" })
    .selectOption("black");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(
    page.getByRole("heading", { name: "No games available" }),
  ).toBeVisible();
  await expect(
    page.getByRole("combobox", { name: "Player color" }),
  ).toBeHidden();
  await page.locator(".performance-filter > summary").click();
  await page.getByRole("button", { name: "Reset" }).click();
  await expect(page.getByText("All included games · 3")).toBeVisible();
});
