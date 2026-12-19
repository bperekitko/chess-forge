# Aimchess Integration PoC — 09.6.2c

**Approved** — Evaluate Aimchess as an external diagnostic benchmark and potential training-data provider through a user-operated PoC. Scope includes local snapshots, manual import, descriptive comparison and controlled reporting-period tests.

**Proposed** — Use provider observations as supplementary context for training review after validation of access, report definitions, cohorts and reproducibility. ChessForge measurement and confirmation rules remain authoritative. [Weakness Detection methodology](WEAKNESS_SPECIFICATION.md)

**TBD** — Provider permissions and retention terms, account entitlements, metric calculation methodology, historical calculation windows, units, denominators and cohort equivalence. The [observed-schema fixtures](../tools/aimchess/fixtures/observed/README.md) contain synthetic values, replaced labels and shortened arrays.

## Acceptance and limitations

**Approved** — The user accepted and closed Stage 09.6.2c. The user successfully authenticated and synchronized live, then validated Full Report, Statistics and Home offline using real provider responses. The PoC confirmed request mappings for 7, 14, 30, 90, 180 and 365 days and for `0` (All Available Games).

The Codex sandbox denied read access to the private PoC directory. This finding applies to the tested sandbox profile. Full OS isolation remains unverified. All 14 PoC tests passed locally, and CI passed on `ea36675`. [Quality #112](https://github.com/bperekitko/chess-forge/actions/runs/50469665623)

Field-level validation remains partial. Provider metric methodology is unknown. Where Statistics supplies no matching explicit date axis, daily alignment is inferred when the series length exactly matches the inclusive reported period. Permission for production automation remains unverified.

**Proposed** — Consider direct links that open Full Report in Aimchess as a future integration option.

Under the [09.6.3a methodology](WEAKNESS_SPECIFICATION.md#evidence-based-training-hypotheses--approved-methodology), any future reuse of provider diagnostics as supplementary context remains **Proposed**. Preserve separate source provenance, sample sizes, units and period metadata. Conflicting values and unknown cohort overlap prevent pooling or counting independent corroboration. Home activity describes reported participation. Validation of a training need or of intervention effectiveness requires separate evidence.

## Validated research findings

| Source | All Available Games observation |
| --- | --- |
| Full Report | 476 games |
| Statistics | 955 games, 1,606 points per series from 2022-07-28 through 2026-12-19 |

Statistics and Full Report can return different metric values for identical requested periods. The counts above describe a single validation and are not defaults, expectations or interchangeable sample sizes. Weekly Plan provides metadata only. Scouting returns separate 40-game reports. Neither requires regular synchronization.

## Adapter and report format

The standalone Node.js 24 CLI uses the optional frontend development pin for Playwright 1.65.2 (Apache-2.0). Offline commands use Node.js standard-library modules only.

- `sync` defaults to 14 days and accepts the confirmed Full Report UI periods of 7, 14, 30, 90, 180 and 365 days plus `0` for All Available Games. Explicit returned metadata, when supplied, stays separate from the requested scope. The known report shape supplies no returned date boundaries.
- `sync` and `import` archive Full Report overview scores and detailed diagnostics in `report-<uuid>.json`. The projection preserves ECO labels such as `C53 (5)` as supplied, with the code and reported sample count available separately. It also retains opening names, colors (including `Both` and `both`), peer rating and threshold labels, time-management and weekday categories, and provider timestamps. Timestamp strings without a timezone retain that form. Game count is separate from metric denominators, which remain unknown unless explicitly documented in a supported manual transcription. The [version 1 manual transcription](../tools/aimchess/fixtures/report.json) remains supported.
- `statistics` and `import-statistics` archive the rating and six metric series with benchmark guides, reported changes, game results and period metadata in `statistics-<uuid>.json`. Use `--days 0` for the historical baseline. Later imports or permitted live calls append observations with their own scope and capture time. Each archive keeps the original series order and nulls. Assign dates per series only when an explicit axis matches the values, is strictly increasing, and falls within the reported bounds when supplied, or when the value count exactly matches the inclusive daily period. The alignment basis is recorded. Statistics accepts ISO calendar dates and English provider dates such as `05 Dec 2026`. The archive retains the original date strings alongside the ISO calendar dates used for alignment. Keep overlapping snapshots together to retain conflicting observations, including differences from different requested periods. No observation overwrites another.
- `home` and `import-home` archive reported daily completion, exercise availability and attempt counts, dated completion history and weekly goal progress in `home-<uuid>.json`. These fields support activity tracking. Home date fields preserve input dates and ISO timestamps verbatim, including any supplied offset. Training duration and exercise accuracy remain unknown. `discover` also prints Weekly Plan metadata as a separate optional inspection.
- Each snapshot carries a schema version, dataset, UTC capture time and acquisition source. Full Report and Statistics retain independent provenance and projections. Raw bodies, HTTP metadata and fields outside the typed projections are discarded. Keep snapshots and source files private. A dedicated data directory identifies the Home account.

- `compare` takes one Aimchess snapshot and one saved ready ChessForge Performance JSON response (`09.5.4-v1`). It displays provider observations alongside ChessForge phase loss, preliminary major errors, conversion, recovery and archived clock debit metrics, with scope, denominators and support status. Preliminary major errors are broad context for tactics. Equal dates or counts cannot establish cohort equivalence.

## Authentication and isolation

Run the browser and CLI in a dedicated OS user account or isolated VM that other same-user agents cannot access. Use a private directory owned by the operator. A directory outside the repository and filesystem permissions such as mode 0700 only protect against other ordinary OS users. Same-user processes can potentially read the profile, environment and process memory. Keep the profile away from Codex, IDE agents, shared storage, backup services and browser sync. Prefer a trusted Node runtime with no preload modules, debug logging, browser traces, recording, proxy overrides or untrusted root certificates.

Playwright opens the official site in the dedicated persistent Chromium profile. Complete login in that window. The adapter watches for a successful direct request to a known path on the exact Aimchess HTTPS origin. It checks the JWT's decoded expiry locally without verifying the claims. It closes the browser before explicit API work and holds the token only in process memory until work ends. The adapter does not write credentials into browser storage. The official site and Chromium may persist their own session artifacts in the profile. Treat the entire profile as sensitive. The adapter performs requests to fixed HTTPS endpoints with `Authorization: JWT <token>` and rejects redirects, including same-origin redirects.

Normal `sync`, `home`, `discover` and `statistics` share a rolling seven-day gate after an attempted adapter request. The CLI serializes live operations within the data directory. Explicit `periods` tests can run within that interval and honor a shared stop marker. Expired JWTs, HTTP 401/403/429, unexpected response content and recognizable provider restrictions stop further calls. A stop record contains its timestamp. Before removing `provider-stop.json`, resolve the issue with the provider or in the official UI and observe any required waiting period. A hard-killed process can leave `live.lock`; remove the empty directory only after verifying that no other PoC process is active. Keep one data directory per operator and account. The CLI runs only on demand.

## Provider access and user validation

Review current provider terms and account entitlements through the official site before invoking live commands. Browser-observed endpoints are not evidence of a supported third-party API or permission to automate, retain, or redistribute its output. Use `--permitted` only when permitted by the provider and your subscription. If permission is unclear, stop and use the manual workflow only if copying the relevant data is permitted.

From the repository root in the isolated account:

```bash
node --test --test-isolation=none tools/aimchess/poc.test.mjs
npm --prefix frontend ci --include=dev
(cd frontend && ./node_modules/.bin/playwright install chromium)
AIMCHESS_DATA="$HOME/.chess-forge-aimchess"
read -r -p 'Chess.com username: ' AIMCHESS_USERNAME
node tools/aimchess/cli.mjs sync --data-dir "$AIMCHESS_DATA" --username "$AIMCHESS_USERNAME" --permitted
```

Sign in on the official site and open an authenticated report if needed. Verify the 14-day snapshot's game count, date scope, metric values, units, denominators and peer values against the official UI. A sparse snapshot calls for a manual import and subsequent review of the schema. For discovery and statistics, space normal live commands at least seven days apart, including from the last sync or period test:

```bash
node tools/aimchess/cli.mjs home --data-dir "$AIMCHESS_DATA" --permitted
# Run on a separate week.
node tools/aimchess/cli.mjs statistics --data-dir "$AIMCHESS_DATA" --username "$AIMCHESS_USERNAME" --permitted
```

Run the following only if all listed periods are permitted. A permitted subset of two or more periods uses the same order, with All Available Games last.

```bash
node tools/aimchess/cli.mjs periods --data-dir "$AIMCHESS_DATA" --username "$AIMCHESS_USERNAME" --days 7,14,30,90,180,365,0 --permitted
```

Compare returned counts, days and dates for each requested period against the first requested period. A returned period mismatch stops the run. Identical windows suggest the parameter may be ignored. Identical counts alone can reflect inactive periods. Overlapping windows are repeated views of related games and must never be treated as independent observations.

For offline validation, save the official full-report JSON body or a manual transcription as `$AIMCHESS_DATA/manual.json`. In your local ChessForge Performance view, select the relevant dates and cohort, then save the response body of the corresponding `GET /api/analysis/performance` request from the browser's Network panel to `$AIMCHESS_DATA/chessforge.json`. Keep both files private and avoid exporting any headers or session information.

```bash
node tools/aimchess/cli.mjs import --data-dir "$AIMCHESS_DATA" --username "$AIMCHESS_USERNAME" --days 14 "$AIMCHESS_DATA/manual.json"
read -r -p 'Path to the archived report from the previous command: ' AIMCHESS_SNAPSHOT
node tools/aimchess/cli.mjs compare "$AIMCHESS_SNAPSHOT" "$AIMCHESS_DATA/chessforge.json"
```

For offline Statistics and Home validation, import permitted JSON bodies from private files. Repeat the Statistics import with each subsequent observation and its actual requested period.

```bash
node tools/aimchess/cli.mjs import-statistics --data-dir "$AIMCHESS_DATA" --username "$AIMCHESS_USERNAME" --days 0 "$AIMCHESS_DATA/statistics.json"
node tools/aimchess/cli.mjs import-home --data-dir "$AIMCHESS_DATA" "$AIMCHESS_DATA/home.json"
```

Share only a credential-free summary of validation findings. Keep the browser profile and real report inputs under operator control.
