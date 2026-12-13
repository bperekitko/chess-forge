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

## CPU power extension

The follow-up used the same AC-powered MSI Katana 15 B13VGK with an i9-13900H, Stockfish binary, corpus, analysis policy and 128 MiB Hash. Screening used the `kx4qqGRA` pilot and bounded warning-triggered cooling for each arm. The diagnostic applies the same baseline, thermal stop and repeated near-stop margin as above. Throughput means eligible standard and critical evidence records per second, including cooldown. Use completed games for throughput comparisons and retain partial coverage for stopped arms.

### Host readings

| Measurement | Observation before screening |
| --- | --- |
| Background CPU | 1.48% aggregate busy over about five seconds from `/proc/stat`. Load averages were 0.39, 0.51 and 0.31. |
| Temperature | CPU package 50–54 °C and readable core channels 50–61 °C across two background snapshots. |
| Frequency | One snapshot across 20 policies ranged from approximately 400 to 3,911 MHz. Advertised CPU range was 400–5,400 MHz. |
| Frequency policy | Active `intel_pstate`, `powersave` governor and `performance` energy preference on all 20 policies. Turbo was enabled (`no_turbo=0`). The driver performance bounds were 8–100%. |
| RAPL package limits | Both package interfaces were enabled. The MSR and MMIO long-term controls read 200 W and 85 W respectively, with a reported 45 W long-term maximum and approximately 56 s window on each. Both interfaces reported 200 W for short-term and peak controls. The short-term window was 2.44 ms. The peak window and usable short-term and peak maximums were unavailable. These are control readbacks. |
| Package energy | Both RAPL `energy_uj` counters required privileged access. The unprivileged perf event request was denied. |
| Fan speed | No fan RPM channels were available through hwmon. The thermal cooling-device list exposed processor and power-clamp entries. |
| Throttling | Core and package throttle counters were readable. Use maximum deltas across CPU entries to account for mirrored counters. |

### Screening results

| Arm | Elapsed s | Mean package W | Peak °C | Core / package throttle Δ | Eligible standard | Eligible critical | Eligible records/s | Health p95 / max ms | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| [Reference, 1 thread](../tools/diagnostics/evidence/stage-09.3.6.1/cpu-power/reference-1.jsonl) | 37.45 | Unavailable | 97 | 2,259 / 2,259 | 39/39 | 4/4 | — | 1.37 / 3.25 | Diagnostic thermal stop |
| [Turbo off, 1 thread](../tools/diagnostics/evidence/stage-09.3.6.1/cpu-power/turbo-off-1.jsonl) | 134.70 | 12.87 | 55 | 0 / 0 | 39/39 | 31/34 | 0.520 | 2.24 / 4.76 | Completed |
| [Turbo off, 3 threads](../tools/diagnostics/evidence/stage-09.3.6.1/cpu-power/turbo-off-3.jsonl) | 117.74 | 17.74 | 59 | 0 / 0 | 39/39 | 33/34 | 0.612 | 2.43 / 4.37 | Completed |
| [Turbo off, 5 threads](../tools/diagnostics/evidence/stage-09.3.6.1/cpu-power/turbo-off-5.jsonl) | 112.53 | 23.61 | 63 | 0 / 0 | 39/39 | 29/32 | 0.604 | 2.76 / 4.78 | Completed |
| [25 W, 3 threads](../tools/diagnostics/evidence/stage-09.3.6.1/cpu-power/rapl-25-3.jsonl) | 26.96 | 41.89 | 96 | 611 / 695 | 35/39 | 0/0 | — | 1.60 / 3.09 | Diagnostic thermal stop and changed readback |
| 25 W, 5 threads | — | — | — | — | — | — | — | — | Skipped |
| 35 W, 3 and 5 threads | — | — | — | — | — | — | — | — | Skipped |
| 45 W, 5 and 10 threads | — | — | — | — | — | — | — | — | Skipped |

Both stopped arms reached ten near-stop readings. The reference stayed at 97 °C or below with 60 warnings. The 25 W arm recorded 49 warnings. Its MSR and MMIO limits both read 25 W at the start. At the end, MSR still read 25 W and MMIO read 85 W. The 41.89 W average describes that partial run. The short-term and peak settings were still 200 W, and the long-term window was approximately 56 s. The lost MMIO setting and thermal stop excluded the remaining package-limit trials. The supervisor verified restoration to the snapshot after each tested arm.

All three Turbo-off arms completed with zero warning readings and zero throttle-counter deltas. Three threads delivered the highest eligible evidence rate in this screening, with higher critical coverage and lower package power than five threads. The one-thread reference failed screening under the observed conditions and was excluded from sustained testing. Its earlier completed six-minute batch remains the historical reference.

A frequency snapshot during the subsequent Turbo-off load ranged from 400 to 2,600 MHz across the 20 policies. The policy maximums were 1,900 MHz for eight logical CPUs and 2,600 MHz for twelve.

### Sustained results

The [three-thread Turbo-off run](../tools/diagnostics/evidence/stage-09.3.6.1/cpu-power/sustained-turbo-off-3.jsonl) completed four consecutive passes of the same three-game sustained workload in 2,004.55 s (33 min 25 s). All 12 jobs completed with 704 plies covered. The run produced 715/716 eligible standard positions and 492/561 eligible recorded critical searches, for 0.602 eligible records/s.

| Metric | Sustained result |
| --- | ---: |
| Mean package power | 17.37 W |
| Peak CPU temperature | 62 °C |
| Thermal samples / warnings / near-stop readings | 20,945 / 0 / 0 |
| Minimum margin to the application stop | 36 °C |
| Core / package throttle-counter delta | 0 / 0 |
| Warning-triggered cooling intervals | 0 |
| Idle health median | 1.51 ms |
| Loaded health p95 / max over 7,918 requests | 2.66 / 44.82 ms |

The [control log](../tools/diagnostics/evidence/stage-09.3.6.1/cpu-power/control-readbacks.txt) records each snapshot and the readbacks at the start and end of each arm. The final host check confirmed Turbo enabled and the original long-term limits of 200 W for MSR and 85 W for MMIO.

### Hardware-specific recommendation — Proposed

For long Stockfish batches on this MSI Katana 15 B13VGK, use **Turbo off, 3 threads and 128 MiB Hash**, retaining the existing thermal stop and bounded warning-triggered cooling. Three threads gave the highest eligible record rate in this screening. The sustained run completed without throttle-counter increases or any cooling intervals, while the current one-thread Turbo-enabled reference hit the diagnostic margin during screening.

The experiment established a longer verified operating window with Turbo off. The observed sustained record rate of 0.602/s was about 29% below the earlier 0.854/s one-thread result from a six-minute batch. The current Turbo-enabled reference yielded no completed same-session throughput measurement, and the historical data cover a shorter duration. The comparison therefore leaves a 30-minute throughput advantage **TBD**. The slowest health request took 44.82 ms in the long run. The health probe excludes browser and network overhead. Fan RPM and reference-arm package power were unavailable. Results apply to this host, workload and observed conditions.

### Extended runner

The existing diagnostic accepts `--minimum-seconds 1800` for sustained measurements. It repeats the same three-game workload in one arm and finishes the current pass before reporting. The safety checks still apply to every pass. RAPL power is the mean package draw over the measured elapsed time, using energy-counter deltas and wraparound handling. A lost or inaccessible reading yields an unavailable power result. The diagnostic can also read a supervised, inherited package energy descriptor through `--package-energy-fd`.

The planned package arms target the long-term limit on both package interfaces. Their short-term and peak settings and their time windows stay at the original values. Read both long-term controls back before starting an arm and after it ends. The short-term controls and the long-term averaging windows can allow brief draws above the long-term setting. Compare the measured package draw along with peak temperatures, throttle deltas, coverage and health latency.
