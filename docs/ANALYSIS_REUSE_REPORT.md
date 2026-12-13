# Stage 09.3.6.3 Evidence Reuse

## Matched full-game measurement

The diagnostic runs each complete game twice through the production standard and critical queue in a disposable SQLite database. Each game starts with an empty evidence store. The second run uses the first run's committed evidence. The engine process is closed before each measured run. Stockfish 19 Universal uses one thread, 128 MiB Hash, native WDL and embedded networks. The experiment uses a local configuration and the existing diagnostic thermal guard. Experimental policy v1 governs both runs.

Wall time begins at enqueue and includes compatibility checks, database writes, worker processing and any thermal cooldowns. The diagnostic counts calls to the engine search entry point and checks them against committed misses. For each repeat it verifies exact eligible hits, original scores and PVs, and original timing and provenance. It compares all move and critical decisions after resolving run-local IDs to their analytical roles.

| Game | Plies | Cold wall s | Reused wall s | Wall s saved | Cold searches | Reuse hits | Reuse misses | Original search s avoided |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `f6onZXFC` | 31 | 164.212 | 25.712 | 138.500 | 74 | 71 | 3 | 106.086 |
| `kx4qqGRA` | 38 | 87.262 | 16.266 | 70.996 | 73 | 72 | 1 | 54.677 |
| Total | 69 | 251.474 | 41.978 | 209.496 | 147 | 143 | 4 | 160.763 |

All move and critical decisions matched across both pairs. All 143 eligible exact matches skipped the engine. Four lookups missed and each triggered one engine search. The warm lookups took 0.165 s in total, yielding 160.598 s of net avoided search time. Measured end-to-end wall time fell by 83.3%. The trials included 29 and 15 thermal cooldown intervals respectively across the cold and reused runs. Wall savings include changes in thermal overhead. The sample describes two complete games on one host with one engine configuration.

The [raw measurements](../tools/diagnostics/evidence/stage-09.3.6.3/reuse.jsonl) record the executable SHA-256, effective UCI options, search counts, time and thermal samples for each pair.

## Reproduction

Use the pinned project environment, a local Stockfish 19 executable and readable CPU temperature sensors. The game histories come from the checked-in rated corpus.

```bash
.venv/bin/python -m tools.diagnostics.reuse /absolute/path/to/stockfish f6onZXFC kx4qqGRA
```
