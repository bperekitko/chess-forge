# Training Context Export v2 benchmark

The original v2 draft at `1b018bb` and the compact v2 build used the same private SQLite snapshot of 226 games, 238 analysis run records and six timer sessions, including the saved training context. The source database was opened read-only for a SQLite backup. Measurements ran offline on Linux with Python 3.12.3 and an Intel Core i9-13900H with 20 logical CPUs. No engine search or provider synchronization participated.

| Build | Attachment bytes | Cold generation, median and range | Warm generation, median |
| --- | ---: | --- | ---: |
| Original v2 | 5,528,384 | 34.442 s (34.143–34.711 s, three runs) | No analytical export cache |
| Compact v2 | 63,417 | 1.739 s (1.702–1.786 s, five runs) | 0.0040 s (five runs) |

Generation starts with reading the saved context and ends when the JSON attachment body is available. The comparison excludes application startup and HTTP transfer. The compact cold trials used fresh cache instances and worker pools. Each warm trial immediately repeated the export against unchanged inputs. The measured file is 98.85% smaller and cold generation is about 20 times faster. Compact encoding alone would have reduced the original attachment to about 3.0 MB. On the same snapshot, 750 retained analytical values, counts, support flags and denominators matched the original calculation. Cohort, profile and depth selection and the unambiguous rating endpoints also matched.

Wall-clock instrumentation in the original build showed median times of **4.962 s** for reading and validating the corpus, **2.018 s** for Performance aggregation and **27.387 s** for Weaknesses. Encoding took about **0.020 s**. An instrumented replay measured **25.338 s** in 7,730 calls to the tactical mate evaluator. That evaluator served the full Weaknesses experience, while the coaching download needs the existing descriptive screens over compatible moves and source outcomes. The compact calculation also skips resampling, adjusted clock contrasts and evidence inventories and uses up to six revision-checked local replay workers. Regular Performance calculations retain at most four concurrent replay workers.

To repeat the measurement, make a private SQLite backup with the same game and analysis coverage. Compare the original commit and the compact build in separate checkouts using that snapshot. Time the Training Context route after application initialization and measure the uncompressed response body in bytes. Restart the application between cold trials and request the export again without changing the inputs for each warm trial. Ordinary automated tests use synthetic data.

The [interchange contract](TRAINING_PLAN_IMPORT.md#context-contract) describes schema changes and retained analytical fields. The benchmark demonstrates the targets on this corpus and host. Cold time depends on CPU availability and the amount of compatible replay and archive-clock evidence. The attachment deliberately retains all finalized training history, resources and templates, so larger training histories or libraries can exceed the measured size.
