# ChessForge v0.2.0 — Game Intelligence

## Status and Scope

**Approved** records explicit user direction or existing approved requirements. **Proposed** marks candidate deliverables or acceptance criteria that require approval. **TBD** marks an unresolved decision. The user accepted Stages 09.0 through 09.1.4 and authorized implementation of Stage 09.1.5. The approved stage sequence requires separate authorization for subsequent implementation stages. See [D-047](DECISIONS.md#d-047--game-intelligence-release-boundaries-and-sequence) and the [roadmap](ROADMAP.md#stage-09-implementation-breakdown--approved-sequence).

### Release objectives — Approved

Use the player's own completed games to show how they play, where they repeatedly lose opportunities, and which positions are worth reviewing. Provide evidence from the original games so the user can verify recommendations before acting on them.

- Import games from local PGN files, including over-the-board games, and synchronize public Chess.com and Lichess games. Store imported games locally.
- Analyze games with local Stockfish over UCI and make the source moves, evaluations and relevant variations explorable.
- Provide performance and time analytics, evidence-backed weakness detection, verified training position extraction and diagnostic reports.
- Defer the Personal Puzzle Bank, interactive position training, spaced repetition and automatic training position assignment to **v0.3.0**. v0.2.0 extraction ends at verified positions with source evidence available for inspection and diagnostic export. The board used to inspect game evidence belongs to Game Intelligence. Solving, scoring and scheduling practice belong to Personal Practice.
- Preserve the released [Training Foundation](MVP.md). XP progression, achievements, challenges, competency assessment, Skill Tree, adaptive planning, and expanded library functionality are outside the approved v0.2.0 scope.

### Product and system constraints — Approved

| Product principle | Application in Game Intelligence |
| --- | --- |
| Zero Decision Fatigue | Keep the current daily training flow available while games are imported or analyzed. Diagnostics stay outside onboarding. Use each user's own setup and retain the optional campaign. |
| Consistency Over Intensity | Game time stays separate from training time. Analysis creates no new training obligation, changes no duration budget and does not alter rest-day or streak rules. |
| Evidence-Based Training | Trace aggregate findings, priorities and extracted positions to the source move, game and relevant analysis. Distinguish engine output, heuristics and hypotheses. Represent missing data explicitly and qualify findings when evidence is insufficient. |
| Mastery Over XP | Keep diagnostic priority, rating, demonstrated competence and XP independent. Game analysis neither awards training credit nor changes mastery. |
| Own Your Data | Store records locally and keep local PGN import, analysis with an installed engine, browsing, reporting, and backup/restore available offline. Use the network for public-source synchronization, engine acquisition or update, and other existing online operations. Sharing a diagnostic export is the user's choice. |

Preserve single-user loopback access, local SQLite and incremental migrations in the approved modular monolith. Preserve plans and exercise snapshots, training history, active and interrupted sessions, calendar, streaks, the Library, and versioned JSON plan import with explicit approval. Updates and restores retain the existing backup and verification safeguards. Select exact dependency versions only after compatibility and licensing review. Use the [approved architecture](ARCHITECTURE.md), [conceptual data model](DATA_MODEL.md), [backup procedures](BACKUP_RECOVERY.md), and [testing strategy](TESTING.md).

### Design references and interpretation

[Game Analyzer Design](GAME_ANALYZER.md) and [GA-01–GA-11](REQUIREMENTS.md#game-analyzer-requirements--approved) define the approved functional and analytical behavior. Their end-to-end extraction and practice design spans releases as specified above. The existing [Skill Tree](SKILL_TREE.md) and [Training Planner](TRAINING_PLANNER.md) describe future integration concepts. Diagnostic export may support the existing user-mediated ChatGPT workflow. Reports and positions do not alter plans, schedule practice, or bypass the existing plan approval process.

Use the Analysis navigation entry and its Overview, Games, Performance, Weaknesses and Reports areas specified in [UX/UI Design](UX_UI.md#analysis-workspace--approved). Keep existing training workspaces available, hide unavailable modules and metrics, and follow [Dark Forge](DESIGN_SYSTEM.md) and its WCAG 2.2 AA requirements. Inspect approved mockups before any UI implementation stage. The Game Explorer v3 prototype is **Approved**. The first Analysis route is `/analysis`.

## Implementation stages

The order and stage names are **Approved**. Dependencies below identify prerequisite outputs and applicable designs within that sequence. Deliverables describe the proposed stage allocation for the approved release capabilities. Acceptance criteria are **Proposed** and should be confirmed before implementing the affected behavior. Stage 09.1 records the subsequently approved import requirements. Analytical thresholds and the other stage-specific proposals remain open.

### 09.0 — Scope & Specification

**Accepted** by the user.

- **Objective** — Translate the approved release boundaries and stage order into a release-specific specification.
- **Dependencies** — Released v0.1.0, the user's Stage 09.0 brief and the approved product, Game Analyzer, UX, architecture and test designs.
- **Proposed deliverables** — This specification, updated roadmap and decision register, and an inventory of decisions for later approval.
- **Exclusions** — Application code, dependency changes, engine installation, schema changes, implementation approval and release acceptance.
- **Proposed acceptance** — The three records agree on release order and scope, every stage has dependencies and an acceptance proposal, references resolve, and criteria and unresolved decisions are distinguishable from approved requirements.

### 09.1 — Game Database & Import

**Approved requirements**

- Import standard chess games from Chess.com, Lichess and local multi-game PGN files. Identify the user explicitly during PGN import.
- Configure sources under **Settings → Game Sources**. Offer to reuse the existing Chess.com profile username after confirmation.
- Default the initial online import to the latest 100 rated Rapid games. Allow changes to game count, time control and date range. Synchronize at startup and on manual request.
- Compare source identifiers and game content for deduplication. Support intentional deletion and diagnostic exclusion.
- Store original PGN and structured game records locally in SQLite. Preserve unavailable metadata and include the new data in backup, recovery and full-data export. Keep import independent of engine analysis.

The [approved breakdown](ROADMAP.md#stage-091-breakdown--approved) is 09.1.1 Data Foundation, 09.1.2 PGN Import, 09.1.3 Chess.com Integration, 09.1.4 Lichess Integration, 09.1.5 Import UI/UX and 09.1.6 Acceptance & Integration.

#### 09.1.1 — Data Foundation

**Approved acceptance** covers preservation of v0.1.0 data during migration, structured games and moves, multiple source references per logical game, explicit missing metadata, invalid records rejected, diagnostic exclusion with source data retained, round-trip backups and complete exports, and regression checks for the existing MVP.

**Approved 09.1 integration acceptance** covers representative public-source and offline PGN fixtures. Repeating an import or synchronization preserves a single logical game under the agreed identity rules. Network errors, rate limits, malformed files and interrupted retries preserve committed games.

**Status** — Accepted by the user after code review, manual regression testing and CI Quality #36. See the [schema and migration](DATA_MODEL.md#stage-0911-game-data-foundation--implemented).

##### Source contracts and proposed import policies

- **Chess.com contract.** The player archive lists monthly URLs. The monthly JSON supplies the game URL, final PGN and final FEN, rule identifier, end time in Unix seconds and per-color player records. Start time is documented as Daily-only in the monthly archive. Chess.com documents player UUIDs in the live archive and does not guarantee a top-level game UUID in the monthly contract. The monthly contract describes ratings after the game, so the import adapter must verify the meaning of rating fields before comparing sources or labeling them as pre-game ratings. [Chess.com PubAPI](https://www.chess.com/news/view/published-data-api#pubapi-endpoint-games-archive)
- **Lichess contract.** The user-games endpoint streams PGN or NDJSON. NDJSON supplies case-sensitive game `id`, variant, speed, creation and last-move timestamps, player data and status. `pgnInJson=true` requests the original PGN alongside structured data. Initial FEN, opening, winner and clock fields can be absent. Keep `lastMoveAt` distinct from a confirmed game end time and verify clock units and per-ply alignment before mapping observations to milliseconds. [User export endpoint](https://raw.githubusercontent.com/lichess-org/api/master/doc/specs/tags/games/api-games-user-username.yaml), [game response schema](https://raw.githubusercontent.com/lichess-org/api/master/doc/specs/schemas/GameJson.yaml)
- **Online identity and conflicts.** Stage 09.1.3 defines Chess.com matching and review. Stage 09.1.4 uses the exact case-sensitive Lichess NDJSON `id` as source identity. Automatic matching requires independent occurrence evidence. The user rejected the proposed 60-second allowance. Policies for future source revisions and per-field provenance remain TBD.
- **Deletion.** Explicit PGN re-import is implemented in 09.1.2. Chess.com suppression and explicit restoration are implemented in 09.1.3, and Lichess suppression and explicit restoration in 09.1.4. Handling derived analysis after intentional deletion remains TBD. Diagnostic exclusion is a reversible setting that retains the game and evidence.

#### 09.1.2 — PGN Import

**Approved** — Preview and explicitly confirm offline import from one or more local PGN files. Suggest a player from the local profile and require explicit color selection. Support standard chess and valid custom starting positions, validate moves, keep original PGN including annotations and variations, and record available clocks. Report per-game failures, exact duplicates, potential duplicates and conflicting metadata. Require confirmation to link potential duplicates, preserve existing records on conflicts, and allow explicit re-import after deletion. The API is the delivery boundary for this stage. Graphical import is assigned to 09.1.5.

**Status** — Accepted by the user after code review and CI Quality #38.

##### API contract

All routes share the loopback backend's host and origin checks. Complete the local profile before previewing. The backend performs the import offline.

| Method and path | Request | Response |
| --- | --- | --- |
| `POST /api/games/imports/pgn/preview` | JSON `{"files":[{"name":"club.pgn","encoding":"utf-8","content_base64":"…"}]}`. Encoding is optional and defaults to UTF-8. | `200` with `token`, `expires_in_seconds`, `files`, game status `counts` and `file_errors`. Preview is read-only. |
| `POST /api/games/imports/pgn/{token}/confirm` | JSON `{"decisions":{"<entry_id>":{"action":"create","color":"white"}}}`. Allowed actions are `create`, `merge` and `skip`. Both write actions require `white` or `black`. Merge also requires the `target_game_id` from the preview. | `200` with `token`, final `files`, `counts` and `file_errors`. Repeating the same successful confirmation returns the existing result while the token is retained. |
| `DELETE /api/games/imports/pgn/{token}` | No body. | `204`. Cancels a pending preview. |

Each file includes a one-based `file_number`, basename, encoding, optional `file_error`, and `games`. Entries have a UUID `entry_id`, one-based `ordinal`, status, available player names/date/result, main-line ply count, optional `suggested_color`, and lists of errors and warnings. Preview statuses are `new`, `duplicate`, `ambiguous`, `conflict` and `error`. Candidates report IDs, whether they are earlier entries in the same batch, any known colors, players, date, start time and result. The `conflicts` list names all differing known fields. The `identity_conflicts` subset identifies fields that block a merge. The response flags when the candidate list is limited. An earlier batch entry may be a merge target if the same confirmation creates it. A candidate's current user color must agree with the confirmed selection. Omitted decisions skip eligible entries. Confirmation adds `created`, `merged` or `skipped` for affected entries, with the persisted `game_id` for saved games and known duplicates.

A malformed envelope or invalid decision returns `422`. Oversized HTTP preview bodies return `413`, unsupported media types return `415`, and a changed review, cancelled or expired preview returns `409`. Storage errors return `503`. A stale review requires a new preview. Previews and retry receipts expire after 15 minutes. The local process keeps up to four entries and clears them after a successful database restore or on restart. A failed write rolls back the full confirmation and leaves the token available for retry while valid.

##### Identity, evidence and limits

- Compute the PGN occurrence key as `sha256:<exact-file-bytes digest>:<one-based game ordinal>`. An identical file renamed on disk still produces the same keys. Ordinals count malformed game sections where the next boundary can be recognized. A repeated key with different decoded PGN, different moves or contradictory known identity data is a source conflict and leaves the stored record intact. An unchanged linked PGN remains an exact duplicate even when its non-identity fields differ from the canonical game.
- Use the canonical starting FEN and full ordered UCI main line for content candidates, then compare known names by color and known calendar dates. Different known players or dates support keeping separate games. Compare names after NFC normalization, case folding and whitespace normalization. Date-only records remain date-only. Different known start times or results are identity conflicts and block a link. No elapsed-time tolerance is applied. A matching candidate with different ratings, rated status, time controls, termination labels or opening metadata can be explicitly linked or kept as a separate game. Linking requires the same confirmed playing color. It appends the original PGN and tags as a source and preserves the existing canonical game, moves, notes and diagnostic inclusion.
- Standard chess supports custom six-field FEN, castling, promotion, en passant and Black to move. The parser validates main-line and variation SAN against legal moves, generates canonical SAN and UCI and records the FEN after every main-line move. The Result tag must agree with the movetext marker. The reported marker must also match any terminal outcome of the final main-line board, including checkmate, stalemate and automatic draws under standard chess rules. A terminal game marked `*` is reported as an error. For a non-terminal board, keep the declared result, including resignation, timeout and draw by agreement. Claimable draws do not determine the result. A declared ply count must match the main line. Source annotations, comments, variations and line endings are stored as decoded text. UTF-8 with an optional leading BOM, explicitly selected Windows-1252 and ISO-8859-1 are supported. The raw BOM contributes to file identity.
- Move comments can supply `%clk` and `%emt` in `H:MM:SS` or `M:SS` with up to three fractional digits. Store reported times in milliseconds. Malformed or contradictory annotations report a warning and leave the field unavailable. Preserve partial dates, complex time controls and other original tags in the source; normalize time quantities only when explicit and supported. Use UTC instants only when both UTC date and time are known.
- Limit previews to a 3 MiB JSON body, eight files, 1 MiB per file, 2 MiB decoded per batch, 500 game records, 12,000 main-line plies and 120,000 parsed game tokens per batch. A game is limited to 1,000 main-line plies, 20,000 lexical tokens and 32 variation levels. Show up to 25 candidates per game. Recover at identifiable tagged or blank-separated game boundaries. An unclosed comment can obscure a subsequent boundary. PGN dialects such as null moves and non-SAN prose in the movetext require correction before import.

##### Dependency and distribution

The import uses `chess==2.0.0` (python-chess), GPL-3.0-or-later. The pinned pure-Python wheel was verified with the import fixtures on Python 3.12.3. Extras are unnecessary. The installer fetches the wheel separately and verifies its SHA-256. ChessForge's existing project-wide licensing terms are unchanged. The user approved private use and separately directed a development source push to the existing repository. Public release and distribution of the new version require separate authorization and licensing review.

GPLv3 section 2 permits running the program and private use without conveyance conditions. Conveying GPL-covered copies requires preserving notices and supplying the license text. Applicable distribution duties can also include GPL licensing of a covered combined work, making Corresponding Source available for object-code distribution and providing Installation Information in specified cases. Review the intended distribution and integration under sections 4–6 before releasing an installable version. [Package metadata and license](https://pypi.org/project/chess/2.0.0/), [GPLv3 full text](https://spdx.org/licenses/GPL-3.0-or-later.html), [v0.1.0 distribution terms](../README.md#licensing-and-distribution)

#### 09.1.3 — Chess.com Integration

**Approved** — Synchronize completed standard games through the public Published Data API. Confirm the local user's provider account before syncing. Initially select the latest 100 rated Rapid games, subject to configurable count, rating, class and date filters. Run startup and manual synchronization in the background. Preserve canonical records, automatically link only with independent confirmed identity evidence, and persist conflicts and ambiguous records for review. Respect intentional deletion in online synchronization and support explicit re-import. The graphical interface belongs to 09.1.5.

**Status** — Accepted by the user after code review and CI Quality #40.

The Rapid filters use the provider's game class (`time_class` from Chess.com and `speed` from Lichess). Games at 10+0, 10+5, 15+5 and 15+10 qualify when the provider labels them Rapid and they meet the rating, date and selection settings. The providers can classify the same clock differently. For example, 30+0 is Rapid on Chess.com and Classical on Lichess. [Chess.com time classes](https://support.chess.com/en/articles/8705367-why-are-there-different-ratings-in-live-chess), [Lichess time classes](https://lichess.org/faq#time-controls)

##### Public API contract

ChessForge fetches the player resource, archive index and monthly JSON through unauthenticated HTTPS GETs to `api.chess.com`. It validates player username and stable numeric `player_id`, archive URLs and UTC end-month boundaries. Use `live:<id>` or `daily:<id>` from the exact game path on `chess.com` or `www.chess.com`. Monthly JSON can contain a separate top-level game UUID and per-color player UUIDs. Preserve them in source evidence. Archived timestamps are Unix seconds. Daily games may provide `start_time`. Live games can establish a start from PGN UTC tags. The authenticated Chess.com website and premium plans are outside the connector's requirements. ChessForge is independent of Chess.com. [Published Data API](https://www.chess.com/news/view/published-data-api), [PubAPI use and affiliation guidance](https://support.chess.com/en/articles/9650547-what-is-the-pubapi-and-how-do-i-use-it)

The adapter checks `rules`, `time_class`, `rated`, `time_control`, player result codes and legal PGN replay. It verifies supplied FENs against the replayed position. Four-field historic FENs can omit move counters. A different final board or conflicting result is a per-record error. A counter-only disagreement is a warning, with both the supplied FEN and the replayed counters preserved. Canonical rating values come from the PGN tags when present. PubAPI describes JSON ratings as post-game, so keep those values in the source observation. The bounded live check on 2026-12-08 retrieved the profiles, archive indexes and monthly JSON for public accounts Hikaru and Erik. It independently normalized 12 Rapid games from February 2025 and 12 Daily games from October 2009. The 12 Daily provider FENs had different halfmove counters and matching board positions. The checked JSON and PGN ratings agreed. A separate service smoke test wrote two Daily games to a temporary database through confirmation and synchronization. [Monthly JSON contract and result codes](https://www.chess.com/news/view/published-data-api#pubapi-endpoint-games-archive)

##### Selection, recovery and identity

- The initial selection sorts records newest first by UTC end time within each official month, with a deterministic source-ID tie break. It stops after the configured eligible count, defaults to 100 rated Rapid games and uses inclusive end-date filters. Copies appearing outside their own UTC end month cannot consume the initial quota. Changing the account or selection filters starts a new selection. The startup switch alone keeps the existing cursor and cache.
- Before each startup, manual or resumed job accesses an archive, fetch the confirmed username's profile and compare its stable `player_id` with the stored value. A mismatch persists `reconfirmation_required` and stops archive access and automatic retries. Filter updates and restarts retain the block. The user must explicitly confirm an account again. Confirmation of a different ID starts a fresh selection and preserves all imported games. Temporary profile lookup failures follow the normal retry path. Unavailable, malformed or redirected profiles stop the job before archive access. Profile validation uses the current PubAPI response, whose freshness is subject to Chess.com's CDN. [Player profile and caching contract](https://www.chess.com/news/view/published-data-api#pubapi-endpoint-player)
- Following the initial selection, reconcile the current and previous UTC months, the two newest relevant listed months, newly listed months and one previously checked historical month per run. Keep the lower end-time boundary of a capped initial selection. Late results within that boundary can enter the corpus. Older results outside the sample require a broader filter. Avoid a full history download on each synchronization. Conditional archive requests use Cache-Control, Age, Expires, ETag and Last-Modified. Honor cache freshness and Retry-After. Requests run serially with time and decoded-size limits and follow no redirects.
- Keep one active synchronization job. Commit small record batches and checkpoint the selection cursor and completed archives. A rate limit or connection failure keeps previous writes and schedules a bounded exponential retry, respecting Retry-After. Startup and retry run outside the training request path. A clean shutdown checkpoints an interrupted job. Startup resumes persisted running or interrupted work. A successful database restore invalidates pending writes from an in-flight reply. An interrupted write reservation, account change or older restored backup can require another sync.
- The official archive URL provides the numeric game identity. A PGN `Link` may instead use the game UUID on the official Chess.com host. It must match the archive record’s game-level `uuid` and the same game type. The original PGN is retained. The next synchronization after this parser change rebuilds old archive checkpoints and reselects the configured historical sample once. Stored games, account settings and suppressions remain in the database.
- Exact Chess.com identifiers take precedence. An unchanged observation is a duplicate. Conflicting observations for that ID are retained for review, and can be acknowledged by skipping while the existing authoritative provider record is preserved. Different verified Chess.com IDs are separate occurrences. Matching starting FEN and UCI alone never licenses an automatic link. A compatible pre-existing source must independently name the exact official game URL in its source URL or original PGN `Link` or `Site` tag. The URL must identify exactly one candidate, and known players, date, exact start time, result, color, and available metadata must agree. Similar content without that evidence is eligible for review. The proposed 60-second allowance is rejected for automatic deduplication.
- Review can append compatible evidence to the selected game, save an independent occurrence, or skip the observation. Different colors or incompatible identity block links. A conflicting provider ID already assigned to a game cannot be installed on a second game. Adding a source never rewrites primary metadata, moves, notes or diagnostic inclusion. Suppressions block routine sync, including manual refresh. Explicit re-import fetches the exact suppressed provider ID from the recorded historical username and month, including after an account switch. If the username matches the currently confirmed account, revalidate its `player_id` first. Remove suppression in the same transaction that imports the game, links it, or queues an actionable review. Reopen an identical resolved or skipped review when that decision is needed again. A failed fetch, invalid observation, occupied provider ID or failed write retains suppression.

##### Local backend contract

Base path `/api/game-sources/chess-com`. Existing loopback and origin checks govern every route. State timestamps and retry deadlines are Unix seconds. Game timestamps remain UTC milliseconds.

| Method and path | Behavior |
| --- | --- |
| `GET /` | Read the profile username suggestion, confirmed account and filters, synchronization state, pending review count and suppression count. |
| `PUT /account` | Confirm `{"username":"…","confirmed":true,"filters":{…}}` and validate the public profile before saving. Explicit confirmation clears `reconfirmation_required`. Default filters may be omitted. |
| `PUT /filters` | Set `count` (1–5,000), nullable `time_class` (bullet/blitz/rapid/daily), `rating` (rated/unrated/any), nullable ISO `since` and `until`, and `startup` (boolean). This replaces the full filters object. |
| `POST /sync` | Return `202` and start a background job. Read state to follow progress, archive month, timestamps, counters, malformed and unsupported records, warnings, retry deadline, and `reconfirmation_required` status. The first 100 errors and first 100 warnings per job include record locations. |
| `GET /reviews?offset=0&limit=25` | Page through pending observations. `GET /reviews/{id}` includes original PGN, source metadata, candidate IDs, hard blockers and reviewable metadata conflicts. |
| `POST /reviews/{id}` | Apply `{"action":"link","target_game_id":"…"}`, `{"action":"keep_separate"}` or `{"action":"skip"}`. Recheck current identity and color in the write transaction. |
| `DELETE /games/{id}` | Delete the selected logical game with a Chess.com source and record its suppressions in the same transaction. Return `204`. |
| `GET /suppressed?offset=0&limit=25` | Page through suppressed provider IDs. |
| `POST /suppressed/{external_id}/restore` | Fetch the recorded archive once and explicitly re-import that ID. Return `imported`, `linked` or `review`. An occupied provider ID returns `409` and retains suppression. |

Concurrent work, a stale review, an active retry delay or missing confirmation returns `409`. Invalid input returns `422`. Upstream unavailability, rate limits, protocol errors and offline failures are surfaced separately. A job addresses at most 36 monthly archives before checkpointing a continuation. Sync records are described in [Data Model](DATA_MODEL.md#stage-0913-chesscom-synchronization--implemented).

#### 09.1.4 — Lichess Integration

**Approved** — Synchronize completed standard chess games using the public Lichess API and explicit account confirmation. The initial selection defaults to 100 rated Rapid games. Keep configuration, retry state and checkpoints independent of Chess.com. The graphical interface belongs to 09.1.5.

**Status** — Accepted by the user after code review and CI Quality #42.

##### Public API and normalization

- Fetch `GET https://lichess.org/api/user/{username}` anonymously. Store the normalized username, provider ID and account `createdAt`. Lichess can return a lowercase ID derived from the username, so registration time also distinguishes an account replacement. Before each job, verify both stored values. A mismatch persists `reconfirmation_required` and stops synchronization until explicit confirmation. Closed, unavailable or malformed profiles cannot start an export. [Public account schema](https://raw.githubusercontent.com/lichess-org/api/master/doc/specs/schemas/User.yaml)
- Stream `GET /api/games/user/{username}` with `Accept: application/x-ndjson`, `pgnInJson=true`, `moves=true`, `tags=true`, `clocks=true`, `opening=true`, `lastFen=true`, `finished=true`, `ongoing=false` and `evals=false`. Explicit restoration uses JSON from `GET /game/export/{id}` for the exact ID. Requests use the official HTTPS host, a ChessForge user agent, no authorization, and one active request at a time for Lichess. Do not follow redirects or use environment proxies. Wait at least 60 seconds after HTTP 429 and honor a later Retry-After. The client bounds profile responses to 128 KiB, NDJSON records to 2 MiB and streams to 128 MiB and ten minutes, with a five-second connect and 20-second read timeout. [User game export](https://lichess.org/api#tag/Games/operation/apiGamesUser), [Lichess API tips](https://lichess.org/page/api-tips)
- Keep the original API-supplied PGN and structured fields from the response. Normalize legal standard chess and standard custom starts (`fromPosition`). Reject unsupported rules, unfinished or abandoned games, contradictory results and incompatible initial or final positions. Reconstruct SAN, UCI and complete FENs by legal PGN replay. Compare supplied `moves`, `lastMove` and the final board, side to move, castling rights and en passant in `lastFen`. Lichess exports a position with counters that need not match game history, so use the replayed counters. Associate the user with exactly one color through the confirmed player ID. PGN tags and structured ratings, time control, result and opening cannot contradict one another. Keep the provider's game status, opening details and rating changes in the source evidence. Creation time is the canonical start and uses UTC milliseconds. Retain `lastMoveAt` as provider evidence and leave canonical end time unavailable. [Lichess game schema](https://raw.githubusercontent.com/lichess-org/api/master/doc/specs/schemas/GameJson.yaml), [Lichess exporter](https://github.com/lichess-org/lila/blob/master/modules/api/src/main/GameApiV2.scala)
- `clock.initial` and `clock.increment` are seconds. `clocks` contains centiseconds interleaved from the actual first mover. Convert each aligned per-ply observation to milliseconds. Ignore a trailing clock observation with no move. Lichess-generated PGN rounds clocks to seconds and can place the clock tag one move later on a Black-start game. Compare against the aligned or shifted tags as supported by the evidence. A missing NDJSON value can use an independently aligned PGN reading. If valid aligned readings disagree after rounding, keep both in source evidence, report the discrepancy at its ply and leave that canonical clock unavailable. Preserve compatible readings at other plies. Where Black-start PGN alignment remains ambiguous, use only readings supported by every plausible alignment. Elapsed time is never inferred from remaining time. This policy applies when an observation is normalized and preserves already-imported canonical move history. [Clock history](https://github.com/lichess-org/lila/blob/master/modules/core/src/main/game/data.scala#L55-L62), [PGN clock rendering](https://github.com/lichess-org/lila/blob/master/modules/game/src/main/PgnDump.scala#L167-L177)

##### Selection, recovery and identity

- Select the latest eligible games in descending creation order. Keep the provider's order among ties for the initial quota and count each valid ID once, including games already saved, linked or sent to review. Stop the initial stream as soon as the quota is committed. By default the rating filter is sent to Lichess and also checked locally. Speed is filtered locally so standard custom-position games can be included even when their provider performance category differs from their speed. Date filters use inclusive UTC creation dates.
- Incremental requests run in ascending creation order up to a fixed horizon. The recent scan revisits seven days before the last completed horizon. Each incremental job also scans at most one older window of up to 30 days, walking backward toward the later of account creation, the configured start date and the initial floor if an import limit was reached. It then wraps to the newest historical window. This eventually revisits old creation dates, including those of correspondence games that finished after the recent overlap. Recovery uses separate durable cursors for recent and historical scans. Commit observations and their timestamps in batches of up to 20. Resume each interrupted stream inclusively at its last committed timestamp and advance the historical window only after reading it successfully. Provider IDs handle repeated records and ties. Transport interruptions or partial NDJSON lines leave completed batches available. The time to revisit an old window depends on how often synchronization runs and how much eligible history it covers. Changing selection filters starts a new initial scan.
- Exact Lichess IDs are case-sensitive. An unchanged observation for the confirmed account is a duplicate. A contradictory observation or the same ID observed from a different account context enters persistent review. An exact official Lichess game URL independently saved as a source URL or original PGN Site/Link can justify automatic linking to a single compatible candidate. With that URL, an exact whole-second PGN UTC tag can be compared at its native precision to the Lichess milliseconds. Other comparisons have no timestamp tolerance. Matches based only on content or common metadata enter review. An explicit link may accept non-identity metadata differences, preserving the existing canonical game, notes, diagnostic inclusion and all source observations. Hard identity or color conflicts block links. An occupied exact provider ID allows acknowledgement by skipping.
- Deletion of a logical game records suppressions for both online providers in the same SQLite transaction. Routine sync respects suppression. Explicit Lichess re-import verifies the historical account and exact ID and can reopen an identical resolved or skipped review. Removal of suppression commits with an import, link or actionable pending review. Failure preserves suppression.

##### Local backend contract

Base path `/api/game-sources/lichess`. The app uses the same loopback and request-origin rules as Chess.com. Job timestamps and retry deadlines use Unix seconds. Checkpoints and game timestamps use UTC milliseconds.

| Method and path | Behavior |
| --- | --- |
| `GET /` | Read the confirmed account, filters, state, pending reviews and suppression count. |
| `PUT /account` | Validate `{"username":"…","confirmed":true,"filters":{…}}`. Filters may be omitted. |
| `PUT /filters` | Replace `count` (1–5,000), nullable `time_class` (ultraBullet, bullet, blitz, rapid, classical, correspondence), `rating` (rated/unrated/any), nullable ISO dates `since` and `until`, and `startup`. |
| `POST /sync` | Queue one background job and return `202`. Read state for checkpoint, record counts, errors, warnings and retry deadline. |
| `GET /reviews`, `GET /reviews/{id}` | Page through pending observations or inspect source PGN, metadata and candidates. |
| `POST /reviews/{id}` | Apply `link` with `target_game_id`, `keep_separate`, or `skip`. |
| `DELETE /games/{id}` | Delete a logical game with a Lichess source, suppress its online identities, and return `204`. |
| `GET /suppressed` | Page through suppressed identities. |
| `POST /suppressed/{external_id}/restore` | Explicitly restore a suppressed ID. Return `imported`, `linked` or `review`. |

Conflicting local operations return `409`. Invalid input returns `422`. Upstream rate limits, unavailable resources, response errors and network failures are surfaced separately. See the [schema and recovery details](DATA_MODEL.md#stage-0914-lichess-synchronization--implemented).

#### 09.1.5 — Import UI/UX

**Status** — Accepted by the user after code review, successful manual verification and [CI Quality #45](https://github.com/bperekitko/chess-forge/actions/runs/48538751873) for commit `80bfe794`.

The approved Game Sources prototype guides Settings → Game Sources. The workspace uses the shared application shell, independent provider dialogs and live synchronization status. It supports multi-file PGN previews, explicit playing-color and import decisions, provider-scoped review and suppression queues, and explicit restoration. See the [interface and acceptance checklist](UX_UI.md#stage-0915-game-sources--implemented).

- `GET /api/games/summary` is read-only. It returns the number of logical games in `total`, distinct game counts per provider in `providers`, an opaque database `revision`, and the backend's `pgn_limits` for files, bytes, games and encodings. Provider counts may overlap. The revision changes after database recovery or server restart and invalidates mounted Game Sources dialogs and previews.
- Existing provider review responses expose candidate summaries, their primary source, playing color, start time, and `can_link`. Review detail includes `can_keep_separate`, which accounts for an occupied or suppressed provider ID. Decisions still revalidate against the database at submission.
- An open review dialog reuses the provider counts from the existing synchronization status reads. A changed count refreshes that provider’s current page. Open evidence and candidate selections stay mounted for rows that remain on the page. A page that becomes empty steps back to the previous page.
- Game Sources deadlines are 10 seconds for reads and local file loading, 30 seconds for ordinary submissions, and 60 seconds for suppressed-game restoration, which can wait for provider requests. The deadline covers the HTTP response body. An uncertain write releases the dialog and offers a way to check current state. For PGN confirmation, retry sends the same preview token and decisions so the backend can return an existing receipt. Selecting a fresh preview resets decisions.

#### 09.1.6 — Acceptance & Integration

**Status** — Accepted by the user after [Quality #46](https://github.com/bperekitko/chess-forge/actions/runs/48541036778). Stage 09.1 is complete.

The [integration audit](TESTING.md#stage-0916-acceptance-and-integration) verifies Chess.com, Lichess and offline PGN import together with the released Training Foundation. The corpus stores replayable standard-chess moves and original evidence for later analysis. Diagnostic consumers must preserve unavailable values, distinguish normalized fields from provider evidence, and respect diagnostic exclusion. The stage adds write coordination for concurrent import and session mutations. The existing source contracts, selection rules and schema revision remain in effect. Engine integration requires separate authorization.

### 09.2 — Engine Foundation

- **Objective** — Make local Stockfish available through the approved UCI integration.
- **Dependencies** — 09.1 in the approved sequence, the approved stack, and decisions on supported builds, engine discovery, distribution and resource controls.
- **Proposed deliverables** — Existing-engine detection, official-source acquisition when absent, update controls in Settings, CPU and memory configuration, and engine identification and diagnostics for use by 09.3.
- **Exclusions** — Remote analysis services, game-analysis queue, scoring thresholds, and any unapproved engine version, packaging mechanism or platform support claim.
- **Proposed acceptance** — Exercise detection, configuration and UCI communication with controlled fixtures and a supported real Stockfish build. Check offline analysis of a known position, unavailable and incompatible engine states, failed acquisition/update and resource limits. Confirm basic training remains usable without an engine.

The [approved sequence](ROADMAP.md#stage-092-breakdown--approved) is 09.2.1 Engine Discovery & Installation, 09.2.2 UCI Engine Service, 09.2.3 Resource Configuration, 09.2.4 Engine UI/UX, and 09.2.5 Acceptance & Integration.

#### 09.2.1 — Engine Discovery & Installation

**Status** — Accepted after review of `f7be6025c62a6c5548ef808f415cd3c6ae9a81c0` and successful CI Quality #48. Full manual installation acceptance is deferred to 09.2.5. An abrupt process exit can leave a `.recovery-*` directory. This is accepted technical debt.

Ubuntu Linux x86-64 is the validated platform. Discovery presents the saved selection first, then managed installations, absolute PATH entries named `stockfish`, and conventional Ubuntu locations. Discovery reads paths and fingerprints without launching executables. Select an existing trusted native Linux x86-64 Stockfish executable explicitly. A missing, changed, invalid, incompatible, unavailable or unvalidated selection stays selected and carries its status. The API does not fall back to another executable automatically.

Read only the official Stockfish GitHub Releases repository for stable release metadata. Prefer the Linux x86-64 Universal asset, which dispatches internally and contains a baseline x86-64 build. For the verified legacy Ubuntu naming scheme, match AVX2, BMI2, SSE4.1/POPCNT or baseline to flags common to the visible CPUs. Prefer the portable AVX2 variant when both AVX2 and BMI2 archives are offered. The stage does not infer a CPU's performance from its model name. [Stockfish 19 assets](https://github.com/official-stockfish/Stockfish/releases/expanded_assets/sf_19), [Stockfish 19 build targets](https://github.com/official-stockfish/Stockfish/blob/sf_19/src/Makefile), [Stockfish 18 assets](https://github.com/official-stockfish/Stockfish/releases/expanded_assets/sf_18)

| Method and path | Contract |
| --- | --- |
| `GET /api/engines` | Host platform and CPU flags, selected installation and its availability, and latest in-process operation. |
| `GET /api/engines/discovery` | Ordered candidates with path, origin, status, explanation when available, and stored identity when registered. |
| `GET /api/engines/releases/latest` | Latest stable tag and version, official URLs, and the compatible asset name, size, variant, optional archive SHA-256, and `archive_verification` (`publisher_sha256` or `unavailable`). A null asset means that the release has no supported binary for the host. |
| `GET /api/engines/updates` | Latest release plus the selected managed release and a nullable update comparison. External selections with unknown release provenance have no automatic comparison. |
| `POST /api/engines/selection` | Require an absolute `path` and `confirmed: true`. Validate and select a trusted external executable. |
| `POST /api/engines/installations` | Require an official stable `tag` and `confirmed: true`. Install or update to that exact tag and activate on success. |
| `POST /api/engines/rollback` | Require a managed `installation_id` and `confirmed: true`. Revalidate that existing fingerprint and select it. This route also revalidates a restored managed selection. |
| `GET /api/engines/operations/{id}` | Return the latest operation's phase, status, timestamps, actual download bytes and known total, result installation ID, or failure code and message. |

Mutations return `202` with an operation ID. A concurrent mutation returns `409`, invalid inputs return `422`, and unavailable release metadata can return `503`. A missing or expired in-process operation ID returns `404`. Status reads and training work offline. Acquisition and validation run in the background. The process retains the latest operation until the next mutation or restart. Stage 09.2.4 uses these operations from the Engine tab in Settings.

Install under the application data directory without privilege elevation. Download with a 120-second deadline and a 128 MiB compressed limit. Check an available GitHub SHA-256 digest and retain it separately from the executable fingerprint. Release assets and managed installation status explicitly report `archive_verification`: `publisher_sha256` means the archive matched the publisher-provided digest; `unavailable` means GitHub supplied no SHA-256 digest, so only a local executable fingerprint is available. The executable fingerprint is never presented as publisher verification. External installations report `not_applicable`. ZIP/database backups and full-data exports carry installation references, selections and digests. After restore, a matching file needs a fresh explicit UCI validation before the API reports it available. Use external selection again for an external path or the stored installation ID for a managed path.

Reinstalling a managed release repairs a missing or corrupted executable in its existing version directory. The validated staged directory replaces the damaged directory only during activation; the prior directory is retained under a temporary recovery name until the SQLite selection transaction commits. If activation or persistence fails, the new directory is removed and the prior directory is restored. Other version directories and their rollback records remain untouched.

Stockfish source headers specify GPL-3.0-or-later. ChessForge acquires a copy for the user's local use from the official release on request. Managed installs retain the license, available author and readme notices, and the matching upstream source URL. The repository and backups carry no engine binaries or archives. Any future distribution that conveys binaries requires separate authorization and GPL compliance review, including applicable notices and Corresponding Source obligations. Existing project terms and the pinned python-chess dependency remain in force. [Stockfish license and sources](https://github.com/official-stockfish/Stockfish/tree/sf_19), [GPL-3.0-or-later](https://spdx.org/licenses/GPL-3.0-or-later.html)

#### 09.2.2 — UCI Engine Service

**Status** — Accepted after review of `cd95d4077fe81c483edfbfd26c38101c67a0d945` and successful CI Quality #50. Full manual engine acceptance is deferred to 09.2.5.

The localhost API runs one bounded standard chess search at a time using the explicitly selected, validated Stockfish binary. It checks compatibility and the executable fingerprint on each admission. Startup is lazy. Consecutive requests reuse the process, check readiness and send `ucinewgame` to reset search state between requests. A missing or changed executable requires user action. A failed, cancelled or timed-out search discards the process. The next request can start a fresh process for the same selected installation.

| Method and path | Contract |
| --- | --- |
| `GET /api/engines/analysis` | Lifecycle state, loaded engine identity, advertised UCI option definitions and the last structured error. States are `idle`, `starting`, `ready`, `analyzing`, `stopping` and `failed`. |
| `POST /api/engines/analysis` | Accept `fen`, optional `root_fen` and `moves`, required `limits` and optional `multipv`. Return the completed search over the same HTTP request. |
| `DELETE /api/engines/analysis` | Cancel the active search and wait for cleanup. Return `204`, or `404` if no search is active. |

The request requires a complete standard chess FEN. With history, supply the root FEN and up to 1,024 legal UCI plies. Replay must match the requested final FEN, including counters and the en passant field. Without history, repetition information before the FEN is unavailable. Send at least one of `limits.depth` (1–40), `limits.nodes` (1–10,000,000) or `limits.time_ms` (1–60,000). Multiple supplied limits are passed together as UCI stop conditions. MultiPV defaults to 1 and is capped at 8, the number of available moves (one slot for a terminal position), and the engine's declared support. Startup/readiness has an eight-second deadline. The search deadline is 65 seconds, shortened to the requested time plus five seconds when supplied.

Results include the installation and executable SHA-256, effective UCI configuration from the engine's declared defaults and applied options, requested search limits, MultiPV and measured wall duration for the search. Each line contains its index, UCI principal variation, depth, selective depth, nodes, NPS and reported engine time in seconds. Use `centipawns` for centipawn scores and `mate` for signed UCI mate distance in moves. Both use White's perspective. Positive values favor White. A mate distance of zero uses `mate_winner` to identify the winner. `score_bound` reports a lower or upper bound from White's perspective when the engine reports one. Unavailable optional fields are null. The response includes only lines with a centipawn or mate score, including scored terminal positions without a principal variation. A search can return fewer than the requested number of scored lines.

Invalid requests and unsupported MultiPV return `422`. Analysis conflicts with active analysis, selection, rollback or installation and returns `409`. A cancelled request returns `409` with code `cancelled`. Readiness or search deadlines return `504` and unavailable engines return `503`. A search with no scored lines returns `503` with code `no_evaluation`. Operational failures include a code and message under `detail`. While restore waits for admitted requests, the API still accepts analysis cancellation and waits for its cleanup as part of the drain. Once the drain finishes, restore holds exclusive access, shuts the engine down, replaces SQLite and requires revalidation of the restored reference. Ordinary backup and training calls can run alongside analysis. Search results and diagnostics are in memory. Stage 09.2.3 supplies Threads and Hash through the shared resource preferences and returns their resolution with each analysis. Other advertised options remain read-only.

#### 09.2.3 — Resource Configuration

**Status** — Accepted after review of `586e9555d3c1f40bdd4bd59f899ad88f9ce4cc36` and [Quality #53](https://github.com/bperekitko/chess-forge/actions/runs/48763685224). Numerical recommendation thresholds remain **Proposed**. Full manual engine acceptance is deferred to 09.2.5.

| Profile | Share of effective CPU threads | Requested Hash |
| --- | ---: | ---: |
| Eco | 25% | 128 MiB |
| Balanced | 50% | 256 MiB |
| Performance | 75% | 512 MiB |
| Maximum | 100% | 1024 MiB |
| Custom | Explicit thread count | Explicit MiB |

Balanced is the default until the user saves a profile. Preset threads are rounded down with a minimum of one. Effective CPU capacity uses the intersection of available affinity and cpuset IDs, bounded by the lowest applicable cgroup quota. The thread ceiling is the whole part of that capacity with a minimum of one for a positive fractional quota. Hardware diagnostics report host and effective RAM separately. The effective limits use the lowest known total limit and available headroom across the host and applicable cgroup ancestors.

The resource guard reserves 128 MiB for other workloads plus an allowance of 256 MiB and 48 MiB per engine thread for Stockfish overhead. Available memory can lower the effective thread ceiling. The Hash safety ceiling is the smallest of one quarter of effective total RAM, half of effective available RAM, and the headroom after these reserves, floored to whole MiB. Threads and Hash must also fit the engine's advertised spin ranges. Presets can be adjusted within the safe intersection and report the adjustments under the selected profile. Custom values are exact and unsafe values return structured code `unsafe_custom`. When availability or bounded UCI options cannot be verified, analysis returns a structured error. Resource resolution is repeated before each search. python-chess sends Threads and Hash and waits for Stockfish's readiness acknowledgement. UCI has no independent option readback.

All routes below are under `/api/engines`. They use the existing loopback Host and same-origin mutation checks.

| Method and path | Contract |
| --- | --- |
| `GET /hardware` | CPU identity, physical and logical counts, affinity and effective threads, capacity, host and effective RAM, sampled host CPU and RAM utilization, CPU temperature and hardware fingerprint. Missing measurements are null. |
| `GET /resources` | Return `requested` settings, `saved_custom`, and `resolved` settings when the service has the current engine options. A null `resolved` can indicate pending validation or an `error` when option and hardware limits fail. |
| `PUT /resources` | Require an explicit lowercase `profile` and `confirmed: true`. For `custom`, also require integer `threads` (1–1024) and `hash_mib` (1–1,048,576), subject to safe limits. Custom needs a validated binary to check its options. Presets can be selected with no available binary, pending validation at search time. Preset selection preserves the last saved custom values. |
| `POST /benchmarks` | Require `confirmed: true` to run all four presets, including Maximum. Return `202` with the job UUID and progress. |
| `GET /benchmarks/active` | Return the current or most recent in-memory job, its profile, completed and total searches, cooldown state, current thermal status and structured error if present. Return `404` if no job has been started since startup or restore. |
| `DELETE /benchmarks/active` | Cancel and wait for cleanup, then return `204`. Return `404` when idle and `409` while the finished result commits. Cancellation remains available while restore drains admitted work. |
| `GET /benchmarks` | List completed records newest first, with optional `limit` (1–50, default 20) and nonnegative `offset` (default 0). |
| `GET /benchmarks/{id}` | Return one completed record, stale reasons, the selected profile and the currently applicable recommendation. Return `404` for an unknown result. |

Analysis returns `resources` with the profile, numeric requested and effective values, the Hash safety ceiling and adjustment names. Conflicting engine mutations, benchmark starts, settings changes and analysis calls return `409`. Operational errors use a code and message under `detail`. The usual API restore gate rejects new database work while draining and holds exclusive access for SQLite replacement. Training remains available during a benchmark. Benchmarks start only through the confirmed endpoint.

Benchmark methodology v2 runs four counterbalanced rounds. Profile order is Eco/Balanced/Maximum/Performance, Balanced/Performance/Eco/Maximum, Performance/Maximum/Balanced/Eco, then Maximum/Eco/Performance/Balanced. Each profile occupies each slot once and each ordered pair of distinct profiles appears once as adjacent blocks within rounds. Each block starts a dedicated Stockfish process, warms up each of three fixed positions, then measures each position once at depth 16 and MultiPV 1. Every search starts a fresh UCI game context. Between blocks the engine is closed and the benchmark waits at least one second, extending the cooldown to at most five seconds while a thermal warning is present. The complete workload has 96 searches and one overall 300-second deadline, alongside the existing readiness and search deadlines. The benchmark fails if Stockfish reports a different depth.

Report medians for elapsed time, NPS, nodes, achieved depth, CPU use and available RAM. Peak RSS is the highest observed engine process high-water mark. CPU use is the difference in engine CPU time divided by effective CPU capacity and analysis wall duration. The benchmark records its profile order, parameters, UTC Unix-second measurement date, engine executable and hardware fingerprints, and effective resource allocations. Hardware fingerprints cover CPU model and architecture, topology, effective affinity and CPU capacity, and physical and effective RAM totals. A changed or unverifiable engine, hardware fingerprint, methodology or recommendation policy makes the history entry stale. A drop in available memory can suppress the active recommendation independently of staleness.

The benchmark samples recognized CPU sensors immediately before and after each search and targets 100 ms between samples while a search is pending, including warm-ups and process initialization. Samples are compared with limits from the same sensor. When Linux exposes a plausible critical trip (50–125 °C), the application stops 2 °C below that trip and warns another 8 °C earlier. A valid lower operating or hot threshold can bring the warning forward. Where a usable temperature has no credible matching critical trip, the application uses 80 °C for warning and 90 °C for stopping. These fallback values are conservative workload controls. The hardware-specific protection limit remains the value reported by the driver or firmware. An AMD control reading without a matching critical limit is skipped because it can have a model-dependent offset. The API reports the triggering sensor, reading, threshold source and warning and stop temperatures. A warning allows the benchmark to continue. A critical observation stops the run, reaps the process, reports `thermal_critical`, and leaves the saved profile and existing history intact. [Linux coretemp driver](https://docs.kernel.org/hwmon/coretemp.html), [Linux k10temp driver](https://docs.kernel.org/hwmon/k10temp.html), [Linux thermal sysfs interface](https://docs.kernel.org/driver-api/thermal/sysfs-api.html)

Sensors and trip points can be absent, unreadable, delayed or coarse. Polling can miss brief peaks and cooldown limits carryover without guaranteeing equal starting temperatures. With no usable readings, the temperature and thermal classification of the completed profile are null and elapsed-time comparisons carry no thermal assurance. Intermittent total loss of thermal readings for a profile makes it ineligible for recommendation. Operating-system thermal protection remains independent of the benchmark.

**Proposed** recommendation policy v2 prioritizes median elapsed time at equal depth. NPS is supporting evidence and may be lower or absent in a faster eligible profile. A profile needs usable elapsed time, CPU use and peak RSS and must fit the current resource budget. An observed thermal warning or median relative timing variation above 20% makes a profile ineligible. Relative variation is the median across positions of the median absolute deviation of repeated durations divided by their median. Start with the lowest-resource eligible profile. Upgrade only for an elapsed-time reduction greater than 5%, or 15% if CPU use increases by more than 20 percentage points, RSS by more than 256 MiB or observed temperature by more than 8 °C. In both cases the gain must also exceed the sum of the two measured relative variations. These thresholds guide comparisons and leave permanent defaults **TBD**. The report includes measured differences, per-profile exclusions, and an explicit null recommendation if no profile qualifies. The recommendation remains separate from the user's saved selection.

See [manual verification and Ubuntu measurements](TESTING.md#stage-0923-resource-configuration).

#### 09.2.4 — Engine UI/UX

**Status** — Accepted after review of `bdee09ddcc21917806c95f8f74ec60044775e0a5` and successful CI Quality #55.

The Engine tab lives in Settings at `/settings?tab=engine` and uses the existing shared sidebar. The approved visual reference is `../chess-forge-mockups/EnginePrototype.html`. The workspace applies the API contracts above. The other Settings sections keep their order and controls, with Engine between Game Sources and Backup & Recovery. The query string preserves the selected tab in browser history and direct links.

The Chess Engine card displays the saved installation and its availability, local executable SHA-256 and separate publisher archive verification. Discovery reads local paths. Selection, revalidation, repair, rollback and installation require confirmation. Checking for a release or update fetches official metadata on request. Installation progress follows the backend operation. Training remains accessible if the engine or release service is unavailable.

System Hardware uses real sampled host and effective figures. An unavailable measurement is labeled explicitly. The panel loads a sample when opened and offers Refresh. The profile form keeps requested drafts separate from saved and effective values. Confirming a draft sends the requested profile to the backend for validation. Applying a recommendation begins with a draft.

Benchmark progress reports real searches, cooldown, thermal threshold source, warnings and critical stops. Cancellation awaits process cleanup. Results rank elapsed time at equal depth and show supporting measurements and timing variability. History shows methodology, measurement date, engine identity and stale reasons. Selecting a benchmark opens that result by ID independently of the history page. The selected measurements stay visible if the result cannot be refreshed. **View latest benchmark** returns to the latest result. A recommendation becomes actionable only after its current applicability is verified. Loading or failed reads for the result or its relevant history page leave measurements available for reference and suspend the recommendation. Benchmark and UCI progress polling stops when Settings or the document is hidden. Advanced diagnostics are collapsible and offer an on-demand bounded standard position search at depth 6, MultiPV 1 and a 3-second UCI time limit. See [verification](TESTING.md#stage-0924-engine-uiux).

#### 09.2.5 — Engine Acceptance & Integration

**Status** — Fully accepted by the user, including manual acceptance of `f386d5ed712535b631ab8b8fbe740becacfc6dc4` after successful [CI Quality #58](https://github.com/bperekitko/chess-forge/actions/runs/48792585593).

The acceptance pass used official Stockfish 19 and 18 archives, real bounded UCI searches and the complete versioned benchmark. It verified managed installation, archive digest verification, executable fingerprinting, explicit external selection, update detection, rollback, repair, all five resource profiles, a four-CPU-affinity restore, backup/export and explicit post-restore engine revalidation. A controlled 15-minute Balanced analysis run completed without hitting the hardware-specific application stop threshold. During analysis and benchmark, training, local reads and backup operations remained available; conflicting resource changes were rejected. A startup recovery reconciliation now resolves recognized `.recovery-*` directories against stored managed-engine fingerprints without executing files or changing the database schema. Ambiguous directories and directories containing unknown files are preserved and logged rather than deleted.

See the [Stage 09.2.5 acceptance report](ENGINE_FOUNDATION_ACCEPTANCE.md) for requirement traceability, methods, actual measurements, completed and outstanding checks, limitations and the readiness assessment for Stage 09.3.

### 09.3 — Analysis Pipeline

**Approved** — [Seven-stage breakdown](ROADMAP.md#stage-093-breakdown--approved). Stage 09.3.1 was accepted after review of `68347acffd713e7e20b4e94c569b9105dfbb19d0` and successful [CI Quality #60](https://github.com/bperekitko/chess-forge/actions/runs/48827032205). [Policy v1](ANALYSIS_SPECIFICATION.md) is accepted as an experimental baseline. Stage 09.3.2 was accepted at `7fb2f00` after CI Quality #62 passed.

- **Objective** — Produce recoverable, versioned move and position analysis that downstream stages can interpret and reproduce.
- **Dependencies** — 09.1 corpus and move/clock provenance, 09.2 engine interface, and approved analytical and job-state rules.
- **Proposed deliverables** — Persistent background queue with pause/resume, equivalent-setting reuse and explicit reanalysis. Run standard analysis, identify critical positions, verify with deeper MultiPV and retain validated results. Track engine version and parameters, player perspective, before/after scores, best move/PV, selected MultiPV, centipawn loss, WDL, move classification, phase and available clock-derived time. WDL remains an engine-model estimate.
- **Exclusions** — Game Explorer UI, aggregate diagnostic formulas, weakness ranking, and adopting candidate profile depths as validated defaults.
- **Proposed acceptance** — Fixtures verify both playing colors, mate handling, WDL and missing values, restart and pause/resume behavior, and reuse versus explicit reanalysis. Failed, partial and incompatible runs have explicit states and cannot appear as completed comparable evidence. Background work leaves training usable.

#### 09.3.2 — Analysis Data Foundation

Revision `0015_analysis_data` adds independent runs, position searches, ranked lines, move evidence and versioned critical flags. The internal repository validates legal history, reference ownership, exact and partial scores, and terminal outcomes. It stores caller-supplied classification and verification decisions. Historical results preserve engine fingerprints independently of Engine Settings. Game deletion cascades to analysis. Diagnostic exclusion leaves evidence available. Review revision `0016_analysis_verification` separates processing completion from analytical coverage and records both inputs to same-root verification. The repository checks complete MultiPV and compatible adjacent searches. See the [schema and repository contract](DATA_MODEL.md#stage-0932-analysis-data-foundation--implemented).

#### 09.3.3 — Analysis Job Queue

The protected local API lists jobs with `GET /api/analysis/jobs` (`after` sequence and `limit`), accepts individual requests with `POST /api/analysis/jobs` and atomic batches at `POST /api/analysis/jobs/batch`. Requests supply game ID, engine identity, effective configuration, search limits, policy versions and optional priority. `PATCH /api/analysis/jobs/{run_id}` takes an `action` of `pause`, `resume`, `cancel`, `retry`, `priority` or `reanalyze`. A priority change also requires `priority`. `GET /api/analysis/jobs/{run_id}` returns an individual job or 404 when it does not exist. Job responses carry status, committed steps, checkpoint and run coverage. `GET /api/analysis/jobs/status` returns the persistent global pause flag and counts for all six job states, independent of list pagination. `PATCH /api/analysis/jobs/status` accepts `{"paused": true}` for global pause and `{"paused": false}` for global resume. Individually resumed jobs can return to queued while global pause is active. See the [storage and recovery contract](DATA_MODEL.md#stage-0933-analysis-job-queue--implemented).

#### 09.3.4 — Standard Game Analysis

`POST /api/analysis/jobs/standard` takes `game_id` and optional `priority`. It snapshots the selected Stockfish binary, effective resource options and experimental policy v1. Restore admission covers preparation and insertion. A restore entering its drain during preparation rejects the insert. The insert checks that the original game history is still current, and preparation rechecks the selected engine. Admission returns 409 if the engine is busy or unavailable. The persistent worker analyzes the full legal history for both players at depth 18, MultiPV 1 and at most five seconds of search per position. It sends `ucinewgame` before each search on a reused process and yields engine ownership between positions. A new search or job resume checks the frozen identity and options. Exact automatic terminal positions are recorded directly.

The existing job and evidence APIs report processing, eligible coverage and reasons for unresolved comparisons. Preliminary labels use eligible native WDL or exact terminal outcomes. Uncorroborated alternatives in the smallest band and mate transitions keep a pending verification status with no preliminary label. Ineligible adjacent evidence and moves after an automatic terminal position carry a finalized unresolved status with a reason. Clock derivation is restricted to matched Lichess Swiss NDJSON centisecond readings under a known single-stage increment control. Both readings must follow the opening clock startup, and the final move is excluded because increment may be suppressed. The derived value measures lag-compensated clock debit. Original source, time control, PGN annotations and raw observations remain available through the game. [Lichess export schema](https://raw.githubusercontent.com/lichess-org/api/master/doc/specs/schemas/GameJson.yaml), [Lichess game rules](https://github.com/lichess-org/lila/blob/master/modules/core/src/main/game/Game.scala), [Lichess clock step](https://github.com/lichess-org/scalachess/blob/master/core/src/main/scala/Clock.scala)

Chess.com source PGN clock annotations are preserved as observations. The importer can also preserve an explicit elapsed-time annotation when provided. Standard analysis leaves derived thinking time unavailable for Chess.com because the source data used here do not establish, per ply, increment credit, clock start and stop behavior, or the absence of adjustments and lag effects. A time-control header and successive clock readings alone are insufficient. The same conservative rule applies to other sources outside the validated Lichess Swiss case.

#### 09.3.5 — Critical Position Analysis

New requests to the standard endpoint continue into critical verification after the standard phase. Job details expose the critical checkpoint. Run evidence includes the initial candidate signals, linked same-root searches, alternative coverage and decisions with reasons for exclusions or unresolved outcomes. Earlier runs and standard-only jobs retain their original scope. See the [policy and budget](ANALYSIS_SPECIFICATION.md#critical-candidates-and-verification).

#### 09.3.6.3 — Evidence Reuse

The standard endpoint accepts optional `fresh: true` to bypass reuse. A standard request may follow a finalized job with the same settings. Equivalent active jobs still conflict. The existing `reanalyze` action always requests a fresh run, and retry preserves a failed job's fresh setting.

Job responses include `fresh` and `reuse` metrics for committed observations. `hits` equals `avoided_searches`, and `misses` counts lookups that used the ordinary search path. `avoided_search_ms` sums original measured durations. Subtracting `lookup_ms` gives `net_search_ms`, the net search-time estimate independent of queue and persistence overhead. Complete-game wall-clock measurements appear in the [reuse report](ANALYSIS_REUSE_REPORT.md).

#### 09.3.6.4 — ETA and Performance Integration

Job reads expose `progress.standard` in positions and `progress.critical` in resolved candidates. The critical total becomes available when candidate selection is committed. `performance` records per-phase engine search, reuse lookup, database processing, other processing and cooling, plus cumulative queue waiting. Interrupted steps retain separate measurements when the worker can drain them.

Job and queue status reads expose `eta.active` and `eta.elapsed` as relative ranges with integer millisecond bounds. A null range means the estimate is unknown. A job's elapsed range includes runnable jobs ahead of it in priority and sequence order at the next checkpoint. Individually paused jobs are outside the runnable queue. Paused jobs and a globally paused queue expose no elapsed ETA. Queue changes, interruptions, external engine reservations and future thermal conditions can change these forecasts.

#### 09.3.7 — Acceptance and Integration

The pipeline audit exercised import, the persistent worker, analytical integrity, recovery, reuse, thermal behavior, restore and queue forecasts. Game and run evidence reads provide stable UUID references for Game Explorer. See the [audit and backend contract](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-explorer-backend-contract).

### 09.4 — Game Explorer

- **Objective** — Let users find their games and inspect move-level evidence within Analysis.
- **Dependencies** — 09.1 local corpus and filters, 09.3 versioned results and job status, and approved Analysis mockups and interaction design.
- **Proposed deliverables** — Analysis Overview and Games views with imported/analyzed counts, queue progress and engine profile, filters for time control, rating, color, period, result and source, and per-game diagnostic exclusion. Provide a keyboard-accessible board and move list, analysis details, and stable references used by downstream evidence links.
- **Exclusions** — A practice or puzzle-solving board, other new primary workspaces, and redesign of existing training workspaces.
- **Proposed acceptance** — Users can filter games, replay moves, switch between relevant analysis states, and return from a shared evidence reference to the correct game and position. Verify empty, imported-only, queued, failed, and analyzed states as well as offline browsing, keyboard operation and responsive layouts.

#### 09.4.2 — Analysis Overview

**Approved** by the user. The Overview is available at `/analysis`. It displays the latest five imported games and supports initial analysis from that preview. The queue presents committed progress, estimate ranges and existing pause reasons. Engine Settings remain the entry point for installation and resource changes. The engine's thermal information comes from benchmark status when available and from persisted job pause reasons. See the [read and mutation contracts](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-explorer-backend-contract).

#### 09.4.3 — Game Library

**Approved** by the user. The Games view at `/analysis/games` provides server-side filtering, sorting and pagination, atomic standard analysis admission for selected games, and per-game diagnostic inclusion. The shared corpus coverage rule preserves the strongest historical evidence independently of active jobs. See the [Game Explorer backend contract](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-explorer-backend-contract).

#### 09.4.4 — Game Viewer

**Approved** by the user subject to the 09.4.5 refinements. Open a game from Games or Analysis Overview to replay the recorded main line, navigate significant errors and compare positions within a selected run. The viewer uses bundled Chessnut pieces and the read-only local replay endpoint. See [routing and evaluation](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-viewer-routing-and-evaluation).

#### 09.4.5 — Evidence Inspector & Viewer Refinement

**Approved** and functionally accepted by the user. The Viewer inspects saved games and evidence. Live analysis, variation editing, free play, speculative explanations and new analytical methodology are outside this stage. See the [viewer contract](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-viewer-routing-and-evaluation).

#### 09.4.6 — Game Explorer Simplification & Final Integration

**Approved** direction. ChessForge prioritizes aggregated error analysis, weakness detection and individual training recommendations. The Viewer supports this workflow through a concise review of the player's saved errors and access to the underlying evidence. Accepted by the user after successful [Quality #88](https://github.com/bperekitko/chess-forge/actions/runs/49606457572). See the [viewer contract](ANALYSIS_INTEGRATION_ACCEPTANCE.md#game-viewer-routing-and-evaluation).

### 09.5 — Performance & Time Analytics

See the [approved delivery sequence](ROADMAP.md#stage-095-breakdown--approved-sequence) and the [approved metric definitions and validation limits](PERFORMANCE_SPECIFICATION.md).

- **Objective** — Explain competitive performance, move quality and clock use with comparable cohorts and traceable evidence.
- **Dependencies** — 09.1 metadata and eligibility, 09.3 analysis and clocks, 09.4 evidence navigation, and approved metric definitions and grouping rules.
- **Proposed deliverables** — Performance views covering centipawn loss, WDL changes, major errors, opening snapshots/errors, middlegame/endgame quality, conversion, defensive recovery, opponent-relative results and trends. Include move, phase and critical-position time, time pressure, rapid/prolonged decisions, time-quality relationships and forfeits. Visualize move-by-move clocks with significant errors marked.
- **Exclusions** — Mixing incompatible cohorts, treating final game result as move quality, and causal or psychological diagnoses based on clock or evaluation alone.
- **Proposed acceptance** — Known-game fixtures reproduce the agreed numerators, denominators and moves. Compare compatible time controls and settings, distinguish online and over-the-board games, classify phases using position/material features, and apply the approved archive clock and position complexity gates. Increment and provider extensions require further validation. Missing or unreliable clocks are excluded from affected calculations. Show samples and limitations, with drill-down from trends to supporting games and positions.

### 09.6 — Weakness Detection

See the [approved delivery sequence](ROADMAP.md#stage-096-breakdown--approved-sequence) and the [Weakness Detection methodology](WEAKNESS_SPECIFICATION.md).

- **Objective** — Turn traceable observations and recurring patterns into testable training hypotheses, validated training needs and user-approved priorities.
- **Dependencies** — 09.3 verified analysis, 09.4 evidence drill-down, 09.5 metrics and samples, and approved weakness, confidence and verification rules.
- **Proposed deliverables** — Follow the [09.6.3b–e sequence](ROADMAP.md#stage-0963-proposed-implementation-sequence) for evidence, persistence, validation and intervention review, and priority proposals. 09.6.4 covers interactive HTML mockups. 09.6.5 implements the dashboard after separate mockup approval.
- **Exclusions** — Inferring specific cognitive causes from engine values, automatic changes to active priorities, mastery, XP or training plans, and detailed scheduling, which is deferred to v0.3.
- **Proposed acceptance** — Fixtures cover recurring and isolated errors, contradictory evidence, excluded games and insufficient samples. Equivalent eligible evidence yields reproducible findings under the approved rules. Users can inspect evidence, distinguish diagnostic validation from intervention effectiveness and approve up to three active priorities.

### 09.7 — Training Position Extraction

- **Objective** — Surface reliable positions from the user's own games for inspection and diagnostic export.
- **Dependencies** — 09.3 deeper analysis/MultiPV and provenance, 09.4 evidence display, 09.6 weakness links, and approved verification, equivalence and ambiguity rules.
- **Proposed deliverables** — Evidence-linked extraction in approved exercise categories. Preserve original position FEN, source game and move, verified variations/evaluations and available clock data. Inspect equivalent solutions and track when human verification is required for a strategic explanation. Prioritize weakness-related evidence where supported.
- **Exclusions** — Personal Puzzle Bank, interactive exercise solving, practice attempts, scoring, spaced repetition and automatic assignment. The dedicated practice authoring and editing workflow is outside this release.
- **Proposed acceptance** — Fixtures verify legal positions and variations, more than one equivalent correct line where supported, rejection of ambiguous automatic tactics, and an explicit human-review state where strategic explanations cannot be validated. Each verified extraction opens the source evidence and is available to 09.8. Unverified candidates never appear as verified positions.

### 09.8 — Diagnostic Reports

- **Objective** — Produce reproducible, shareable reports whose findings can be traced to methods, samples and source evidence.
- **Dependencies** — 09.4 evidence navigation, 09.5 metrics, 09.6 verified recommendations, 09.7 extracted positions and approved report and interchange contracts.
- **Proposed deliverables** — Reports area for Initial Audit, Monthly Review, Campaign Review, Tournament Review and Custom Report. Include methodology, cohort and sample size, engine version/settings, limitations, historical comparisons, evidence and recommendation review. Export Markdown for optional ChatGPT sharing, JSON for structured analytical data, CSV for statistics, and PGN for games or verified positions with variations.
- **Exclusions** — Automatic external sharing, direct AI API integration, automatic scheduling, and replacement of full-data backups or the existing JSON plan import contract.
- **Proposed acceptance** — Generate a report offline from a known corpus and trace exported findings to source evidence. Check each format against its agreed contract, identify incompatible historical comparisons, handle sparse data and optional campaigns, and retain initial user review of recommendations.

### 09.9 — Stabilization & Release

- **Objective** — Verify the complete v0.2.0 workflow and protect existing installations before release.
- **Dependencies** — Delivered and reviewed 09.1–09.8, agreed platform/distribution and compatibility policies, and release authorization.
- **Proposed deliverables** — Migration, offline, engine, import, restore, accessibility and performance verification, accepted UI review, operational documentation, known limitations, and v0.2.0 release preparation.
- **Exclusions** — Personal Practice or subsequent scope, unsupported platform claims and destructive testing on the user's actual data.
- **Proposed acceptance** — Standard quality gates and relevant engine, unit, integration, component, browser and regression tests pass. Use controlled service fixtures and separate explicit public API checks. Verify upgrade and recovery with disposable v0.1.0 and v0.2.0 data, including games/evidence and previously existing plans, history and interrupted sessions. Verify offline use and that analysis does not block training under agreed resource budgets. Record verification and obtain user acceptance under the [Definition of Done](TESTING.md#testing--quality-assurance--approved).

#### Game Explorer follow-ups for 09.9

- Run release-platform offline, touch and assistive-technology checks. Stage 09.4.6 covers local Chromium with external requests blocked and measures responsive layouts at representative widths.
- Recheck Overview and coverage-filter responsiveness against larger local collections and agreed release budgets. Existing corpus measurements are in [Testing](TESTING.md#stage-0943-game-library). Broad reads continue to evaluate matching historical evidence.

## Decisions for approval

| Area and stage | Status | Decision |
| --- | --- | --- |
| Source and account setup (09.1) | **TBD** | Design the account confirmation and PGN player-selection interactions, import summaries and retrieval beyond the approved configurable initial default. |
| Synchronization and game identity (09.1) | **TBD** | Decide pagination, caching, rate limits, cursors, retries, handling of incomplete or malformed records, and how the importers apply the proposed identity and conflict policies. |
| Game storage and data ownership (09.1–09.9) | **TBD** | Decide retention and re-import behavior after intentional deletion, effects of corrections and exclusions on derived results, and any future changes to the archive size limit. |
| Engine integration and distribution (09.2, 09.9) | **TBD** | Exact pinned dependencies and compatible Stockfish versions/builds, discovery and acquisition/update verification, trust and licensing requirements, supported platforms, installation method, and resource defaults/limits. |
| Engine profile depths (09.3) | **Proposed** | Quick 14, Standard 18 and Deep 24 are candidates from the approved design document's proposal. Benchmark reliability and resource use before selecting defaults. The separate diagnostic CLI's settings and thresholds do not establish production defaults. |
| Analysis and job semantics (09.3) | **TBD** | Critical positions, move classifications, WDL/centipawn handling at decision boundaries, mate transitions, comparable and equivalent analysis settings, engine fingerprints, queue and result versioning, cancellation, resumable checkpoints and retry/reanalysis policies. |
| Analysis UX (09.2, 09.4–09.8) | **TBD** | Approve navigation placement, board orientation and controls, accessible move and chart alternatives, narrow layouts, focus and status behavior, evidence links, and mockups. Decide where to show engine, sync and report states and how user verification is presented. |
| Performance and time methods (09.5) | **Approved / TBD** | [Methodology accepted](PERFORMANCE_SPECIFICATION.md#methodology-acceptance). Clock extensions, additional provider/profile tolerances and bridges require validation. |
| Weakness priority and review (09.6) | **Approved / Proposed / TBD** | See the [Weakness Detection methodology](WEAKNESS_SPECIFICATION.md) for approved priority bands and verification principles, proposed operating rules, and open review lifecycle decisions. |
| Extraction verification and handoff (09.7) | **TBD** | Define acceptable quality and line equivalence, ambiguity rules, human verification for strategic candidates, prioritization, duplicate positions, durable evidence references, and the format of a future handoff to Personal Practice. |
| Reports and evidence lifecycle (09.8) | **TBD** | Period and cohort defaults, snapshots versus regeneration, stale evidence after exclusions or reanalysis, comparisons, schema/format versions, and which identifiers and PGN details appear in user-shared exports. Four export formats are approved. |
| Release validation (09.9) | **TBD** | Acceptance fixtures and manual checks, target platform matrix, performance and storage budgets, long-running job and backup behavior under load, and upgrade/restore support policy. |

Approve the stage-relevant decisions and acceptance criteria before implementation. Record significant decisions in the [decision register](DECISIONS.md). Preserve explicit missing evidence throughout and leave proposed values unselected until validated and approved.
