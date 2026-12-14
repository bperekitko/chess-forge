# Stage 09.3.6.4 ETA and Analysis Performance

## Estimator and thermal behavior

The estimator uses up to 12 compatible completed jobs ordered by enqueue sequence. It requires two samples for each phase with work remaining. A sufficiently observed standard phase can contribute a sample from the current job. Standard rates use time per position. Critical rates use time per standard position before candidate selection and time per candidate once the checkpoint records the candidate list. Recent reuse hit rates can restrict the comparable sample. Each phase range extends 20% below and above the observed rate extremes. These are empirical ranges with no assigned confidence level.

Active time includes search, reuse lookup, database processing and other worker processing. Elapsed time adds measured cooling, the worker polling interval per projected step and work scheduled ahead of the job. The forecast starts from committed checkpoints. It can count an in-flight step as still outstanding. It assumes the current runnable queue and ordinary dispatch. New jobs, thermal conditions, pauses, engine reservations and a change in evidence reuse can move completion outside the range. Unknown and indefinitely paused work has no elapsed forecast. Compatibility includes the executable digest, resolved UCI settings, search and policy versions, and the fresh-run flag.

The queue uses existing hardware sensor discovery and critical thresholds. At a warning it cools for one to five seconds before the next bounded step, then continues with live critical monitoring. It retains the cooling state within 3 °C of the warning threshold. A critical reading still interrupts the step and requires an explicit resume after a normal reading. With no readable sensor, no warning-based interval is triggered.

The per-job aggregate uses the existing checkpoint transactions. Search time records live UCI calls. Copied historical search durations remain evidence provenance and count separately as avoided searches. Reuse lookup and database processing have their own counters. The database counter includes claim, executor reads and evidence publication up to the final checkpoint update and commit. Remaining wall time includes API-style status reads in the diagnostic and the final dispatch and commit overhead. Interrupted attempts drained by the worker have separate counters. An abrupt process exit can lose uncommitted timings and leaves existing recovery rules in effect.

## Matched full-game experiment

On one local host, the diagnostic runs each complete rated-corpus game first with fresh analysis and again with indexed reuse. Stockfish 19 Universal runs with one thread, 128 MiB Hash and native WDL. These settings apply to the disposable diagnostic database. Each measured run uses a new engine process, the production worker and the normal 100 ms dispatch interval. The first two game pairs supply calibration history. Forecasts are sampled at admission, halfway through standard analysis and after critical candidate selection. Each run has one runnable job, so job and queue elapsed forecasts coincide. The regression tests cover multi-job priority and pauses.

The midpoint error is forecast midpoint minus actual remaining time. Coverage counts observations inside their respective ranges. Actual active time is the difference of the recorded active counters at each checkpoint and completion. Actual elapsed time comes from the monotonic wall clock. End-to-end overhead is wall time minus live search and cooling, and includes reuse lookup, database work, other worker processing, queue waiting and diagnostic observation.

### Timing and thermal measurements

| Game | Mode | Wall s | Engine s | Reuse lookup s | Database s | Queue wait s | Cooling s (intervals) | Processing overhead s |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `f6onZXFC` | Fresh | 149.86 | 110.41 | 0.000 | 0.60 | 7.60 | 18.05 (18) | 21.39 |
| `f6onZXFC` | Reuse | 45.76 | 27.04 | 0.092 | 0.53 | 7.76 | 1.00 (1) | 17.72 |
| `kx4qqGRA` | Fresh | 104.37 | 58.30 | 0.000 | 0.56 | 7.66 | 25.06 (25) | 21.00 |
| `kx4qqGRA` | Reuse | 22.80 | 5.00 | 0.068 | 0.53 | 7.65 | 1.00 (1) | 16.80 |
| `0t47yGWi` | Fresh | 139.96 | 95.94 | 0.000 | 0.63 | 8.63 | 20.06 (20) | 23.96 |
| `0t47yGWi` | Reuse | 37.53 | 15.00 | 0.082 | 0.59 | 8.60 | 3.01 (3) | 19.52 |
| `I0X5ffg2` | Fresh | 67.97 | 45.76 | 0.000 | 0.49 | 6.73 | 4.01 (4) | 18.19 |
| `I0X5ffg2` | Reuse | 14.55 | 0.00 | 0.059 | 0.46 | 6.71 | 0.00 (0) | 14.55 |

Across the eight runs, end-to-end processing overhead was 153.13 s (26.3% of wall time), including 4.39 s of measured database processing, 0.301 s of reuse lookups and 61.34 s waiting in the queue. Other measured worker processing totaled 87.37 s.

The worker recorded 72 cooling intervals totaling 72.20 s. Sensors reported 1774 warning readings, 0 critical readings and 0 unavailable readings. The smallest observed margin to the application stop threshold was 2.0 °C.

### Forecast error on the two validation pairs

| Game | Mode | Checkpoint | Elapsed range s | Actual s | Midpoint error s | Covered |
| --- | --- | --- | ---: | ---: | ---: | --- |
| `0t47yGWi` | Fresh | Admission | 84.61–225.64 | 139.96 | +15.17 | Yes |
| `0t47yGWi` | Fresh | Standard halfway | 72.73–210.49 | 121.86 | +19.75 | Yes |
| `0t47yGWi` | Fresh | Critical selected | 59.34–151.01 | 106.25 | -1.08 | Yes |
| `0t47yGWi` | Reuse | Admission | 18.54–68.31 | 37.52 | +5.90 | Yes |
| `0t47yGWi` | Reuse | Standard halfway | 14.97–62.13 | 32.97 | +5.57 | Yes |
| `0t47yGWi` | Reuse | Critical selected | 11.11–44.76 | 28.32 | -0.39 | Yes |
| `I0X5ffg2` | Fresh | Admission | 84.61–228.84 | 67.96 | +88.77 | No |
| `I0X5ffg2` | Fresh | Standard halfway | 71.79–208.80 | 54.31 | +85.98 | No |
| `I0X5ffg2` | Fresh | Critical selected | 44.50–113.25 | 41.66 | +37.22 | No |
| `I0X5ffg2` | Reuse | Admission | 18.53–68.31 | 14.54 | +28.88 | No |
| `I0X5ffg2` | Reuse | Standard halfway | 14.96–62.13 | 9.97 | +28.57 | No |
| `I0X5ffg2` | Reuse | Critical selected | 8.34–33.57 | 5.34 | +15.61 | No |

| Estimate | Samples in range | Mean absolute midpoint error s | Mean signed midpoint error s | Mean range width s |
| --- | ---: | ---: | ---: | ---: |
| Active processing | 7/12 | 22.03 | +21.48 | 73.05 |
| Elapsed | 6/12 | 27.74 | +27.50 | 81.10 |

Actual elapsed time fell below all six lower bounds for the faster validation game, including the repeat that reused every eligible search. The mean elapsed range width was 81.10 s. This sample exposes substantial uncertainty between games of the same length and limited precision for fast reuse.

The calibration pairs returned unknown ETAs. The estimator incorporated each completed run before the next compatible run. The validation sample spans two games on one host. Targeted local tests shared the host during part of calibration. Checkpoint observations within a game share the same execution and are correlated.

The [raw observations](../tools/diagnostics/evidence/stage-09.3.6.4/eta.jsonl) include engine identity, configuration, progress, both ETA ranges, measured timings and thermal readings.

## Reproduction

Use the pinned project environment and a local Stockfish 19 executable.

```bash
.venv/bin/python -m tools.diagnostics.eta /absolute/path/to/stockfish f6onZXFC kx4qqGRA 0t47yGWi I0X5ffg2
```
