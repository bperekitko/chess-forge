# Stage 09.3.6.1 Resource Optimization

## Method

The Linux trial ran Stockfish 19 x86-64 Universal on an Intel Core i9-13900H with 14 physical cores, 20 logical CPUs and approximately 62.5 GiB RAM. AC power was connected and CPU 0 reported the `performance` energy preference. The engine and rated corpus SHA-256 digests are recorded in the JSONL headers.

Each trial uses a new temporary database and a fresh engine process. The production queue, standard and critical executors, experimental policy v1, and engine resource validation from `ca6b914` run with the specified thread count and fixed 128 MiB Hash. The worker processes bounded steps back to back with production search safeguards active. The diagnostic drives worker ticks directly, so elapsed time excludes the service loop's polling delay between ticks. Each game starts from its initial position and retains the complete legal history. User color is fixed per game across configurations.

Each arm begins after five consecutive readings of at most 70 °C, sampled one second apart. The baseline has a 180-second limit. During each worker step the production monitor samples temperature at entry, exit and roughly every 100 ms while waiting. The observed warning threshold was 90 °C and the stop threshold 98 °C. Ten readings within 2 °C of the stop abort an arm, even if they are intermittent. A production thermal stop or unavailable CPU temperature aborts the remaining series. Stopped arms are not resumed. Thermal sample counts include step boundaries and represent readings rather than seconds.

The pilot runs complete game `kx4qqGRA` (38 plies), with orders 1–5–2–3 and 3–2–5–1 to counterbalance early and late positions. The sustained workload runs `f6onZXFC`, `0t47yGWi` and `Izd5yBQC` in the same order (176 plies across two decisive games and a draw). The cooling arm uses the existing monitor's bounded interval before the next worker step when the latest reading is at warning level. It waits one second and extends the interval up to five seconds while the CPU remains at warning level. The pilot warnings at one thread motivated testing recovery between bounded steps as well as running continuously.

Elapsed time covers the arm from after baseline through the last game, including any bounded cooldown. Eligible evidence per second counts eligible standard positions and eligible recorded critical searches. Eligible critical coverage uses recorded critical searches as its denominator. The number of recorded searches may differ across arms because v1 screens candidates from engine output and enforces bounded search budgets. Completed jobs are checked against the expected move and position counts and queue snapshot invariants.

Stockfish CPU utilization is accrued user and system time as a percentage of one logical CPU. Sampled engine RSS and CPU are obtained from Linux process statistics at roughly 250 ms intervals. Throttle values are maximum per-counter deltas across readable CPU entries to avoid double-counting mirrored package counters. These counters are host-wide, and their deltas cannot attribute throttle events to a particular process. Concurrent requests to the real SQLite-backed `/api/health` route run in-process via ASGI. Idle request median, loaded p95 and loaded maximum measure the backend request path. Browser rendering, input latency and network overhead were outside this probe. Per-core frequency trajectories, power draw, fan speed and ambient temperature were not measured. Results describe one host and workload.

## Pilot results

Only the first 1-thread arm completed. The 2-, 3- and 5-thread arms reached the diagnostic safety limit in both orders, and the reverse-order 1-thread arm also reached it. Their partial evidence is retained for audit, and their partial-game rates are excluded from the sustained throughput comparison. The first 1-thread arm reached 93 °C, had 313 warning samples and still had at least 5 °C of margin. This justified a separate 1-thread pilot with bounded cooling. The continuous results excluded all four thread counts from a longer uncooled trial.

The final baseline reading was 54–59 °C in most pilot arms. The reverse-order 3-thread arm started at 70 °C after four readings of 56–58 °C. Both orders led to the same pilot exclusion for that setting.

| Order | Threads | Arm s | Standard eligible | Critical eligible | CPU % of 1 core | RSS MiB | Peak °C | Warning samples | Near stop | Package throttle Δ | Health p95 / max ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| forward | 1 | 71.94 | 39/39 | 33/34 | 81.3 | 370.3 | 93 | 313 | 0 | 289 | 1.53 / 2.50 |
| forward | 5 | 8.08 | 20/39 | 0/0 | 239.5 | 514.9 | 97 | 67 | 10 | 141 | 2.14 / 2.71 |
| forward | 2 | 26.01 | 39/39 | 1/1 | 138.4 | 394.1 | 97 | 211 | 10 | 1691 | 1.88 / 36.56 |
| forward | 3 | 2.71 | 6/39 | 0/0 | 123.0 | 434.4 | 96 | 24 | 10 | 73 | 1.43 / 1.62 |
| reverse | 3 | 8.05 | 18/39 | 0/0 | 160.4 | 434.6 | 96 | 38 | 10 | 242 | 2.01 / 2.71 |
| reverse | 2 | 10.08 | 23/39 | 0/0 | 104.9 | 394.3 | 96 | 66 | 10 | 388 | 1.91 / 3.34 |
| reverse | 5 | 14.70 | 33/39 | 0/0 | 275.5 | 515.1 | 96 | 39 | 10 | 625 | 1.77 / 2.17 |
| reverse | 1 | 49.72 | 39/39 | 14/15 | 79.1 | 370.6 | 96 | 283 | 10 | 4363 | 1.65 / 2.72 |
| cooled | 1 | 90.34 | 39/39 | 33/34 | 64.9 | 370.5 | 95 | 174 | 0 | 2246 | 1.47 / 2.94 |

A zero recorded critical-search denominator means the arm stopped before publishing a critical search.

The cooled pilot inserted 18 intervals totaling 18.06 s. It matched the completed continuous run's evidence counts, with 0.80 eligible records/s versus 1.00. It produced 174 warnings in 824 readings versus 313 in 801 in the completed continuous run. Its 95 °C peak and 2,246 package counter increments show that bounded cooling still left thermal pressure. The continuous arms had 289 and 4,363 package increments, with the latter measured in a stopped arm. The single cooled pilot supports a sustained follow-up. It cannot establish that cooling reduced throttling.

## Sustained results

One thread with bounded cooling completed all three games, covering 176 plies in 368.84 s. It produced 179/179 eligible standard positions and 136/142 eligible recorded critical searches, for 0.854 eligible records/s. The run spent 37.13 s in 37 cooling intervals. Each interval lasted about one second and brought the hottest reported channel down to 52–55 °C at the end of the interval.

| Game | Plies | Job s | Standard eligible | Critical eligible | Active critical s |
| --- | ---: | ---: | ---: | ---: | ---: |
| [f6onZXFC](https://lichess.org/f6onZXFC) | 31 | 143.72 | 32/32 | 39/42 | 104.73 |
| [0t47yGWi](https://lichess.org/0t47yGWi) | 39 | 123.71 | 40/40 | 39/42 | 79.13 |
| [Izd5yBQC](https://lichess.org/Izd5yBQC) | 106 | 100.52 | 107/107 | 58/58 | 38.76 |

The peak was 93 °C, with 433 warning samples in 3,710 readings and zero within 2 °C of the stop. The maximum core and package counter deltas were both 5. Stockfish averaged 73.9% of one logical CPU and sampled peak RSS was 370.3 MiB. Across 1,464 concurrent health requests, p95 was 1.49 ms and the slowest request took 3.82 ms. The idle median was 1.28 ms.

## Recommended settings — Proposed

For this i9-13900H host, use **1 thread and 128 MiB Hash with bounded, warning-triggered cooling** for batches comparable to the sustained sample. Retain the production thermal stop. The measurements support this duty cycle for a roughly six-minute batch. The higher thread counts repeatedly approached the stop, and continuous one-thread runs included one stop at the diagnostic margin. The cooled pilot also recorded substantial host throttle activity, so longer runs and other ambient or power conditions remain unverified. A general application default remains **TBD**.

## Reproduction

Run from the repository root with its pinned Python environment and a locally installed Stockfish binary. Each command creates a new JSONL output file. Use the existing result files for comparisons without repeating the searches.

```bash
stockfish_binary=/path/to/stockfish
.venv/bin/python -m tools.diagnostics.resources "$stockfish_binary" /tmp/pilot-forward.jsonl pilot 1 5 2 3
.venv/bin/python -m tools.diagnostics.resources "$stockfish_binary" /tmp/pilot-reverse.jsonl pilot 3 2 5 1
.venv/bin/python -m tools.diagnostics.resources "$stockfish_binary" /tmp/pilot-cooled.jsonl pilot 1 --cooling
.venv/bin/python -m tools.diagnostics.resources "$stockfish_binary" /tmp/sustained-cooled.jsonl sustained 1 --cooling
```

Saved evidence is available for the [forward pilot](../tools/diagnostics/evidence/stage-09.3.6.1/pilot-forward.jsonl), [reverse pilot](../tools/diagnostics/evidence/stage-09.3.6.1/pilot-reverse.jsonl), [cooled pilot](../tools/diagnostics/evidence/stage-09.3.6.1/pilot-cooled.jsonl) and [sustained cooled trial](../tools/diagnostics/evidence/stage-09.3.6.1/sustained-cooled.jsonl). Each JSONL file contains the workload and engine metadata followed by per-arm and per-game measurements.
