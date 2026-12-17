import { expect, test } from "@playwright/test";
import type { Cohort, Metric, WindowReport } from "../src/performance/api";

const path = "/api/analysis/performance";
const game = "123456781234123412341234567890ab";
const run = "12345678-1234-1234-1234-1234567890cd";
const viewer = `/analysis/games/12345678-1234-1234-1234-1234567890ab?run=${run}`;

const cohort: Cohort = {
  id: "rapid",
  population: 2,
  profiles: {},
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
const missing: Metric = {
  value: null,
  denominator: 0,
  games: 0,
  supported: false,
};
const loss: Metric = {
  value: 5.44,
  numerator: 1088,
  denominator: 10,
  games: 1,
  supported: false,
  comparison: {
    delta: 1.24,
    status: "insufficient_support",
    direction: null,
    game_uncertainty: null,
    session_uncertainty: null,
  },
};

function windowReport(metric: Metric): WindowReport {
  return {
    population: 1,
    analyzed_games: 1,
    coverage: { selected_decisions: 12, missing_pairs: 2 },
    games: [
      {
        id: game,
        source: "source",
        date: "2026-02-05",
        color: "white",
        result: "1-0",
        run_id: run,
        termination: "normal",
        analysis_exclusion: null,
        contributions: { loss: [1088, 10] },
        coverage: { missing_pairs: 2 },
        unknown_outcomes: {},
        episodes: {},
        time_coverage: null,
        phase_opening: { checkpoints: {}, first_error: { status: "unknown" } },
      },
    ],
    metrics: {
      loss: metric,
      preliminary_major: missing,
      concentration: missing,
      converted: missing,
    },
    phase_analytics: {
      opening_snapshots: {},
      first_opening_error: { rate: missing, median_full_move: missing },
      paired_snapshot_change: missing,
      phases: {},
      endgame_material: { grouped: [], exact: [] },
    },
    time_analytics: {
      coverage: {},
      first_exclusions: {},
      means: {},
      frequencies: {},
      status: "no_supported_archive_games",
      rapid_vs_intermediate: {},
    },
    rating: {
      observations: [],
      endpoints: null,
      delta: null,
      missing_rating: 1,
      undated_rating: 0,
    },
  };
}

test("filters comparable windows and opens manifest evidence in the viewer", async ({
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
  let expire = true;
  await page.route(`**${path}/evidence/**`, (route) => {
    expect(new URL(route.request().url()).pathname).toBe(
      `${path}/evidence/manifest/${game}`,
    );
    if (expire)
      return route.fulfill({
        status: 409,
        json: { detail: "Load the current report." },
      });
    return route.fulfill({
      json: {
        evidence: {
          viewer_url: viewer,
          moves: [
            {
              ply: 1,
              viewer_url: `${viewer}&ply=1`,
              loss: 1088,
              metrics: ["loss"],
              phase_strata: ["opening"],
              standard_exclusion: null,
            },
          ],
          time_analytics: null,
          phase_opening: {
            checkpoints: {},
            first_error: { status: "unknown" },
          },
          line_ranks: {},
          reuse: {},
        },
      },
    });
  });
  await page.route(`**${path}*`, (route) => {
    const url = new URL(route.request().url());
    if (url.pathname !== path) return route.fallback();
    const params = url.searchParams;
    if (params.get("color") === "black")
      return route.fulfill({ json: { status: "empty", cohorts: {} } });
    if (!params.has("cohort"))
      return route.fulfill({
        json: {
          status: "select_cohort",
          cohorts: {
            rapid: cohort,
            blitz: {
              ...cohort,
              id: "blitz",
              dimensions: {
                ...cohort.dimensions,
                category: "blitz",
                control: "180",
              },
            },
          },
        },
      });
    expect(params.get("since")).toBe("2026-02-01");
    expect(params.get("until")).toBe("2026-03-01");
    expect(params.get("compare")).toBe("true");
    return route.fulfill({
      json: {
        status: "ready",
        cohorts: { rapid: cohort },
        manifest_id: "manifest",
        period: {
          since: "2026-02-01",
          until: "2026-03-01",
          prior_since: "2026-01-04",
        },
        current: windowReport(loss),
        prior: windowReport({ ...loss, value: 4.2, comparison: undefined }),
      },
    });
  });
  await page.goto("/analysis/performance");
  await expect(page.getByText("Select one comparable cohort")).toBeVisible();
  await page.getByLabel("From (inclusive)").fill("2026-02-01");
  await page.getByLabel("Until (exclusive)").fill("2026-03-01");
  await page.getByLabel("Compare with previous period").check();
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page).toHaveURL(/compare=true/);
  await page
    .getByRole("combobox", { name: "Cohort", exact: true })
    .selectOption("rapid");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(page.getByText("5.44 pp", { exact: true })).toBeVisible();
  await expect(page.getByText("Current minus prior · +1.24 pp")).toBeVisible();
  await expect(
    page.getByText("Insufficient evidence for a trend"),
  ).toBeVisible();

  const evidence = page.getByRole("button", {
    name: /Review evidence for Move quality/,
  });
  await evidence.click();
  const dialog = page.getByRole("dialog", { name: "Move quality" });
  await dialog.getByRole("button", { name: /Inspect game/ }).click();
  await expect(dialog.getByRole("alert")).toContainText(
    "reference is unavailable",
  );
  expire = false;
  await dialog.getByRole("button", { name: "Reload report" }).click();
  await evidence.click();
  await dialog.getByRole("button", { name: /Inspect game/ }).click();
  await dialog.getByRole("link", { name: "Ply 1" }).click();
  await expect(page).toHaveURL(/run=.+&ply=1$/);
  await page.getByRole("link", { name: "Performance", exact: true }).click();
  await expect(page).toHaveURL(/cohort=rapid/);
  await page.getByRole("button", { name: "Phase quality" }).click();
  await expect(
    page.getByRole("heading", { name: "Endgame quality" }),
  ).toBeVisible();
  await page.getByLabel("Player color").selectOption("black");
  await page.getByRole("button", { name: "Apply filters" }).click();
  await expect(
    page.getByRole("heading", { name: "No games available" }),
  ).toBeVisible();
});
