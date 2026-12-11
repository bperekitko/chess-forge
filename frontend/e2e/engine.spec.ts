import { expect, test, type Page, type Route } from "@playwright/test";
import type {
  BenchmarkJob,
  BenchmarkView,
  Candidate,
  Diagnostics,
  EngineJob,
  EngineStatus,
  Hardware,
  Installation,
  Profile,
  Release,
  ResourceStatus,
} from "../src/engines/api";

const origin = "http://127.0.0.1:18765";
const settings = "/settings?tab=engine";
const mib = 2 ** 20;
const previous = installation("managed-18", "18");
const managed = installation("managed-19", "19");
const external: Installation = {
  ...managed,
  id: "external",
  origin: "external",
  path: "/usr/games/stockfish",
  sha256: "f".repeat(64),
  release_tag: null,
  release_version: null,
  variant: null,
  asset_sha256: null,
  archive_verification: "not_applicable",
};

function installation(id: string, version: string): Installation {
  return {
    id,
    origin: "managed",
    name: `Stockfish ${version}`,
    path: `sf_${version}/universal/stockfish`,
    sha256: (version === "19" ? "a" : "b").repeat(64),
    reported_version: version,
    release_tag: `sf_${version}`,
    release_version: version,
    variant: "universal",
    asset_sha256: "d".repeat(64),
    archive_verification: "publisher_sha256",
    needs_validation: false,
    validated_at: 1796980000,
    installed_at: 1796980000,
  };
}

function candidate(
  item: Installation,
  status: string,
  origin = "selected",
): Candidate {
  return { path: item.path, origin, status, detail: null, installation: item };
}

function release(version: string): Release {
  return {
    tag: `sf_${version}`,
    version,
    asset: {
      name: "stockfish-linux-x86-64-universal.tar.gz",
      size: 78 * mib,
      variant: "universal",
      archive_verification: "publisher_sha256",
    },
  };
}

const hardware: Hardware = {
  cpu_model: "Fixture CPU",
  architecture: "x86_64",
  physical_cores: 10,
  logical_threads: 20,
  affinity_threads: 10,
  effective_threads: 8,
  cpu_capacity: 8,
  ram_total_bytes: 4096 * mib,
  ram_available_bytes: 3072 * mib,
  effective_ram_total_bytes: 2048 * mib,
  effective_ram_available_bytes: 1536 * mib,
  cpu_utilization_percent: 8,
  ram_utilization_percent: 25,
  cpu_temperature_c: null,
};

const selectedConfiguration = {
  profile: {
    display_name: "Engine review",
    chess_com_username: null,
    rating: null,
  },
  schedule: { days: ["monday"], session_minutes: 30 },
  campaign: null,
  revision: 1,
};

function settingsFor(
  profile: Profile,
  saved: ResourceStatus["saved_custom"] = null,
): ResourceStatus {
  const values = {
    threads: profile === "maximum" ? 8 : 4,
    hash_mib: profile === "maximum" ? 1024 : 256,
  };
  return {
    requested: {
      profile,
      threads: profile === "custom" ? saved!.threads : null,
      hash_mib: profile === "custom" ? saved!.hash_mib : null,
    },
    saved_custom: saved,
    error: null,
    resolved: {
      profile,
      requested: profile === "custom" ? saved! : values,
      effective:
        profile === "maximum"
          ? { threads: 8, hash_mib: 384 }
          : profile === "custom"
            ? saved!
            : values,
      safe_hash_mib: 384,
      adjustments: profile === "maximum" ? ["Hash"] : [],
    },
  };
}

function benchmarkRecord(id: string, stale = false): BenchmarkView {
  const measurement = {
    duration_seconds: 0.102,
    nps: 6_000_000,
    depth: 16,
    duration_variability_percent: 3.2,
    cpu_utilization_percent: 25,
    peak_engine_memory_bytes: 512 * mib,
    available_memory_bytes: 1536 * mib,
    cpu_temperature_c: null,
  };
  return {
    result: {
      id,
      engine: managed,
      measured_at: stale ? 1796980000 : 1796981000,
      methodology_version: stale ? 1 : 2,
      recommendation_policy_version: 2,
      depth: 16,
      multipv: 1,
      positions: ["p1", "p2", "p3"],
      repetitions: 4,
      profiles: {
        eco: measurement,
        balanced: { ...measurement, nps: 9_000_000, duration_seconds: 0.11 },
        performance: { ...measurement, duration_seconds: 0.12 },
        maximum: {
          ...measurement,
          duration_seconds: 0.145,
          cpu_temperature_c: 92,
        },
      },
      recommendation_exclusions: { maximum: "thermal_warning" },
    },
    stale_reasons: stale ? ["methodology"] : [],
    recommendation: {
      profile: "eco",
      explanation: "Eco finished 8 ms sooner at depth 16.",
    },
  };
}

const noSensor: BenchmarkJob["thermal"] = {
  level: "unavailable",
  warning_c: null,
  stop_c: null,
  source: null,
  sensor: null,
  temperature_c: null,
};

function benchmarkJob(overrides: Partial<BenchmarkJob> = {}): BenchmarkJob {
  return {
    id: "benchmark",
    status: "running",
    profile: "eco",
    total_searches: 96,
    completed_searches: 0,
    cooling_down: false,
    thermal: noSensor,
    error: null,
    ...overrides,
  };
}

const diagnostics: Diagnostics = {
  state: "ready",
  engine: managed,
  error: null,
  options: [
    { name: "Hash", type: "spin", default: 16, min: 1, max: 1024, var: null },
  ],
};

async function fixture(page: Page, initial: Candidate | null) {
  const writes: { path: string; body: Record<string, unknown> | null }[] = [];
  const reads: string[] = [];
  const state = {
    engine: {
      host: { distribution: "ubuntu", supported: true },
      selected: initial,
      job: null,
    } as EngineStatus,
    profile: initial
      ? settingsFor("balanced")
      : { ...settingsFor("balanced"), resolved: null },
    benchmark: null as BenchmarkJob | null,
    records: [] as BenchmarkView[],
    release: release("19"),
    updateAvailable: false,
    offline: false,
    next: null as Candidate | null,
  };
  await page.route("**/*", (route) =>
    new URL(route.request().url()).origin === origin
      ? route.continue()
      : route.abort(),
  );
  await page.route("**/api/configuration", (route) =>
    route.fulfill({ json: { configuration: selectedConfiguration } }),
  );
  await page.route(/\/api\/engines(?:\/|\?|$)/, async (route: Route) => {
    const path = new URL(route.request().url()).pathname.replace(
      "/api/engines",
      "",
    );
    const method = route.request().method();
    if (method === "GET") reads.push(path);
    else writes.push({ path, body: route.request().postDataJSON() });
    switch (`${method} ${path}`) {
      case "GET ":
        return route.fulfill({ json: state.engine });
      case "GET /hardware":
        return route.fulfill({ json: hardware });
      case "GET /resources":
        return route.fulfill({ json: state.profile });
      case "GET /analysis":
        return route.fulfill({
          json:
            state.engine.selected?.status === "available"
              ? diagnostics
              : { state: "idle", engine: null, error: null, options: [] },
        });
      case "GET /discovery":
        return route.fulfill({
          json: [
            ...(state.engine.selected ? [state.engine.selected] : []),
            {
              path: external.path,
              origin: "path",
              status: "unvalidated",
              detail: null,
              installation: null,
            },
            candidate(previous, "available", "managed"),
          ],
        });
      case "GET /updates":
      case "GET /releases/latest": {
        if (state.offline)
          return route.fulfill({
            status: 503,
            json: {
              detail: {
                code: "network",
                message: "Release service is offline.",
              },
            },
          });
        return route.fulfill({
          json:
            path === "/updates"
              ? {
                  release: state.release,
                  selected_release:
                    state.engine.selected?.installation?.release_version,
                  update_available: state.updateAvailable,
                }
              : state.release,
        });
      }
      case "POST /selection":
      case "POST /installations":
      case "POST /rollback": {
        const operation =
          path === "/selection"
            ? "select"
            : path === "/rollback"
              ? "rollback"
              : "install";
        const job: EngineJob = {
          id: "engine-job",
          status: "running",
          operation,
          phase: path === "/installations" ? "downloading" : "validating",
          downloaded_bytes: 16 * mib,
          total_bytes: 78 * mib,
          code: null,
          error: null,
        };
        state.engine.job = job;
        return route.fulfill({ status: 202, json: job });
      }
      case "GET /operations/engine-job": {
        if (state.next) {
          state.engine.selected = state.next;
          state.next = null;
          state.engine.job = { ...state.engine.job!, status: "completed" };
        }
        return route.fulfill({ json: state.engine.job });
      }
      case "PUT /resources": {
        const { profile, threads, hash_mib } = route.request().postDataJSON();
        if (profile === "custom" && hash_mib > 384)
          return route.fulfill({
            status: 422,
            json: {
              detail: {
                code: "unsafe_custom",
                message: "Hash exceeds the safe budget.",
              },
            },
          });
        state.profile = settingsFor(
          profile,
          profile === "custom"
            ? { threads, hash_mib }
            : state.profile.saved_custom,
        );
        return route.fulfill({ json: state.profile });
      }
      case "POST /analysis":
        return route.fulfill({
          json: {
            engine: managed,
            duration_seconds: 0.1,
            lines: [
              {
                centipawns: 25,
                mate: null,
                pv: ["e2e4"],
                depth: 6,
                score_bound: null,
              },
            ],
          },
        });
      case "GET /benchmarks": {
        const query = new URL(route.request().url()).searchParams;
        const offset = Number(query.get("offset") ?? 0);
        const limit = Number(query.get("limit") ?? 20);
        return route.fulfill({
          json: state.records.slice(offset, offset + limit),
        });
      }
      case "GET /benchmarks/active":
        return state.benchmark
          ? route.fulfill({ json: state.benchmark })
          : route.fulfill({ status: 404, json: { detail: "No benchmark." } });
      case "POST /benchmarks": {
        state.benchmark = benchmarkJob();
        return route.fulfill({ status: 202, json: state.benchmark });
      }
      case "DELETE /benchmarks/active": {
        state.benchmark = benchmarkJob({ status: "cancelled" });
        return route.fulfill({ status: 204 });
      }
      default:
        if (method === "GET" && path.startsWith("/benchmarks/")) {
          const record = state.records.find(
            ({ result }) => path === `/benchmarks/${result.id}`,
          );
          return record
            ? route.fulfill({ json: record })
            : route.fulfill({
                status: 404,
                json: { detail: "No completed benchmark has that ID." },
              });
        }
        throw new Error(`Unexpected engine endpoint: ${method} ${path}`);
    }
  });
  return { state, reads, writes };
}

async function confirm(page: Page, title: RegExp, label: string) {
  const dialog = page.getByRole("dialog", { name: title });
  await expect(dialog.getByRole("heading")).toBeFocused();
  await dialog.getByRole("button", { name: label, exact: true }).click();
}

test("explicit engine selection, official install, update, rollback and revalidation", async ({
  page,
}) => {
  const { state, reads, writes } = await fixture(page, null);
  await page.goto(settings);
  await expect(
    page.getByText("No engine selected", { exact: true }),
  ).toBeVisible();
  expect(reads).not.toContain("/releases/latest");
  expect(writes).toEqual([]);

  const manage = page.getByRole("button", { name: "Manage installations" });
  await manage.press("Enter");
  await expect(
    page.getByRole("heading", { name: "Installations" }),
  ).toBeFocused();
  await expect(page.getByText(external.path, { exact: true })).toBeVisible();
  await page
    .getByLabel("Trusted existing executable")
    .fill("/usr/local/bin/stockfish");
  const selectExecutable = page.getByRole("button", {
    name: "Select executable",
    exact: true,
  });
  await selectExecutable.click();
  await expect(page.getByRole("dialog")).toContainText(
    "/usr/local/bin/stockfish",
  );
  await page.keyboard.press("Escape");
  await expect(selectExecutable).toBeFocused();
  expect(writes).toEqual([]);
  await page.getByRole("button", { name: "Select", exact: true }).click();
  await confirm(page, /Select trusted/, "Select executable");
  await expect
    .poll(() => writes.at(-1))
    .toEqual({
      path: "/selection",
      body: { path: external.path, confirmed: true },
    });
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Engine operation in progress" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Find official release" }),
  ).toBeDisabled();
  state.next = candidate(external, "available");
  await expect(page.locator(".engine-subline .status-indicator")).toHaveText(
    "Not applicable for an external executable",
  );

  state.offline = true;
  await page.getByRole("button", { name: "Check for updates" }).click();
  await expect(page.getByRole("alert")).toContainText(
    "Release service is offline",
  );
  state.offline = false;
  await page.getByRole("button", { name: "Find official release" }).click();
  await page.getByRole("button", { name: "Install official release" }).click();
  await confirm(page, /Install Stockfish 19/, "Confirm install");
  await expect
    .poll(() => writes.at(-1))
    .toEqual({
      path: "/installations",
      body: { tag: "sf_19", confirmed: true },
    });
  await expect(
    page.getByRole("progressbar", { name: "Engine download progress" }),
  ).toHaveAttribute("value", String(16 * mib));
  state.next = candidate(managed, "available");
  await expect(page.locator(".engine-subline .status-indicator")).toHaveText(
    "Publisher archive SHA-256 matched",
  );

  const newer = installation("managed-20", "20");
  state.release = release("20");
  state.updateAvailable = true;
  await page.getByRole("button", { name: "Check for updates" }).click();
  await page.getByRole("button", { name: "Install update" }).click();
  await confirm(page, /Update Stockfish 20/, "Confirm update");
  await expect
    .poll(() => writes.at(-1))
    .toEqual({
      path: "/installations",
      body: { tag: "sf_20", confirmed: true },
    });
  state.next = candidate(newer, "available");
  await expect(page.getByText(newer.name, { exact: true })).toBeVisible();

  await page.getByRole("button", { name: "Rollback", exact: true }).click();
  await confirm(page, /Roll back/, "Confirm rollback");
  await expect
    .poll(() => writes.at(-1))
    .toEqual({
      path: "/rollback",
      body: { installation_id: previous.id, confirmed: true },
    });
  state.next = candidate(previous, "available");
  await expect(page.locator(".engine-name")).toHaveText(previous.name);

  state.engine.selected = candidate(previous, "unvalidated");
  await page.reload();
  await expect(
    page.getByText("Revalidation required", { exact: true }).first(),
  ).toBeVisible();
  await page.getByRole("button", { name: "Revalidate", exact: true }).click();
  await confirm(page, /Revalidate managed/, "Revalidate installation");
  await expect
    .poll(() => writes.at(-1))
    .toEqual({
      path: "/rollback",
      body: { installation_id: previous.id, confirmed: true },
    });
  state.next = candidate(previous, "available");
  await page.getByText("Engine details", { exact: true }).click();
  await expect(page.getByText(previous.sha256)).toBeVisible();
  await expect(page.getByText(previous.asset_sha256!)).toBeVisible();
});

test("profile confirmation, validation, persistence and bounded diagnostics", async ({
  page,
}) => {
  const { writes } = await fixture(page, candidate(managed, "available"));
  await page.goto(settings);
  await expect(
    page.getByText("Balanced selected", { exact: true }),
  ).toBeVisible();
  await page.getByRole("radio", { name: "Maximum" }).check();
  await expect(page.getByText("Maximum awaiting confirmation")).toBeVisible();
  const apply = page.getByRole("button", { name: "Apply profile" });
  await apply.click();
  await page.keyboard.press("Escape");
  await expect(apply).toBeFocused();
  expect(writes).toEqual([]);
  await apply.click();
  await confirm(page, /Apply Maximum/, "Confirm profile");
  await expect(
    page.getByText("8 threads · 384 MiB Hash", { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByText("Adjusted to hardware or UCI limits: Hash"),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByText("Maximum selected", { exact: true }),
  ).toBeVisible();
  await page.getByRole("radio", { name: "Custom" }).check();
  await page.getByLabel("CPU threads").fill("99");
  await page.getByLabel("Hash (MiB)").fill("256");
  await expect(apply).toBeDisabled();
  await page.getByLabel("CPU threads").fill("3");
  await page.getByLabel("Hash (MiB)").fill("768");
  await apply.click();
  await confirm(page, /Apply Custom/, "Confirm profile");
  await expect(page.getByRole("alert")).toContainText(
    "Hash exceeds the safe budget",
  );
  await expect(page.getByText("unsafe_custom")).toBeVisible();
  await page.getByLabel("Hash (MiB)").fill("192");
  await apply.click();
  await confirm(page, /Apply Custom/, "Confirm profile");
  await expect(
    page.getByText("Custom selected", { exact: true }),
  ).toBeVisible();
  await page.reload();
  await expect(
    page.getByText("Saved Custom: 3 threads · 192 MiB Hash"),
  ).toBeVisible();

  await page.getByText("Advanced diagnostics", { exact: true }).click();
  await page.getByText("Advertised UCI options", { exact: true }).click();
  await expect(page.getByText(/Range: 1–1024/)).toBeVisible();
  await page.getByRole("button", { name: "Run test analysis" }).click();
  await expect
    .poll(() => writes.at(-1))
    .toMatchObject({
      path: "/analysis",
      body: { limits: { depth: 6, time_ms: 3000 }, multipv: 1 },
    });
  await expect(page.getByText("Variation: e2e4")).toBeVisible();
});

test("benchmark progress, thermal abort, cancellation, stale history and mobile reflow", async ({
  page,
}) => {
  const { state, writes } = await fixture(
    page,
    candidate(managed, "available"),
  );
  state.records = [benchmarkRecord("latest"), benchmarkRecord("older", true)];
  await page.goto("/settings");
  const tab = page.getByRole("tab", { name: "Engine" });
  await page.getByRole("tab", { name: "Game Sources" }).focus();
  await page.keyboard.press("ArrowRight");
  await expect(tab).toBeFocused();
  await expect(page).toHaveURL(origin + settings);
  await expect(page.getByRole("tabpanel", { name: "Engine" })).toBeVisible();
  await expect(
    page.getByText("Recommended: Eco", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Use recommended profile" }).click();
  await expect(page.getByText("Eco awaiting confirmation")).toBeVisible();
  expect(writes).toEqual([]);
  await page.getByRole("button", { name: "Discard changes" }).click();
  await page.getByText("Benchmark history", { exact: true }).click();
  await page
    .getByRole("button", { name: /View benchmark from/ })
    .last()
    .click();
  await expect(page.getByText("Historical result · stale")).toBeVisible();
  await expect(page.getByText("Benchmark methodology changed")).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Use recommended profile" }),
  ).toHaveCount(0);

  await page.getByRole("button", { name: "Run benchmark" }).click();
  await expect(page.getByRole("dialog")).toContainText("including Maximum");
  await confirm(page, /Run hardware benchmark/, "Start benchmark");
  await expect
    .poll(() => writes.at(-1))
    .toEqual({
      path: "/benchmarks",
      body: { confirmed: true },
    });
  await expect(
    page.getByText(
      "CPU temperature unavailable. No thermal readings from the application.",
    ),
  ).toBeVisible();
  await expect(page.getByRole("radio", { name: "Maximum" })).toBeDisabled();
  state.benchmark = benchmarkJob({
    profile: "maximum",
    completed_searches: 30,
    cooling_down: true,
    thermal: {
      level: "warning",
      sensor: "CPU package",
      temperature_c: 94,
      warning_c: 90,
      stop_c: 98,
      source: "hwmon_critical",
    },
  });
  await expect(page.getByText("Cooling down", { exact: true })).toBeVisible();
  await expect(
    page.getByRole("progressbar", { name: "Benchmark search progress" }),
  ).toHaveAttribute("value", "30");
  await expect(page.getByText(/Linux hardware sensor limit/)).toBeVisible();
  await page.goBack();
  await expect(
    page.getByRole("tab", { name: "Configuration" }),
  ).toHaveAttribute("aria-selected", "true");
  await expect(
    page.waitForRequest(
      (request) =>
        new URL(request.url()).pathname === "/api/engines/benchmarks/active",
      { timeout: 1000 },
    ),
  ).rejects.toThrow("Timeout");
  await page.goForward();
  await expect(page.getByText("Cooling down", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Cancel benchmark" }).click();
  await expect(
    page
      .getByRole("status")
      .filter({ hasText: "Benchmark cancelled. Stockfish cleanup completed." }),
  ).toBeVisible();

  await page.getByRole("button", { name: "Retry benchmark" }).click();
  await confirm(page, /Run hardware benchmark/, "Start benchmark");
  state.benchmark = benchmarkJob({
    status: "failed",
    error: { code: "thermal_critical", message: "Benchmark stopped at 98 °C." },
    thermal: {
      level: "critical",
      sensor: "CPU package",
      temperature_c: 98,
      warning_c: 90,
      stop_c: 98,
      source: "hwmon_critical",
    },
  });
  await expect(page.getByRole("alert")).toContainText("thermal_critical");
  await expect(page.getByText("Critical temperature · 98 °C")).toBeVisible();
  await page.getByRole("button", { name: "Retry benchmark" }).click();
  await confirm(page, /Run hardware benchmark/, "Start benchmark");
  const withoutRecommendation = benchmarkRecord("new-complete");
  withoutRecommendation.recommendation = null;
  state.records = [withoutRecommendation];
  state.benchmark = benchmarkJob({
    status: "completed",
    completed_searches: 96,
  });
  await expect(
    page.getByText("No profile recommendation", { exact: true }),
  ).toBeVisible();
  const comparison = page.getByRole("table", {
    name: "Benchmark profile comparison",
  });
  await expect(
    comparison.getByRole("columnheader", { name: "Available RAM" }),
  ).toBeVisible();
  await expect(comparison.getByRole("row", { name: /Eco/ })).toContainText(
    "Unavailable",
  );
  for (const [width, height] of [
    [1440, 900],
    [1280, 720],
    [390, 844],
    [320, 800],
  ]) {
    await page.setViewportSize({ width, height });
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBe(width);
  }
  const measurementScroll = page.getByRole("region", {
    name: "Scroll benchmark measurements",
  });
  await measurementScroll.focus();
  await page.keyboard.press("ArrowRight");
  await expect
    .poll(() => measurementScroll.evaluate((node) => node.scrollLeft))
    .toBeGreaterThan(0);
  await expect(
    page.getByText("Balanced selected", { exact: true }),
  ).toBeVisible();
});

function deferResponse() {
  let release!: () => void;
  const ready = new Promise<void>((resolve) => {
    release = resolve;
  });
  return { ready, release };
}

function pagedBenchmarks() {
  const records = Array.from({ length: 21 }, (_, index) => {
    const record = benchmarkRecord(`benchmark-${index}`);
    record.result.measured_at -= index * 60;
    return record;
  });
  records[20].result.profiles.eco!.duration_seconds = 0.223;
  records[20].recommendation = {
    profile: "performance",
    explanation: "Recommendation from the earlier benchmark.",
  };
  return records;
}

test("benchmark recommendations require fresh applicability after history refresh", async ({
  page,
}) => {
  const { state, writes } = await fixture(
    page,
    candidate(managed, "available"),
  );
  state.records = pagedBenchmarks();
  await page.goto(settings);
  const action = page.getByRole("button", { name: "Use recommended profile" });
  await expect(action).toBeEnabled();

  const firstUrl = origin + "/api/engines/benchmarks?limit=20";
  const firstResponse = deferResponse();
  await page.route(
    firstUrl,
    async (route) => {
      await firstResponse.ready;
      await route.fallback();
    },
    { times: 1 },
  );
  const firstRequest = page.waitForRequest(firstUrl);
  const refresh = page.getByRole("button", { name: "Refresh", exact: true });
  await refresh.click();
  await firstRequest;
  await expect(action).toHaveCount(0);
  await expect(
    page.getByText(
      "Checking whether this result applies to the current engine.",
    ),
  ).toBeVisible();
  firstResponse.release();
  await expect(action).toBeEnabled();

  await page.getByText("Benchmark history", { exact: true }).click();
  await page.getByRole("button", { name: "Earlier benchmarks" }).click();
  await page.getByRole("button", { name: /View benchmark from/ }).click();
  await expect(
    page.getByText("Recommended: Performance", { exact: true }),
  ).toBeVisible();

  const olderUrl = origin + "/api/engines/benchmarks?limit=20&offset=20";
  const olderResponse = deferResponse();
  await page.route(
    olderUrl,
    async (route) => {
      await olderResponse.ready;
      await route.fulfill({
        status: 503,
        json: { detail: "Earlier history could not be refreshed." },
      });
    },
    { times: 1 },
  );
  const olderRequest = page.waitForRequest(olderUrl);
  await refresh.click();
  await olderRequest;
  await expect(action).toHaveCount(0);
  olderResponse.release();
  await expect(page.getByRole("alert")).toContainText(
    "Earlier history could not be refreshed.",
  );
  await expect(
    page.getByText(
      "Current recommendation unavailable. Refresh to verify this result.",
    ),
  ).toBeVisible();
  await expect(page.getByRole("row", { name: /^Eco/ })).toContainText("223.0");
  await expect(action).toHaveCount(0);
  expect(writes).toEqual([]);

  const selectedUrl = origin + "/api/engines/benchmarks/benchmark-20";
  const selectedResponse = deferResponse();
  await page.route(
    selectedUrl,
    async (route) => {
      await selectedResponse.ready;
      await route.fallback();
    },
    { times: 1 },
  );
  const selectedRequest = page.waitForRequest(selectedUrl);
  await page.getByRole("button", { name: "Retry", exact: true }).click();
  await selectedRequest;
  await expect(action).toHaveCount(0);
  selectedResponse.release();
  await expect(action).toBeEnabled();
});

test("explicit benchmark selection survives history pagination and missing records", async ({
  page,
}) => {
  const { state } = await fixture(page, candidate(managed, "available"));
  state.records = pagedBenchmarks();
  await page.goto(settings);
  const eco = page.getByRole("row", { name: /^Eco/ });
  await expect(eco).toContainText("102.0");
  await page.getByText("Benchmark history", { exact: true }).click();
  await page.getByRole("button", { name: "Earlier benchmarks" }).click();
  await page.getByRole("button", { name: /View benchmark from/ }).click();
  await expect(eco).toContainText("223.0");

  await page.getByRole("button", { name: "Newer benchmarks" }).click();
  await expect(
    page.getByRole("button", { name: /View benchmark from/ }),
  ).toHaveCount(20);
  await expect(eco).toContainText("223.0");

  state.records.pop();
  await page.getByRole("button", { name: "Refresh", exact: true }).click();
  await expect(page.getByRole("alert")).toContainText(
    "No completed benchmark has that ID.",
  );
  await expect(eco).toContainText("223.0");
  await expect(
    page.getByRole("button", { name: "Use recommended profile" }),
  ).toHaveCount(0);
  await page
    .getByRole("button", { name: "View latest benchmark", exact: true })
    .click();
  await expect(eco).toContainText("102.0");
});
