# Aimchess Integration PoC — 09.6.2c

**Approved** — Evaluate Aimchess as an external diagnostic benchmark and potential training-data provider through a user-operated PoC. Scope includes local snapshots, manual import, descriptive comparison and controlled reporting-period tests.

**Proposed** — Use provider observations as supplementary context for training review after user validation of access, report definitions, cohorts and reproducibility. Keep ChessForge's approved measurement and confirmation rules authoritative. Defer automation and training-data ingestion until access terms, schemas, permitted reuse and training value are established. [Weakness Detection methodology](WEAKNESS_SPECIFICATION.md)

**TBD** — Live authorization, response shapes, entitlement by period, provider metric units and populations, available training content and permitted storage or reuse. The automated test evidence is synthetic.

## Adapter and report format

The standalone Node.js CLI uses the existing optional frontend development pin for Playwright 1.65.2 (Apache-2.0, Node.js 20+ support). Offline commands use Node.js standard-library modules only. Run development tests with Node.js 24.

- `sync` sends the supplied 14-day Chess.com rapid payload to `POST /api/profile/dashboard/full_report/`. `discover` reads `GET /api/weekly_plan/` and returns a structural inventory of candidate plan, task, exercise, lesson and recommendation collections. Names are clues and counts describe arrays only. The adapter sends no requests to the other four discovered endpoints. Their contracts and uses remain unverified.
- Reports are projected onto the schema in [the synthetic fixture](../tools/aimchess/fixtures/report.json). The field names in this projection are candidates pending live evidence. The categories are opening, tactics, endgame, advantage capitalization, resourcefulness and time management. Missing or differently typed values become null. The adapter never renders HTML. Unknown shapes can be captured as sparse numeric snapshots and halt further requests when they supply neither recognized metrics nor usable window metadata.
- A snapshot is private JSON named `report-<uuid>.json`. It includes a schema version, UTC timestamp, source, requested period and account scope, separately returned metadata, numeric metrics, peer values and denominators when available. Scope includes a configured chess username. Raw bodies, headers, HTML and unknown fields are discarded. Keep snapshots private.
- Use `import` for JSON manually transcribed into the fixture's version 1 contract. Adapt the fixture with values present in an official report, remove unavailable fields and preserve numeric scale. Include a plain-text `definition` or `unit` only if verified on the provider's report. Explicit definitions are attributed to user transcription. Unknown methodology remains marked unknown. Remove all credentials and unrelated personal information from the import file before running the CLI. The live projection retains numeric fields and dates only.
- `compare` takes one Aimchess snapshot and one saved ready ChessForge Performance JSON response (`09.5.4-v1`). It displays provider observations alongside ChessForge phase loss, preliminary major errors, conversion, recovery and archived clock debit metrics, with scope, denominators and support status. Preliminary major errors are broad context for tactics. Equal dates or counts cannot establish cohort equivalence. There are no deltas, rankings, pooled estimates, or changes to local diagnostics.

## Authentication and isolation

Run the browser and CLI in a dedicated OS user account or isolated VM that other same-user agents cannot access. Use a private directory owned by the operator. A directory outside the repository and filesystem permissions such as mode 0700 only protect against other ordinary OS users. Same-user processes can potentially read the profile, environment and process memory. Keep the profile away from Codex, IDE agents, shared storage, backup services and browser sync. Prefer a trusted Node runtime with no preload modules, debug logging, browser traces, recording, proxy overrides or untrusted root certificates.

Playwright opens the official site in the dedicated persistent Chromium profile. Complete login in that window. The adapter watches for a successful direct request to a known path on the exact Aimchess HTTPS origin. It checks the JWT's decoded expiry locally without verifying the claims. It closes the browser before explicit API work and holds the token only in process memory until work ends. The adapter does not write credentials into browser storage. The official site and Chromium may persist their own session artifacts in the profile. Treat the entire profile as sensitive. The adapter performs requests to fixed HTTPS endpoints with `Authorization: JWT <token>` and rejects redirects, including same-origin redirects.

Normal `sync` and `discover` share a rolling seven-day gate after an attempted adapter request. The CLI serializes live operations within the data directory. Explicit `periods` tests can run within that interval and honor a shared stop marker. Expired JWTs, HTTP 401/403/429, unexpected response content and recognizable provider restrictions stop further calls. A stop record contains its timestamp. Before removing `provider-stop.json`, resolve the issue with the provider or in the official UI and observe any required waiting period. A hard-killed process can leave `live.lock`; remove the empty directory only after verifying that no other PoC process is active. Keep one data directory per operator and account. The CLI runs only on demand.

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

Sign in on the official site and open an authenticated report if needed. Verify the 14-day snapshot's game count, date scope, metric values, units, denominators and peer values against the official UI. A sparse snapshot calls for a manual import and subsequent review of the schema. For the weekly plan inventory, wait seven days after the last live request attempt:

```bash
node tools/aimchess/cli.mjs discover --data-dir "$AIMCHESS_DATA" --permitted
```

Run the following only if all listed periods are permitted. For narrower permission, include 14 and only the permitted larger periods in increasing order.

```bash
node tools/aimchess/cli.mjs periods --data-dir "$AIMCHESS_DATA" --username "$AIMCHESS_USERNAME" --days 14,30,90,180,365 --permitted
```

Compare returned counts, days and dates for each requested period against the 14-day baseline. A returned period mismatch stops the run. Identical windows suggest the parameter may be ignored. Identical counts alone can reflect inactive periods. Overlapping windows are repeated views of related games and must never be treated as independent observations.

For offline validation, save an official report transcription as `$AIMCHESS_DATA/manual.json`. In your local ChessForge Performance view, select the relevant dates and cohort, then save the response body of the corresponding `GET /api/analysis/performance` request from the browser's Network panel to `$AIMCHESS_DATA/chessforge.json`. Keep both files private and avoid exporting any headers or session information.

```bash
node tools/aimchess/cli.mjs import --data-dir "$AIMCHESS_DATA" --username "$AIMCHESS_USERNAME" --days 14 "$AIMCHESS_DATA/manual.json"
read -r -p 'Path to the archived report from the previous command: ' AIMCHESS_SNAPSHOT
node tools/aimchess/cli.mjs compare "$AIMCHESS_SNAPSHOT" "$AIMCHESS_DATA/chessforge.json"
```

Share only a credential-free summary of validation findings. Keep the browser profile and real report inputs under operator control.
