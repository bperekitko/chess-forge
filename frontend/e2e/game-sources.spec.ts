import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { expect, test } from "@playwright/test";
import type {
  Account,
  Review,
  SourceStatus,
  Suppression,
  SyncStatus,
} from "../src/game-sources/api";

const origin = "http://127.0.0.1:18769";
const headers = { Origin: origin };
test.use({ baseURL: origin });
test.describe.configure({ mode: "serial" });

const pgn = (opponent: string, moves: string) =>
  Buffer.from(
    `[White "Review Player"]\n[Black "${opponent}"]\n[Date "2025.10.18"]\n[WhiteElo "1500"]\n[Result "1-0"]\n\n1. ${moves} 1-0\n`,
  );
const games = [
  {
    name: "club.pgn",
    mimeType: "application/x-chess-pgn",
    buffer: pgn("Jordan", "e4 e5"),
  },
  {
    name: "league.pgn",
    mimeType: "application/x-chess-pgn",
    buffer: pgn("Casey", "d4 d5"),
  },
  {
    name: "invalid.pgn",
    mimeType: "application/x-chess-pgn",
    buffer: pgn("Ellis", "e4 e4"),
  },
];

test("keyboard Settings, real multi-file import, duplicates, stale decisions and database recovery", async ({
  page,
  request,
}) => {
  expect(
    (
      await request.post("/api/configuration", {
        headers,
        data: {
          profile: {
            display_name: "Review Player",
            chess_com_username: "review-player",
          },
          schedule: { days: ["wednesday"], session_minutes: 30 },
        },
      })
    ).ok(),
  ).toBe(true);
  const backup = await (await request.post("/api/backups", { headers })).json();
  await page.goto("/settings");
  const sourceTab = page.getByRole("tab", { name: "Game Sources" });
  await page.getByRole("tab", { name: "Configuration" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(sourceTab).toBeFocused();
  await expect(
    page.getByRole("tabpanel", { name: "Game Sources" }),
  ).toBeVisible();
  await page.keyboard.press("End");
  await expect(
    page.getByRole("tab", { name: "Backup & Recovery" }),
  ).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByRole("tab", { name: "Engine" })).toBeFocused();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByLabel("Unique games")).toHaveText("0");
  await expect(page.getByLabel("Chess.com synchronization status")).toHaveText(
    "Not configured",
  );
  await expect(page.getByLabel("Lichess synchronization status")).toHaveText(
    "Not configured",
  );

  await page.getByRole("button", { name: "Connect account" }).first().click();
  await expect(
    page.getByRole("heading", { name: "Chess.com account" }),
  ).toBeFocused();
  await expect(page.getByLabel("Username", { exact: true })).toHaveValue(
    "review-player",
  );
  await page.keyboard.press("Escape");
  await expect(
    page.getByRole("button", { name: "Connect account" }).first(),
  ).toBeFocused();

  await page.getByLabel("PGN files").setInputFiles([
    {
      name: "large.pgn",
      mimeType: "application/x-chess-pgn",
      buffer: Buffer.alloc(1024 ** 2 + 1),
    },
  ]);
  await expect(page.getByRole("alert")).toContainText("1 MiB");
  await page.getByLabel("PGN files").setInputFiles(games);
  await page.getByLabel("Encoding for league.pgn").selectOption("windows-1252");
  await page.getByRole("button", { name: "Preview files" }).click();
  await expect(
    page.getByRole("heading", { name: "Preview PGN import" }),
  ).toBeVisible();
  await expect(page.getByLabel("Preview summary")).toContainText("2 new");
  await expect(page.getByLabel("Preview summary")).toContainText("1 invalid");
  await expect(
    page.getByLabel("Playing color for game 1 in club.pgn"),
  ).toHaveValue("");
  await page
    .getByLabel("Decision for game 1 in club.pgn")
    .selectOption("create");
  await expect(
    page.getByRole("button", { name: "Confirm import" }),
  ).toBeDisabled();
  await page
    .getByLabel("Playing color for game 1 in club.pgn")
    .selectOption("white");
  await page
    .getByLabel("Decision for game 1 in league.pgn")
    .selectOption("create");
  await page
    .getByLabel("Playing color for game 1 in league.pgn")
    .selectOption("white");

  await page.clock.install();
  let releaseResponse!: () => void;
  let markCommitted!: () => void;
  const heldResponse = new Promise<void>((resolve) => {
    releaseResponse = resolve;
  });
  const committed = new Promise<void>((resolve) => {
    markCommitted = resolve;
  });
  let intercepted = 0;
  let expire = true;
  let sent: unknown;
  await page.route("**/api/games/imports/pgn/*/confirm", async (route) => {
    intercepted++;
    if (expire)
      return route.fulfill({
        status: 409,
        json: {
          detail: "Preview expired or was cancelled. Preview the files again.",
        },
      });
    if (intercepted === 2) {
      sent = route.request().postDataJSON();
      expect((await route.fetch()).ok()).toBe(true);
      markCommitted();
      await heldResponse;
      return route.abort("connectionreset").catch(() => undefined);
    }
    expect(route.request().postDataJSON()).toEqual(sent);
    return route.fallback();
  });
  await page.getByRole("button", { name: "Confirm import" }).click();
  await expect(page.getByRole("alert")).toContainText("Preview expired");
  await page.getByRole("button", { name: "Prepare a fresh preview" }).click();
  expire = false;
  await page.getByRole("button", { name: "Preview files" }).click();
  for (const name of ["club.pgn", "league.pgn"]) {
    await page
      .getByLabel(`Playing color for game 1 in ${name}`)
      .selectOption("white");
    await page
      .getByLabel(`Decision for game 1 in ${name}`)
      .selectOption("create");
  }
  await page.getByRole("button", { name: "Confirm import" }).click();
  try {
    await committed;
    await expect(
      page.getByRole("button", { name: "Close dialog" }),
    ).toBeDisabled();
    await page.clock.fastForward(30_001);
    await expect(page.getByRole("alert")).toContainText("request timed out");
    await expect(
      page.getByRole("button", { name: "Close dialog" }),
    ).toBeEnabled();
  } finally {
    releaseResponse();
  }
  await page.getByRole("button", { name: "Retry confirmation" }).click();
  await expect(page.getByLabel("Import results")).toContainText("2 imported");
  expect(intercepted).toBe(3);
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByLabel("Unique games")).toHaveText("2");

  await page.getByLabel("PGN files").setInputFiles([
    games[0],
    {
      name: "candidate.pgn",
      mimeType: "application/x-chess-pgn",
      buffer: Buffer.from(
        games[0].buffer
          .toString()
          .replace('WhiteElo "1500"', 'WhiteElo "1560"'),
      ),
    },
  ]);
  await page.getByRole("button", { name: "Preview files" }).click();
  await expect(page.getByLabel("Preview summary")).toContainText("1 duplicate");
  await expect(page.getByLabel("Preview summary")).toContainText("1 conflict");
  await page
    .getByLabel("Playing color for game 1 in candidate.pgn")
    .selectOption("black");
  await expect(
    page.getByLabel("Decision for game 1 in candidate.pgn").locator("option"),
  ).toContainText(["Choose action", "Skip", "Keep new"]);
  await page
    .getByLabel("Playing color for game 1 in candidate.pgn")
    .selectOption("white");
  await expect(
    page
      .getByLabel("Decision for game 1 in candidate.pgn")
      .getByRole("option", { name: "Link to candidate 1" }),
  ).toHaveCount(1);

  await page.unroute("**/api/games/imports/pgn/*/confirm");
  await page
    .getByLabel("Decision for game 1 in candidate.pgn")
    .selectOption({ label: "Link to candidate 1" });
  const newer = await (
    await request.post("/api/games/imports/pgn/preview", {
      headers,
      data: {
        files: [
          {
            name: "other.pgn",
            content_base64: Buffer.from(
              games[0].buffer
                .toString()
                .replace('WhiteElo "1500"', 'WhiteElo "1550"'),
            ).toString("base64"),
          },
        ],
      },
    })
  ).json();
  expect(
    (
      await request.post(`/api/games/imports/pgn/${newer.token}/confirm`, {
        headers,
        data: {
          decisions: {
            [newer.files[0].games[0].entry_id]: {
              action: "create",
              color: "white",
            },
          },
        },
      })
    ).ok(),
  ).toBe(true);
  await page.getByRole("button", { name: "Confirm import" }).click();
  await expect(page.getByRole("alert")).toContainText("matching games changed");

  const prepared = await (
    await request.post(`/api/backups/${backup.id}/preview`, { headers })
  ).json();
  expect(
    (
      await request.post("/api/backups/restore", {
        headers,
        data: { token: prepared.token },
      })
    ).status(),
  ).toBe(204);
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await expect(page.getByLabel("Unique games")).toHaveText("0");
});

function account(status: SyncStatus, username: string): Account {
  const issue =
    status === "retry"
      ? "Connection unavailable."
      : status === "failed"
        ? "Invalid provider response."
        : null;
  return {
    username,
    generation: username,
    filters: {
      count: 100,
      time_class: "rapid",
      rating: "rated",
      since: null,
      until: null,
      startup: true,
    },
    state: {
      status,
      error: issue,
      started_at: 1760780000,
      finished_at: 1760781000,
      succeeded_at: 1760781000,
      retry_at: status === "retry" ? 1893500000 : null,
      failure_count: issue ? 1 : 0,
      progress: {
        imported: 3,
        linked: 1,
        duplicate: 7,
        review: 1,
        suppressed: 0,
        malformed: 0,
        unsupported: 0,
        warnings: 1,
        errors: [],
        record_warnings: [
          { external_id: "test", record: 3, reason: "Clock unavailable." },
        ],
      },
    },
  };
}

test("provider lifecycle, review restrictions, restoration outcomes and visual verification", async ({
  page,
}) => {
  test.setTimeout(60_000);
  const chess: SourceStatus = {
    account: null,
    suggested_username: "review-player",
    pending_reviews: 0,
    suppressed_games: 10,
  };
  const lichess: SourceStatus = {
    account: account("completed", "review-player"),
    pending_reviews: 2,
    suppressed_games: 0,
  };
  let offline = false;
  let badName = true;
  const pending: Review[] = [
    {
      id: "blocked",
      external_id: "Ab000001",
      white: "Review Player",
      black: "Jordan",
      played_on: "2025-10-18",
      result: "1-0",
      reason: "provider_conflict",
      original_pgn: pgn("Jordan", "e4 e5").toString(),
      provider_metadata: { rated: true },
      note: null,
      can_keep_separate: false,
      candidates: [],
    },
    {
      id: "review",
      external_id: "Ab000002",
      white: "Review Player",
      black: "Sam",
      played_on: "2025-10-19",
      result: "1-0",
      reason: "metadata_conflict",
      original_pgn: pgn("Sam", "d4 d5").toString(),
      provider_metadata: { rated: true },
      note: null,
      can_keep_separate: true,
      candidates: [
        {
          game_id: "one",
          white: "Review Player",
          black: "Sam",
          played_on: "2025-10-19",
          result: "1-0",
          started_at_ms: null,
          user_color: "black",
          primary_provider: "pgn",
          verified_url: false,
          blockers: ["user_color"],
          can_link: false,
          metadata_conflicts: [],
        },
        {
          game_id: "two",
          white: "Review Player",
          black: "Sam",
          played_on: "2025-10-19",
          result: "1-0",
          started_at_ms: null,
          user_color: "white",
          primary_provider: "chess_com",
          verified_url: true,
          blockers: [],
          can_link: true,
          metadata_conflicts: ["white_rating"],
        },
      ],
    },
  ];
  const deleted: Suppression[] = Array.from(
    { length: 10 },
    (_, index) => index + 1,
  ).map((id) => ({
    external_id: `live:${id}`,
    username: "review-player",
    deleted_at: 1760780000,
    month: "2025/10",
  }));
  const outcomes = ["review", "linked", "imported"];
  let restoreFails = true;
  let count = 12;
  await page.route("**/api/games/summary", (route) =>
    route.fulfill({
      json: {
        total: count,
        providers: { chess_com: 9, lichess: 5, pgn: 2 },
        revision: "visual-fixture",
        pgn_limits: {
          max_files: 8,
          max_file_bytes: 1048576,
          max_batch_bytes: 2097152,
          max_games: 500,
          encodings: ["utf-8", "windows-1252", "iso-8859-1"],
        },
      },
    }),
  );
  await page.route("**/api/game-sources/**", (route) => {
    const [, provider, suffix = ""] = new URL(route.request().url()).pathname
      .split("/api/game-sources/")[1]
      .match(/^([^/]+)(.*)$/)!;
    const source = provider === "chess-com" ? chess : lichess;
    if (!suffix)
      return offline && source === chess
        ? route.abort("internetdisconnected")
        : route.fulfill({ json: source });
    if (suffix === "/account") {
      const body = route.request().postDataJSON();
      expect(body.confirmed).toBe(true);
      if (badName) {
        badName = false;
        return route.fulfill({
          status: 404,
          json: { detail: { message: "Account not found." } },
        });
      }
      source.account = account("idle", body.username);
      return route.fulfill({ json: source.account });
    }
    if (suffix === "/filters") {
      source.account!.filters = route.request().postDataJSON();
      return route.fulfill({ json: source.account });
    }
    if (suffix === "/sync") {
      source.account!.state = account("running", "review-player").state;
      return route.fulfill({ status: 202, json: { status: "accepted" } });
    }
    if (suffix === "/reviews")
      return route.fulfill({ json: source === lichess ? pending : [] });
    if (suffix.startsWith("/reviews/")) {
      const item = pending.find((row) => row.id === suffix.split("/").at(-1))!;
      if (route.request().method() === "GET")
        return route.fulfill({ json: item });
      const decision = route.request().postDataJSON();
      if (item.id === "review")
        expect(decision).toEqual({ action: "link", target_game_id: "two" });
      else expect(decision.action).toBe("skip");
      pending.splice(pending.indexOf(item), 1);
      source.pending_reviews = pending.length;
      return route.fulfill({
        json: { game_id: item.id === "review" ? "two" : null },
      });
    }
    if (suffix === "/suppressed") {
      const query = new URL(route.request().url()).searchParams;
      const offset = Number(query.get("offset"));
      return route.fulfill({
        json:
          source === chess
            ? deleted.slice(offset, offset + Number(query.get("limit")))
            : [],
      });
    }
    if (suffix.endsWith("/restore")) {
      if (restoreFails) {
        restoreFails = false;
        return route.fulfill({
          status: 503,
          json: { detail: { message: "Provider unavailable." } },
        });
      }
      const id = Number(decodeURIComponent(suffix).match(/live:(\d)/)?.[1]);
      deleted.splice(
        deleted.findIndex((item) => item.external_id === `live:${id}`),
        1,
      );
      source.suppressed_games--;
      if (id === 3) count++;
      return route.fulfill({ json: { outcome: outcomes[id - 1] } });
    }
    return route.fallback();
  });

  await page.setViewportSize({ width: 1440, height: 1120 });
  await page.goto("/settings");
  const sources = page.getByRole("tab", { name: "Game Sources" });
  await sources.click();
  const status = page.getByLabel("Chess.com synchronization status");
  await expect(page.getByLabel("Unique games")).toHaveText("12");
  await page.getByRole("button", { name: "Connect account" }).click();
  await page.getByRole("button", { name: "Confirm account" }).click();
  await expect(page.getByRole("alert")).toContainText("Account not found");
  await page.getByRole("button", { name: "Confirm account" }).click();
  await expect(status).toHaveText("Ready");
  const chessCard = page.locator("section").filter({ has: status });
  await chessCard.getByRole("button", { name: "Edit filters" }).click();
  await page.getByLabel("Initial game count").fill("250");
  await page.getByLabel("Time control").selectOption("daily");
  await page.getByLabel("From (UTC)").fill("2025-10-01");
  await page.getByLabel("To (UTC)").fill("2025-10-31");
  await page.getByRole("button", { name: "Save filters" }).click();
  await expect(chessCard).toContainText("250");
  await expect(chessCard).toContainText("2025-10-01 – 2025-10-31");

  await chessCard.getByRole("button", { name: "Sync now" }).click();
  await expect(
    page.getByRole("progressbar", { name: "Chess.com synchronizing" }),
  ).toBeVisible();
  await expect(
    page.getByRole("progressbar", { name: "Chess.com synchronizing" }),
  ).not.toHaveAttribute("value");
  await page.getByRole("link", { name: "Training", exact: true }).click();
  expect(chess.account?.state.status).toBe("running");
  chess.account!.state = account("completed", "review-player").state;
  await page.getByRole("link", { name: "Settings", exact: true }).click();
  await expect(status).toHaveText("Up to date");
  await chessCard.getByText("Synchronization details").click();
  await expect(chessCard).toContainText("Clock unavailable.");

  for (const [state, label] of [
    ["retry", "Waiting to retry"],
    ["failed", "Sync failed"],
    ["interrupted", "Interrupted"],
    ["reconfirmation_required", "Confirmation required"],
  ] as const) {
    chess.account!.state = account(state, "review-player").state;
    await expect(status).toHaveText(label, { timeout: 6500 });
  }
  await chessCard.getByRole("button", { name: "Confirm account" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await page.keyboard.press("Escape");
  offline = true;
  await expect(status).toHaveText("Unavailable", { timeout: 6500 });
  offline = false;
  chess.account!.state = account("completed", "review-player").state;
  await chessCard.getByRole("button", { name: "Retry loading" }).click();
  await expect(status).toHaveText("Up to date");
  if ((await chessCard.locator("details").getAttribute("open")) !== null) {
    await chessCard.getByText("Synchronization details").click();
  }
  const screenshots = process.env.CHESSFORGE_SCREENSHOTS;
  if (screenshots) {
    await mkdir(screenshots, { recursive: true });
    await page.screenshot({
      path: join(screenshots, "game-sources-desktop.png"),
      fullPage: true,
    });
  }
  await page.getByRole("button", { name: "Review games" }).click();
  const blocked = page.locator("article").filter({ hasText: "Ab000001" });
  await blocked.getByText("Inspect source evidence").click();
  await expect(blocked.getByText("Only Skip is available")).toBeVisible();
  await expect(
    blocked.getByRole("button", { name: "Keep separate" }),
  ).toBeDisabled();
  await blocked.getByRole("button", { name: "Skip", exact: true }).click();
  const review = page.locator("article").filter({ hasText: "Ab000002" });
  await review.getByText("Inspect source evidence").click();
  await expect(
    review.getByRole("radio", { name: /Candidate 1/ }),
  ).toBeDisabled();
  await review.getByRole("radio", { name: /Candidate 2/ }).check();
  await review.getByRole("button", { name: "Link to selected game" }).click();
  await expect(page.getByText("Source linked.", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByText("0 pending", { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "View deleted games" }).click();
  const pagination = page.getByRole("navigation", { name: "Chess.com pages" });
  await pagination.getByRole("button", { name: "Next" }).click();
  await expect(
    page.getByRole("button", { name: "Restore live:10", exact: true }),
  ).toBeVisible();
  await pagination.getByRole("button", { name: "Previous" }).click();
  await page
    .getByRole("button", { name: "Restore live:1", exact: true })
    .click();
  await page.getByRole("button", { name: "Confirm restore" }).click();
  await expect(page.getByRole("alert")).toContainText("Provider unavailable.");
  await page.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(
    page.getByRole("button", { name: "Restore live:1", exact: true }),
  ).toBeVisible();
  for (const [id, label] of [
    [1, "Pending review."],
    [2, "Source linked to an existing game."],
    [3, "Game imported again."],
  ] as const) {
    await page
      .getByRole("button", { name: `Restore live:${id}`, exact: true })
      .click();
    await page.getByRole("button", { name: "Confirm restore" }).click();
    await expect(page.getByText(label, { exact: id !== 1 })).toBeVisible();
  }
  await page.getByRole("button", { name: "Done" }).click();
  await expect(page.getByLabel("Unique games")).toHaveText("13");
  await page.setViewportSize({ width: 390, height: 844 });
  await expect(sources).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(
    390,
  );
  if (screenshots)
    await page.screenshot({
      path: join(screenshots, "game-sources-narrow.png"),
      fullPage: true,
    });
});
