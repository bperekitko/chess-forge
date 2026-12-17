# Chess.com clock validation — 09.5.1.2b

## Status and scope

The audit compared Chess.com monthly-archive PGNs with canonical move records in a disposable SQLite snapshot. The match was exact for all 14,461 plies in 207 imported games from one profile. Under the conservative **Proposed** rules below, 6,699 of 7,205 local-player decisions at 10+0 passed retrospective eligibility. One 15+10 game supplied 26 local-player increment candidates. The experiment measures **recorded clock debit**. The archive 10+0 eligibility gate was subsequently **Approved** in [09.5.1.3](PERFORMANCE_SPECIFICATION.md#archived-chesscom-rapid-100--approved). Live validation remains **TBD**.

The analysis queue continued independently. The snapshot copied committed database state through SQLite's backup API using a read-only source connection. The audit queried game, source and move tables in the copy. No new engine searches, live database writes or production clock logic were needed.

## Documented facts and limits

| Topic | What the provider documents |
| --- | --- |
| Live controls | The base allocation is set per player and the increment is added after a move. A control without a second number has zero increment. [Time controls](https://support.chess.com/en/articles/8584509-how-do-time-controls-work-on-chess-com) |
| Public exports | PubAPI exposes public game records via a read-only REST interface. Chess.com offers monthly PGN exports and allows players to include clock annotations when downloading PGNs. The official references describe the export and visible timestamps. They leave the exact sampling point, fractional serialization, rounding and correction event history of `%clk` unspecified. [PubAPI](https://support.chess.com/en/articles/9650547-what-is-the-pubapi-and-how-do-i-use-it), [API reference](https://www.chess.com/news/view/published-data-api), [PGN downloads](https://support.chess.com/en/articles/8705305-how-do-i-get-a-pgn-of-my-game), [Timestamps](https://support.chess.com/en/articles/8646920-how-do-i-turn-on-or-off-timestamps) |
| First move | A separate first-move abandonment timer applies. In regular Rapid the documented limit is 60 seconds. It gives no guarantee that the starting display and the recorded first debit share an origin. [Abandonment](https://support.chess.com/en/articles/8593801-how-does-game-abandonment-work) |
| Lag and clock corrections | Chess.com dynamically adjusts displayed clocks and limits lag forgiveness by time class. Unforgiven lag can consume clock time. The help article gives a Rapid allowance of 500 ms per move plus a 1,000 ms bank per two moves. The archive fields examined carry no per-move ledger for these adjustments. [Lag forgiveness](https://support.chess.com/en/articles/8615369-what-is-lag-forgiveness-why-did-the-clocks-suddenly-change) |
| Premoves | Chess.com documents a 100 ms charge for a successful premove, a low-clock restriction and timing tracked in milliseconds. Display resolution is a tenth of a second. Neither of those resolutions establishes the archive rounding rule. A 100 ms debit has multiple possible causes. [Premoves](https://support.chess.com/en/articles/8562432-what-are-pre-moves-and-how-do-they-work) |
| Time forfeits | Provider result codes distinguish timeout, abandonment and timeout with insufficient mating material. An unreceived move can be absent while the clock runs out. Timeout with insufficient material can produce a draw. Use result codes and the valid game result when classifying a forfeit. [Result codes](https://www.chess.com/news/view/published-data-api#pubapi-endpoint-rescodes), [Abandonment](https://support.chess.com/en/articles/8593801-how-does-game-abandonment-work), [Timeout draws](https://support.chess.com/en/articles/8557986-my-opponent-ran-out-of-time-why-was-it-a-draw) |

## Reproduction and import agreement

Run from the repository root with its pinned Python dependencies. Use a private directory. The diagnostic script supports separate snapshot, manifest and summary commands. The manifest contains game/source IDs, controls, outcomes, per-ply raw values, precision, canonical values and exclusion flags. Keep the snapshot and outputs local.

```bash
umask 077
work=$(mktemp -d)
audit=tools.diagnostics.chess_com_clock_validation
.venv/bin/python -m "$audit" snapshot "$LIVE_DB" "$work/snapshot.sqlite3"
.venv/bin/python -m "$audit" freeze "$work/snapshot.sqlite3" "$work/manifest.json"
.venv/bin/python -m "$audit" summarize "$work/manifest.json" "$work/summary.json"
.venv/bin/python -m pytest -q tests/test_chess_com_clock_validation.py
```

The evaluated snapshot and manifest are in `/tmp/chess-forge-clock-9512b/`. Snapshot SHA-256 `1ec564f9ae6adcf378cc01a054c721535181075680dd2b4928a840d34df04d65`. Manifest SHA-256 `2740f92f7e103a0d2e752a4f1d43cdd42fdfaecf7fe89483441c02138fdd68f6`. The 207 Chess.com source records linked to 207 distinct games, all with standard starts and rated Rapid controls. The audit grouped by canonical game. The primary Chess.com source takes precedence if several links exist. A new snapshot can contain different games.

The current [PGN importer](../backend/modules/games/pgn.py) reads main-line `%clk` and `%emt` separately and stores integer milliseconds. It leaves absent or conflicting tags unknown. The [Chess.com importer](../backend/modules/games/chess_com/game.py) keeps the original PGN and provider payload. A bare `600` supplies the base and leaves canonical increment null. This audit interprets it as 0 only when the raw provider control, PGN header, canonical control and initial clock agree. The current [analysis gate](../backend/modules/analysis/standard.py) keeps Chess.com clock derivation unavailable.

The diagnostic replays the original PGN independently using the pinned chess library and parses clock annotations from main-line comments. It checks UCI sequence alignment and compares exact per-ply milliseconds. The original PGN exactly matched the provider payload copy in 207/207 games. Every game and every numeric clock matched the canonical record. There were zero gaps, mismatches, malformed tags or canonical elapsed values in these games. This verifies import fidelity to the retained payload. The PGN, stored payload and canonical record share a source and provide no independent timing reference.

Of 14,461 tags, 13,045 had one fractional digit and 1,416 had none. All fit a 100 ms grid. The mixed formatting is consistent with omitted trailing zeros. It does not establish that whole-second tokens always use the same quantization across exporters or which rounding rule is applied. No server millisecond telemetry was available.

## Recorded clock debit

The sequence supports interpreting the `%clk` attached to each move as the mover's remaining clock after that move. Under this interpretation the two same-side series decrease in 10+0. In 15+10, 20 of 53 same-side transitions increase, with all increases bounded by the advertised increment. Reading alternating plies as one clock would conflate the two players. The compatible recurrence is:

```text
recorded_clock_debit = previous_same_player_post_move_clock
                      + earned_increment - current_post_move_clock
```

- **Zero increment.** All 13,994 available 10+0 pairs had positive nominal debits, including final transitions and transitions in abandoned games. There were 104 debits of 100 ms. These are compatible with the documented premove charge, ordinary quick play and export quantization. No premove attribution is available from the snapshot.
- **Fischer increment.** All 53 apparent 15+10 pairs were positive under the 10-second credit assumption. The 20 increases would yield negative debits if credit were omitted. The final resignation-game transition on the last completed move was +7.2 s with credit and −2.8 s without it. This supports credit on that final recorded move under ordinary accounting. The lone game provides no checkmate, flag-fall or controlled correction case with increment.
- **First moves.** As a diagnostic only, base plus advertised credit minus the first recorded clock gave 0.1–17.3 s across 412 first moves at 10+0 and 2.1 s and 2.3 s at 15+10. The two 15+10 first readings exceeded the base. This supports first-move credit in that game. The snapshot cannot establish timer start or wall-clock wait, so the first decision of each colour is excluded. Its clock can still anchor the second decision.
- **Final moves and flags.** Each of the 12 decisive timeouts ended in a recorded move by the winner. The loser's last recorded post-move reading was positive in all 12 games, ranging from 0.3 to 21.8 s. Three were losses for the local player. The flag event supplied no extra completed move or zero-sample. The audit excludes the final recorded ply for every ending and the last recorded move of each side in timeout games. An earlier interior debit remains a conditional observation. All five abandonment games are excluded because timing around disconnection is unknown.
- **Rounding and correction.** No arithmetic negative or zero occurred under the assumed interior credit, so the snapshot cannot verify how such cases arise. Nominal values keep their sign. The diagnostic uses a symmetric screening envelope `nominal ± max(endpoint lexical steps)`, with a whole-second token assigned a 1 s step and a one-digit token a 0.1 s step. This is a conservative classification sensitivity under a common quantizer, not a confidence interval or a verified bound on the actual debit. Of 296 otherwise eligible 10+0 plies excluded for a near-zero envelope, 199 would pass if all tokens were assumed to share the 100 ms grid. Negative deltas within this envelope and those beyond it are separately flagged. Neither is silently clamped or repaired. Positive compatible deltas can still hide lag or adjustments.

## Coverage under the candidate rules

The denominator includes every recorded ply in the imported Chess.com games. **Eligible** below means an interior 10+0 pair passed the retrospective gates. **Increment candidate** passes the arithmetic gates but awaits independent live verification. Counts are player moves unless marked both sides. No confidence interval or generalization to other players is warranted by this snapshot.

| Control | Games | Player moves | Eligible | Increment candidates | Excluded |
| --- | ---: | ---: | ---: | ---: | ---: |
| 600 (10+0) | 206 | 7,205 | 6,699 (93.0%) | 0 | 506 |
| 900+10 (15+10) | 1 | 27 | 0 | 26 | 1 |
| Total | 207 | 7,232 | 6,699 (92.6%) | 26 | 507 |

Across both sides, 13,340/14,406 plies passed at 10+0 and 52/55 remained increment candidates at 15+10.

| Full-move number | Player moves | Eligible | Increment candidates | Excluded |
| --- | ---: | ---: | ---: | ---: |
| 1 | 207 | 0 | 0 | 207 |
| 2 | 206 | 188 | 1 | 17 |
| 3–10 | 1,635 | 1,559 | 8 | 68 |
| 11–20 | 1,919 | 1,870 | 10 | 39 |
| 21–40 | 2,444 | 2,325 | 7 | 112 |
| 41+ | 821 | 757 | 0 | 64 |

| Termination | Games | Player moves | Eligible | Increment candidates | Excluded |
| --- | ---: | ---: | ---: | ---: | ---: |
| Resignation | 143 | 4,711 | 4,398 | 26 | 287 |
| Checkmate | 35 | 1,202 | 1,125 | 0 | 77 |
| Timeout | 12 | 547 | 513 | 0 | 34 |
| Insufficient material | 6 | 375 | 358 | 0 | 17 |
| Abandonment | 5 | 78 | 0 | 0 | 78 |
| Repetition | 4 | 214 | 207 | 0 | 7 |
| Agreement | 1 | 39 | 37 | 0 | 2 |
| Stalemate | 1 | 66 | 61 | 0 | 5 |

Mutually exclusive player-move exclusions, in precedence order, were 78 from abandoned games, 202 first decisions, 101 final recorded plies, 3 other last-for-side timeout moves and 123 near-zero cases. With overlap, these flags affected 78, 207, 106, 12 and 128 moves respectively. Missing, malformed, conflicting or mismatched clocks, unsupported controls, negative debits and zero clock endpoints contributed zero. The summary preserves both counts and every exact move number.

## Disposable fixtures and decisions

Six focused tests cover decimal parsing, absent and conflicting tags, zero and Fischer controls, negative and near-zero deltas, positive same-side debits with credit, and a rounded whole-second token. Additional assertions in those tests exercise raw/canonical mismatches, first and last move exclusions, a missing predecessor without interpolation, unsupported controls, timeout versus abandonment and stale/positive final clocks. A disposable SQLite test verifies committed data can be copied without overwriting the source path. These fixtures validate arithmetic and audit rules. They supply no provider observations.

**Proposed** — Use recorded clock debit only for standard Chess.com live games with concordant provider and PGN control, legal matched main line, and usable raw/canonical endpoints for the two consecutive decisions of the same side. Keep first, final, timeout-adjacent and abandonment exclusions above. Keep lag and corrections as limitations, and exclude affected pairs when an adjustment is known or the arithmetic is incompatible. Preserve all exclusions alongside the result. Retain the lexical precision screen until export behavior is established. Use the same gating if debit is later displayed beside a quality metric, and keep the joint denominator explicit.

**TBD** — Approve whether retrospective 10+0 evidence suffices for proposing a production eligibility gate. Keep Fischer increment separate pending replication. Decide how to treat whole-second tokens, zero and near-zero debit, known corrections, timeout-adjacent pairs and missing gaps. Leave timing bands, phase time share and training interpretations open for methodology acceptance.

**TBD** — Authorize controlled, unrated live games before extending the gate. Capture both clients with synchronized timestamps, visible clocks and saved archive PGNs. Test 10+0 and several Fischer controls with delayed first moves on each side, ordinary and premoved sequences, quantization boundaries, checkmate, resignation, timeout and timeout draws. Compare export with captured clocks around an intentional correction or controlled latency where permitted, and during reconnect or abandonment. Establish when credit is earned, when the export samples the clock, whether integer tokens omit trailing zeros, and whether clock corrections have identifiable provenance. External archives alone cannot identify those mechanisms. No live-game validation or production implementation began in this stage.
