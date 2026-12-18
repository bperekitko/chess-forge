# Aimchess Integration PoC — 09.6.2c

**Approved** — Evaluate Aimchess as an external diagnostic benchmark and potential training-data provider through a user-operated PoC. Scope includes local snapshots, manual import, descriptive comparison and controlled reporting-period tests.

**Proposed** — Use provider observations as supplementary context for training review after user validation of access, report definitions, cohorts and reproducibility. Keep ChessForge's approved measurement and confirmation rules authoritative. Defer automation and training-data ingestion until access terms, schemas, permitted reuse and training value are established. [Weakness Detection methodology](WEAKNESS_SPECIFICATION.md)

**TBD** — Live authorization, entitlement by period, provider metric units and populations, and permitted storage or reuse. The supplied [observed-schema fixtures](../tools/aimchess/fixtures/observed/README.md) contain synthetic values, replaced labels and shortened arrays. They establish response shapes only.

## Adapter and report format

The standalone Node.js CLI uses the existing optional frontend development pin for Playwright 1.65.2 (Apache-2.0, Node.js 20+ support). Offline commands use Node.js standard-library modules only. Run development tests with Node.js 24.

- `sync` sends the 14-day Chess.com rapid payload to `POST /api/profile/dashboard/full_report/`. It extracts `total_games` and the overview scores (`you`, `peers`) from `data.blocks`, together with allowlisted detailed diagnostic data. Both overview and details map `ending` to `endgame`. The report creation timestamp and provider version are metadata. The observed full report supplies no returned window boundaries, so they remain null in its snapshot.
- `discover` sends an empty-body `POST /api/home/` and then `GET /api/weekly_plan/`. It prints the daily plan and lesson counts, dated completion history, weekly goals and plan status. It preserves reported completion flags and attempted counts without deriving completion. `statistics` sends `POST /api/profile/dashboard/statistics/` using the same JSON keys as the full report. It prints returned dates, game results and the numeric widget series, guides and changes, with methodology unknown. The profile and dashboard settings endpoints are observed only for session discovery.
- Each `report-<uuid>.json` is a private snapshot with schema version, UTC capture time, source, requested scope, returned metadata, overview scores and projected diagnostic blocks. The game count is kept separate from metric denominators, which remain null in provider reports. Unknown definitions and units remain unavailable. Raw bodies, headers, HTML, free-form report labels and unknown fields are discarded. The snapshot can contain the configured chess username. Keep these files private.
- `import` accepts official full-report JSON directly and applies the same projection offline. The [manual transcription format](../tools/aimchess/fixtures/report.json) also remains supported. Use it when you have copied only visible values and verified text definitions. Keep credentials and unrelated personal information out of input files.
- `compare` takes one Aimchess snapshot and one saved ready ChessForge Performance JSON response (`09.5.4-v1`). It displays provider observations alongside ChessForge phase loss, preliminary major errors, conversion, recovery and archived clock debit metrics, with scope, denominators and support status. Preliminary major errors are broad context for tactics. Equal dates or counts cannot establish cohort equivalence.

## Authentication and isolation

Run the browser and CLI in a dedicated OS user account or isolated VM that other same-user agents cannot access. Use a private directory owned by the operator. A directory outside the repository and filesystem permissions such as mode 0700 only protect against other ordinary OS users. Same-user processes can potentially read the profile, environment and process memory. Keep the profile away from Codex, IDE agents, shared storage, backup services and browser sync. Prefer a trusted Node runtime with no preload modules, debug logging, browser traces, recording, proxy overrides or untrusted root certificates.

Playwright opens the official site in the dedicated persistent Chromium profile. Complete login in that window. The adapter watches for a successful direct request to a known path on the exact Aimchess HTTPS origin. It checks the JWT's decoded expiry locally without verifying the claims. It closes the browser before explicit API work and holds the token only in process memory until work ends. The adapter does not write credentials into browser storage. The official site and Chromium may persist their own session artifacts in the profile. Treat the entire profile as sensitive. The adapter performs requests to fixed HTTPS endpoints with `Authorization: JWT <token>` and rejects redirects, including same-origin redirects.

Normal `sync`, `discover` and `statistics` share a rolling seven-day gate after an attempted adapter request. The CLI serializes live operations within the data directory. Explicit `periods` tests can run within that interval and honor a shared stop marker. Expired JWTs, HTTP 401/403/429, unexpected response content and recognizable provider restrictions stop further calls. A stop record contains its timestamp. Before removing `provider-stop.json`, resolve the issue with the provider or in the official UI and observe any required waiting period. A hard-killed process can leave `live.lock`; remove the empty directory only after verifying that no other PoC process is active. Keep one data directory per operator and account. The CLI runs only on demand.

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
node tools/aimchess/cli.mjs discover --data-dir "$AIMCHESS_DATA" --permitted
# Run on a separate week.
node tools/aimchess/cli.mjs statistics --data-dir "$AIMCHESS_DATA" --username "$AIMCHESS_USERNAME" --permitted
```

Run the following only if all listed periods are permitted. For narrower permission, include 14 and only the permitted larger periods in increasing order.

```bash
node tools/aimchess/cli.mjs periods --data-dir "$AIMCHESS_DATA" --username "$AIMCHESS_USERNAME" --days 14,30,90,180,365 --permitted
```

Compare returned counts, days and dates for each requested period against the 14-day baseline. A returned period mismatch stops the run. Identical windows suggest the parameter may be ignored. Identical counts alone can reflect inactive periods. Overlapping windows are repeated views of related games and must never be treated as independent observations.

For offline validation, save the official full-report JSON body or a manual transcription as `$AIMCHESS_DATA/manual.json`. In your local ChessForge Performance view, select the relevant dates and cohort, then save the response body of the corresponding `GET /api/analysis/performance` request from the browser's Network panel to `$AIMCHESS_DATA/chessforge.json`. Keep both files private and avoid exporting any headers or session information.

```bash
node tools/aimchess/cli.mjs import --data-dir "$AIMCHESS_DATA" --username "$AIMCHESS_USERNAME" --days 14 "$AIMCHESS_DATA/manual.json"
read -r -p 'Path to the archived report from the previous command: ' AIMCHESS_SNAPSHOT
node tools/aimchess/cli.mjs compare "$AIMCHESS_SNAPSHOT" "$AIMCHESS_DATA/chessforge.json"
```

Share only a credential-free summary of validation findings. Keep the browser profile and real report inputs under operator control.
