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
  alternatives: [] as number[],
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
  let pendingValidation = false;
  let knownConversion = 0;
  let scopePrepared = false;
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
    request.fulfill({
      json: {
        selected_cohort: "rapid",
        selected_profile: "current",
        selected_depth: 16,
        cohorts: {
          rapid: {
            id: "rapid",
            profiles: { current: {}, older: {} },
            dimensions: {
              category: "rapid",
              control: "600",
              rated: true,
              provider: "chess_com",
              variant: "standard",
              setting: "online",
            },
          },
        },
      },
    }),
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
          snapshot: scopePrepared
            ? {
                id: 1,
                created_at: "2026-12-01",
                sources: { [game]: 1 },
                metrics: {
                  conversion: {
                    errors: 0,
                    known: knownConversion,
                    unknown: 0,
                    supported: false,
                  },
                  missed_mate_in_one: { errors: 0, known: 0 },
                  allowed_mate_in_one: { errors: 1, known: 3 },
                },
                coverage: {},
                context: {},
                changes: { missed_mate_in_one: [{ status: "contradictory" }] },
              }
            : null,
          snapshots: [],
          candidates: [
            {
              rule: "allowed_mate_in_one",
              statement: "Allowed avoidable mate in one",
              fresh: true,
              review_needed: true,
              hypothesis_id: null,
              hypothesis_proposal: "create",
              limitations: ["Exact board outcome"],
              findings: [
                {
                  ...evidence,
                  viewer,
                  error: true,
                  position: "8/8/8/8/8/8/1k6/K7 w - -",
                },
              ],
              metric: { errors: 1, known: 3 },
            },
          ],
          hypotheses: [
            {
              ...hypothesis,
              workflow: {
                can_start_intervention: true,
                pending_validation: pendingValidation ? "validation" : null,
              },
            },
          ],
          active: approved
            ? [{ slot: 1, hypothesis_id: 1, level: "medium" }]
            : [],
        },
      });
    }
    if (path.endsWith("/forms")) return request.continue();
    if (path === `${api}/games`) return request.fulfill({ json: [] });
    if (request.request().method() === "POST") {
      if (path === `${api}/refresh`) {
        expect(request.request().postDataJSON()).toEqual({
          cohort: "rapid",
          analysis_profile: "current",
          attained_depth: "16",
        });
        scopePrepared = true;
      } else if (path === `${api}/priorities/proposal`) {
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
                outcome: pendingValidation ? "pending" : "inconclusive",
                definition: {},
                created_at: "2026-12-01",
                sources_current: pendingValidation,
                hypothesis_current: true,
                assessment: pendingValidation
                  ? null
                  : { integrity_issues: ["stale_evidence"] },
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
  const scopedRequest = page.waitForRequest((request) => {
    const url = new URL(request.url());
    return (
      url.pathname === api &&
      url.searchParams.get("cohort") === "rapid" &&
      url.searchParams.get("analysis_profile") === "current" &&
      url.searchParams.get("attained_depth") === "16"
    );
  });
  await page.goto(route);
  await scopedRequest;
  await expect(page.getByText("Automatic scope")).toContainText(
    "1 source game",
  );
  await expect(
    page.getByRole("navigation", { name: "Weaknesses views" }),
  ).toHaveCount(0);
  await expect(
    page.locator(".weakness-adaptive .button-primary:visible"),
  ).toHaveCount(1);
  await screenshot("overview");
  await page.getByRole("button", { name: "Review findings" }).click();
  await expect(
    page.getByRole("heading", { name: "What your games reveal" }),
  ).toBeVisible();
  await expect(page.getByText("No known opportunities yet")).toBeVisible();
  await expect(page.getByText("Across 3 known opportunities")).toBeVisible();
  await page.getByText("Converting advantages", { exact: true }).click();
  await expect(page.getByText("No known outcomes yet.")).toBeVisible();
  await expect(
    page.getByText("Insufficient evidence for a reliable rate."),
  ).toBeVisible();
  await screenshot("insights");
  await page.getByRole("button", { name: "Investigate this pattern" }).click();
  await expect(
    page.getByRole("heading", { name: "What we know" }),
  ).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "What remains open" }),
  ).toBeVisible();
  await expect(
    page.locator(".weakness-adaptive .button-primary:visible"),
  ).toHaveCount(1);
  await screenshot("adaptive-card");
  await page.getByText("View supporting details").click();
  await page.getByRole("link", { name: "Open position at ply 3" }).click();
  await page.getByRole("link", { name: "Weaknesses" }).click();
  await expect(page).toHaveURL(
    /cohort=rapid.*view=Adaptive\+Card&candidate=allowed_mate_in_one/,
  );
  await page.goto(`${route}?view=Adaptive+Card&hypothesis=1`);
  await page.getByText("More training and review options").click();
  await page
    .getByRole("button", { name: "Review experimental training" })
    .click();
  await expect(page).toHaveURL(/view=Effectiveness&hypothesis=1&edit=true/);
  await page.goto(`${route}?cohort=rapid&view=Hypotheses&hypothesis=1`);
  await expect(
    page.getByText("Supporting evidence and counterevidence"),
  ).toBeVisible();
  await screenshot("hypothesis");
  await page.getByRole("link", { name: "Open position at ply 3" }).click();
  await expect(page).toHaveURL(new RegExp(`/analysis/games/${game}\\?ply=3`));
  await page.getByRole("link", { name: "Weaknesses" }).click();
  await expect(page).toHaveURL(/cohort=rapid.*view=Hypotheses&hypothesis=1/);
  await page.getByRole("button", { name: "Diagnostic validation" }).click();
  await expect(page.getByText("Stale evidence")).toBeVisible();
  await screenshot("validation");

  pendingValidation = true;
  await page.goto(route);
  await page
    .getByRole("button", { name: "Continue diagnostic review" })
    .click();
  await page.getByRole("button", { name: "Resume validation" }).click();
  await expect(page).toHaveURL(/review=validation&record=validation/);
  await expect(page.locator("#review-validation details[open]")).toContainText(
    "Record measurements and review",
  );
  pendingValidation = false;
  knownConversion = 3;
  await page.goto(`${route}?view=Insights&insight=conversion`);
  await expect(
    page.getByText("0 of 3 games with a known result", { exact: false }),
  ).toBeVisible();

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

test("authors and revises structured evidence, checks the roster and previews without saving", async ({
  page,
}, testInfo) => {
  const alternate = {
    ...hypothesis,
    id: 2,
    proposal: { ...hypothesis.proposal, statement: "Alternative explanation" },
  };
  let history: (typeof hypothesis)[] = [];
  let frozen: { id: string; arm: string; provenance: string }[] = [];
  let savedReview = false;
  let previews = 0;
  let snapshotCompared = false;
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
    const path = new URL(request.request().url()).pathname.slice(api.length);
    if (path === "/forms") return request.continue();
    if (path === "/games")
      return request.fulfill({
        json: [
          {
            id: game,
            white_name: "White",
            black_name: "Black",
            played_on: "2026-12-01",
            included_in_diagnostics: true,
          },
        ],
      });
    if (path.startsWith("/games/"))
      return request.fulfill({
        json: {
          revision: 7,
          current: true,
          positions: [
            { ply: 1, san: "f3" },
            { ply: 3, san: "g4" },
          ],
        },
      });
    if (path === "/snapshots/1/2") {
      snapshotCompared = true;
      return request.fulfill({
        json: {
          changes: {
            allowed_mate_in_one: [
              {
                status: "contradictory",
                before: { ...evidence, error: false },
                after: { ...evidence, error: true },
              },
            ],
          },
          sources: [{ game_id: game, status: "stale", snapshot: 2 }],
          metrics: [{}, {}],
        },
      });
    }
    if (request.request().method() === "POST") {
      const body = request.request().postDataJSON();
      if (path === "/hypotheses" || path === "/hypotheses/1/1") {
        if (path === "/hypotheses") {
          expect(body.evidence[0]).toMatchObject({
            game_id: game,
            game_revision: 7,
            ply: 3,
            role: "support",
          });
          expect(body.competing).toEqual([2]);
        } else {
          expect(body.retained).toEqual({ "1": "counter" });
        }
        history = [
          ...history,
          {
            ...hypothesis,
            number: history.length + 1,
            in_scope: true,
            proposal: {
              ...hypothesis.proposal,
              statement: body.statement,
              rationale: body.rationale,
              methodology: body.methodology,
            },
            alternatives: [2],
            evidence: [
              {
                ...evidence,
                role: path === "/hypotheses" ? "support" : "counter",
                source_status: path === "/hypotheses" ? "current" : "stale",
              },
            ],
          } as typeof hypothesis,
        ];
        return request.fulfill({ json: [1, history.length] });
      }
      if (path.endsWith("/roster")) {
        expect(body.samples[0]).toMatchObject({
          game_id: game,
          game_revision: 7,
          ply: 1,
        });
        return request.fulfill({
          json: {
            issues: [`formation_leakage:${body.samples[0].id}`],
            samples: [
              {
                id: body.samples[0].id,
                arm: "test",
                status: "current",
                verified: true,
              },
            ],
          },
        });
      }
      if (path.includes("/validation/") && path.startsWith("/hypotheses/")) {
        frozen = body.samples;
        return request.fulfill({ json: null });
      }
      if (path === "/validation/test/preview") {
        previews++;
        expect(body.measurements[0].sample_id).toBe(frozen[0].id);
        expect(body.counterevidence).toEqual({
          "1": "The move was from a changed source.",
        });
        expect(savedReview).toBe(false);
        return request.fulfill({
          json: {
            outcome: "inconclusive",
            integrity_issues: ["stale_evidence"],
            samples: frozen,
            measurement: {
              finding: "meets",
              issues: [],
              cohorts: { test: { eligible: 1, known: 1, games: 1 } },
            },
          },
        });
      }
      if (path === "/validation/test") {
        expect(previews).toBeGreaterThan(0);
        savedReview = true;
        return request.fulfill({ json: {} });
      }
    }
    if (path === "/hypotheses/1")
      return request.fulfill({
        json: {
          history,
          reconciled: [],
          priorities: [],
          reviews: {
            1: { diagnostic_validation: [], training_intervention: [] },
            2: {
              training_intervention: [],
              diagnostic_validation: frozen.length
                ? [
                    {
                      id: "test",
                      outcome: savedReview ? "inconclusive" : "pending",
                      definition: { samples: frozen, competing: [[2, 1]] },
                      created_at: "2026-12-01",
                      sources_current: false,
                      hypothesis_current: true,
                      assessment: savedReview
                        ? {
                            outcome: "inconclusive",
                            integrity_issues: ["stale_evidence"],
                            samples: frozen,
                            measurement: {
                              finding: "meets",
                              issues: [],
                              cohorts: {},
                            },
                          }
                        : null,
                    },
                  ]
                : [],
            },
          },
        },
      });
    return request.fulfill({
      json: {
        snapshot: {
          id: 2,
          created_at: "2026-12-02",
          sources: { [game]: 7 },
          metrics: {},
          coverage: {},
          context: {},
        },
        snapshots: [
          { id: 1, created_at: "2026-12-01" },
          { id: 2, created_at: "2026-12-02" },
        ],
        candidates: [],
        active: [],
        hypotheses: [...history.slice(-1), alternate],
      },
    });
  });
  await page.goto(`${route}?view=Hypotheses`);
  await page.getByRole("button", { name: "Create hypothesis" }).click();
  await page.getByLabel("Category").selectOption("tactical awareness");
  await page
    .getByLabel("Hypothesis statement")
    .fill("A reviewable explanation");
  await page
    .getByLabel("Rationale and limitations")
    .fill("One decision invites further review.");
  await page.getByText("Add evidence from a game", { exact: true }).click();
  await page
    .getByRole("combobox", { name: "Local game", exact: true })
    .selectOption(game);
  await page
    .getByRole("combobox", { name: "Position", exact: true })
    .selectOption("3");
  await page.getByRole("button", { name: "Use position" }).click();
  await page.getByLabel("Evidence note").fill("The reply was available.");
  await page.getByLabel("Alternative explanation").check();
  await page
    .getByRole("button", { name: "Save hypothesis", exact: true })
    .click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.getByRole("button", { name: "Revise hypothesis" }).click();
  await page.getByLabel("Hypothesis statement").fill("A revised explanation");
  await page.getByLabel(/Position 1 · ply 3/).selectOption("counter");
  await page.getByRole("button", { name: "Save new revision" }).click();
  await expect(
    page.getByRole("dialog", { name: "A revised explanation" }),
  ).toBeVisible();
  await expect(
    page.getByText("Counterevidence · stale", { exact: false }),
  ).toBeVisible();
  await page.screenshot({
    path: testInfo.outputPath("hypothesis-revision.png"),
  });
  await page.getByRole("button", { name: "Diagnostic validation" }).click();
  await page.getByText("Define protocol", { exact: true }).click();
  const criterion = page.getByRole("group", { name: "criterion", exact: true });
  for (const [label, value] of Object.entries({
    behavior: "Name the threat",
    opportunity: "Forcing replies",
    unit: "observed result",
    "evidence required": "Annotated reply",
    "support boundary": "1",
    "rejection boundary": "0",
    "min known": "1",
    "min known fraction": "1",
  })) {
    await criterion.getByLabel(label, { exact: true }).fill(value);
  }
  await criterion
    .getByRole("combobox", { name: "direction", exact: true })
    .selectOption("higher");
  await page
    .getByLabel("selection", { exact: true })
    .fill("Review a separate game.");
  await page.getByLabel("limitations", { exact: true }).fill("Small sample.");
  await page
    .getByRole("group", { name: "exposure", exact: true })
    .getByLabel("rationale", { exact: true })
    .fill("Known exposure reviewed.");
  await page.getByText("Choose from local games", { exact: true }).click();
  await page
    .getByRole("combobox", { name: "Local game", exact: true })
    .selectOption(game);
  await page
    .getByRole("combobox", { name: "Position", exact: true })
    .selectOption("1");
  await page.getByRole("button", { name: "Use position" }).click();
  const cohort = page.getByRole("group", { name: "cohort", exact: true });
  for (const [label, value] of Object.entries({
    population: "Local games",
    opportunity: "Forcing replies",
    unit: "observed result",
    "analysis settings": "Manual board review",
    "matching rules": "Same opportunity",
  })) {
    await cohort.getByLabel(label, { exact: true }).fill(value);
  }
  await page.getByRole("button", { name: "Check sample independence" }).click();
  await expect(page.getByText(/formation leakage/)).toBeVisible();
  await page.getByRole("button", { name: "Freeze protocol" }).click();
  await page
    .getByText("Record measurements and review", { exact: true })
    .click();
  const review = page.getByRole("group", {
    name: "Record review",
    exact: true,
  });
  await review
    .getByRole("group", { name: "user", exact: true })
    .getByLabel("reviewer", { exact: true })
    .fill("Player");
  await review
    .getByRole("group", { name: "user", exact: true })
    .getByRole("combobox", { name: "decision", exact: true })
    .selectOption("agree");
  await review
    .getByRole("group", { name: "user", exact: true })
    .getByLabel("rationale", { exact: true })
    .fill("Reviewed the reply.");
  await review
    .getByRole("group", { name: "exposure", exact: true })
    .getByLabel("rationale", { exact: true })
    .fill("No further exposure.");
  await review
    .getByLabel(/Counterexample 1/)
    .fill("The move was from a changed source.");
  await review
    .getByLabel("Alternative explanation", { exact: true })
    .fill("Needs further checking.");
  await review.getByLabel("Observed value").fill("1");
  await review
    .getByLabel(/Measurement evidence/)
    .fill("Annotated the forcing reply.");
  await expect(
    page.getByRole("button", { name: "Record review", exact: true }),
  ).toBeDisabled();
  await page
    .getByRole("button", { name: "Preview diagnostic outcome" })
    .click();
  await expect(page.getByText("Proposed diagnostic outcome")).toBeVisible();
  await expect(page.getByText("stale evidence", { exact: true })).toBeVisible();
  expect(savedReview).toBe(false);
  await review.getByLabel("Observed value").fill("0");
  await expect(
    page.getByRole("button", { name: "Record review", exact: true }),
  ).toBeDisabled();
  await review.getByLabel("Observed value").fill("1");
  await page
    .getByRole("button", { name: "Preview diagnostic outcome" })
    .click();
  await expect(page.getByText("Proposed diagnostic outcome")).toBeVisible();
  await page.screenshot({
    path: testInfo.outputPath("validation-preview.png"),
    fullPage: true,
  });
  await page
    .getByRole("button", { name: "Record review", exact: true })
    .click();
  await expect.poll(() => savedReview).toBe(true);
  await page.goto(`${route}?view=Insights`);
  await page.getByText("History and methodology", { exact: true }).click();
  await page.getByText("Compare historical snapshots", { exact: true }).click();
  await page.getByRole("button", { name: "Compare evidence" }).click();
  await expect(page.getByText("contradictory", { exact: true })).toBeVisible();
  await expect(page.getByText("stale: 1 source games")).toBeVisible();
  expect(snapshotCompared).toBe(true);
  await page.screenshot({
    path: testInfo.outputPath("snapshot-comparison.png"),
    fullPage: true,
  });
});
