import { expect, test } from "@playwright/test";

const route = "/analysis/weaknesses";
const api = "/api/analysis/weaknesses";
const game = "12345678-1234-1234-1234-1234567890ab";
const viewer = `/analysis/games/${game}?ply=3`;
const evidence = {
  id: 1,
  game_id: game,
  ply: 3,
  role: "support",
  source_status: "current",
  basis_current: true,
  snapshot: { finding: { viewer } },
};
const hypothesis = {
  id: 1,
  number: 1,
  category: "tactical awareness",
  created_at: "2026-12-01",
  confirmation_current: false,
  alternatives: [],
  evidence: [evidence],
  proposal: {
    statement: "Check opposing mating replies",
    rationale: "Reviewed the board.",
    confidence: "probable",
    archived: false,
  },
};

test("reviews all Weaknesses views, restores scope from the viewer and requires a separate priority approval", async ({
  page,
}, testInfo) => {
  let proposed = false;
  let approved = false;
  let fail = false;
  await page.route("**/api/configuration", (request) =>
    request.fulfill({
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
  await page.route("**/api/analysis/performance?*", (request) =>
    request.fulfill({ json: { cohorts: {} } }),
  );
  await page.route(`**${api}**`, async (request) => {
    const path = new URL(request.request().url()).pathname;
    if (path === api) {
      if (fail)
        return request.fulfill({
          status: 503,
          json: { detail: "Evidence temporarily unavailable." },
        });
      return request.fulfill({
        json: {
          snapshot: {
            id: 1,
            created_at: "2026-12-01",
            sources: { [game]: 1 },
            metrics: { conversion: { errors: 1, supported: false } },
            coverage: {},
            context: {},
            changes: { missed_mate_in_one: [{ status: "contradictory" }] },
          },
          snapshots: [],
          candidates: [],
          hypotheses: [hypothesis],
          active: approved
            ? [{ slot: 1, hypothesis_id: 1, level: "medium" }]
            : [],
        },
      });
    }
    if (path.endsWith("/forms")) return request.fulfill({ json: {} });
    if (request.request().method() === "POST") {
      if (path === `${api}/priorities/proposal`) {
        expect(request.request().postDataJSON().decision).toBe("agree");
        approved = true;
      } else {
        expect(request.request().postDataJSON().action).toBe("activate");
        proposed = true;
      }
      return request.fulfill({ json: null });
    }
    return request.fulfill({
      json: {
        history: [hypothesis],
        reconciled: [],
        priorities: proposed
          ? [
              {
                id: "proposal",
                status: approved ? "approved" : "pending",
                content: { rationale: "Review threat recognition" },
                review: approved ? { decision: "agree" } : null,
              },
            ]
          : [],
        reviews: {
          1: {
            diagnostic_validation: [
              {
                id: "validation",
                outcome: "inconclusive",
                definition: {},
                created_at: "2026-12-01",
                sources_current: false,
                hypothesis_current: true,
                assessment: { integrity_issues: ["stale_evidence"] },
              },
            ],
            training_intervention: [
              {
                id: "intervention",
                outcome: "inconclusive",
                definition: {},
                created_at: "2026-12-01",
                sources_current: true,
                hypothesis_current: true,
                assessment: {
                  practice: { finding: "meets" },
                  real_game_transfer: { finding: "inconclusive" },
                },
              },
            ],
          },
        },
      },
    });
  });
  const screenshot = (name: string) =>
    page.screenshot({
      path: testInfo.outputPath(`${name}.png`),
      fullPage: true,
    });
  await page.goto(`${route}?cohort=rapid`);
  await expect(page.getByText("Insufficient evidence")).toBeVisible();
  await screenshot("overview");
  await page.goto(`${route}?cohort=rapid&view=Hypotheses&hypothesis=1`);
  await expect(
    page.getByText("Supporting evidence and counterevidence"),
  ).toBeVisible();
  await screenshot("hypothesis");
  await page.getByRole("link", { name: "Open position at ply 3" }).click();
  await expect(page).toHaveURL(new RegExp(`/analysis/games/${game}\\?ply=3`));
  await page.getByRole("link", { name: "Weaknesses" }).click();
  await expect(page).toHaveURL(/cohort=rapid&view=Hypotheses&hypothesis=1/);
  await page.getByRole("button", { name: "Diagnostic validation" }).click();
  await expect(page.getByText("Stale evidence")).toBeVisible();
  await screenshot("validation");

  await page.goto(`${route}?view=Priorities&hypothesis=1`);
  await page.getByLabel("Proposed level").selectOption("medium");
  await page.getByLabel("Proposal rationale").fill("Review threat recognition");
  await page.getByRole("button", { name: "Prepare proposal" }).click();
  await expect(page.getByText("No approved priorities.")).toBeVisible();
  await page.getByLabel("Reviewer").fill("Player");
  await page.getByLabel("Decision rationale").fill("Reviewed the evidence.");
  await page.getByRole("button", { name: "Approve proposal" }).click();
  await expect(page.getByText("1 / 3")).toBeVisible();
  await screenshot("priorities");

  await page.goto(`${route}?view=Effectiveness&hypothesis=1`);
  await expect(
    page.getByText("Practice improvement", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Real-game transfer", { exact: true }),
  ).toBeVisible();
  await screenshot("effectiveness");
  fail = true;
  await page.reload();
  await expect(
    page.getByRole("alert").getByText("Evidence temporarily unavailable."),
  ).toBeVisible();
  fail = false;
  await page.getByRole("button", { name: "Reload data" }).click();
  await expect(
    page.getByText("Real-game transfer", { exact: true }),
  ).toBeVisible();
});
