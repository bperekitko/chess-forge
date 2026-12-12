# Standalone chess diagnostics

This CLI uses public completed games or local PGNs and runs Stockfish locally. It is independent of the ChessForge application and is not affiliated with Chess.com.

## Install on Ubuntu

Install Stockfish from Ubuntu's package archive or use an official prebuilt engine. Python 3.12 was used for validation. Install the pinned Python dependencies into an isolated environment outside the checkout.

```bash
sudo apt install stockfish
python3 -m venv ~/.local/share/ChessForge/diagnostics-venv
~/.local/share/ChessForge/diagnostics-venv/bin/pip install -r tools/diagnostics/requirements.txt
```

[Chess.com PubAPI](https://support.chess.com/en/articles/9650547-what-is-the-pubapi-and-how-do-i-use-it) · [Stockfish releases and license](https://github.com/official-stockfish/Stockfish) · [python-chess package](https://pypi.org/project/chess/)

## Run

From the repository root:

```bash
~/.local/share/ChessForge/diagnostics-venv/bin/python -m tools.diagnostics PLAYER \
  --output ~/.local/share/ChessForge/diagnostics/run
```

Use `--pgn PATH` one or more times for UTF-8 PGN input without network calls. Local input is processed in the supplied order and matched to the player's PGN name. Rated status and time class are not inferred for local PGNs. Use a single compatible PGN sample per report. The online default takes the latest 100 rated Rapid games from monthly archives. Within each archive, games are ordered by end time. The tool skips malformed or empty games and deduplicates by player names, date and time tags, starting position and mainline moves.

Use `--engine PATH` for a custom Stockfish binary, `--games` for sample size, `--threads` and `--hash` (MiB) per engine, and `--workers` for independent concurrent engine processes. Defaults are depths 18 and 22, one worker, one thread and 64 MiB hash. CPU and hash requirements scale with worker count. Allow substantial time for 100 games.

Use `--reuse-sample` with the same output directory and analysis settings to skip network requests and reuse completed games. The cache is keyed by engine fingerprint, analysis settings, player and sample game identity. Ctrl+C cancels queued games and waits for in-flight games to finish. A hard interruption can require repeating in-flight games. Use `--reuse-sample --report-only` to refresh reports from completed cache entries without starting searches. Output directories use private permissions when created by the CLI.

## Method and limitations

- The engine searches the position before each player move and, when needed, forces the actual move at the same root. Evaluations use the player's perspective. Each alternative includes UCI move notation and its principal variation. Mate scores stay separate from centipawns.
- Native Stockfish WDL is recorded when supported. Expected score is `(wins + draws/2) / 1000`. A 10 percentage-point loss, 100 centipawns, or forfeiting a forced mate triggers a depth-22 recheck. Losses of at least 25 percentage points or 250 centipawns are major. Centipawns supplement WDL, including saturated or missing WDL. Numeric loss is null when its inputs are missing.
- Phase uses weighted non-pawn material and opening development. Queens count 4, rooks 2 and minor pieces 1. Material at most 8 is endgame. Otherwise, through move 15 with at least three minor-piece home squares occupied by minor pieces is opening. The remainder is middlegame.
- A missed forcing candidate is a significant error with a best move that checks, captures or promotes. This is a tactical review candidate. A winning advantage is model expectation of at least 90%, with a drop below 75% flagged. Conversion results count games with at least one such opportunity.
- The player’s last recorded clock is the pre-move proxy. The first move uses the initial time if the PGN supplies it. Missing clocks are reported separately. Remaining-clock buckets are under 30 seconds, 30–119 seconds and 120 seconds or more. Comparisons are descriptive and do not account for position complexity or differences in time controls.
- The reports use denominators for numeric metrics, flag recurring patterns across at least two games, and select up to 25 representative positions by coverage and severity. Opening data comes from PGN opening/ECO tags. Opponent ratings are grouped in 200-point bands.
- WDL models engine play. The sample and resulting evidence do not establish strategic weaknesses, psychological causes, or demonstrated mastery. Review the positions before turning the results into training priorities.

The output directory contains `diagnostic-report.json`, `critical-positions.json`, `diagnostic-summary.md`, original PGNs under `pgn/`, and local resume data. The JSON reports include evidence references and analysis parameters.

## Tests

```bash
~/.local/share/ChessForge/diagnostics-venv/bin/python -m unittest tools.diagnostics.test_diagnostics
.venv/bin/ruff check tools/diagnostics
.venv/bin/ruff format --check tools/diagnostics
```

## Stage 09.3.1 calibration

The separate calibration entry points compare bounded Stockfish depths and MultiPV, retaining raw search evidence and legal history through the archived PGNs. Use the root project environment because the script uses Engine Foundation resource validation and thermal guards. See the [calibration protocol, data sources and commands](../../docs/ANALYSIS_CALIBRATION_REPORT.md).

The rated extension uses `calibration_corpus`, `calibrate_holdout` and `holdout_summary`. The summarizer replays the saved histories and checks eligibility before comparing repeated, deeper and forced searches. The [rated extension](../../docs/ANALYSIS_CALIBRATION_REPORT.md#rated-rapid-extension) gives the archive ranges, checksums and commands.

## Stage 09.3.6.1 resource measurements

The Linux resource runner uses the root project environment, a temporary SQLite database, the production worker/executor, and the production thermal guard. It runs offline from the checked-in full-game corpus. See the [resource experiment report](../../docs/ANALYSIS_RESOURCE_REPORT.md) for reproduction commands, safety rules, and saved results.
