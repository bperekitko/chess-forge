# Training Plan Import

Stage 08.4.3 implements offline file interchange for the Approved MVP workflow. Code review passed and the user accepted delivery after successfully importing the first individualized training program. The Training workspace can download the saved context and import a separate plan JSON after review and approval. The resulting program is inactive and opens in the existing planner.

## Files and Workflow

| Document | Schema | Demonstration fixture |
| --- | --- | --- |
| `chessforge.training_context` v2 | [Context v2 schema](../schemas/training-context-v2.schema.json) | [Example v2 context](../schemas/examples/training-context-v2.json) |
| `chessforge.training_context` v1 (historical) | [Context v1 schema](../schemas/training-context-v1.schema.json) | [Example v1 context](../schemas/examples/training-context-v1.json) |
| `chessforge.training_plan` | [Plan schema](../schemas/training-plan-v1.schema.json) | [Example plan](../schemas/examples/training-plan-v1.json) |

1. In Training, choose **Export Training Context**. ChessForge downloads `chessforge-training-context-YYYY-MM-DD.json` using the UTC export date.
2. Review the exported file before sharing it. Share the context and plan schema manually with a coach or ChatGPT. Use the evidence and completed exercises to agree what to practice next. Save the returned JSON as a local UTF-8 `.json` file.
3. Choose **Import Training Plan**, select the file and choose **Validate and preview**. Review weekly budgets and expand phases, weeks and missions to inspect ordered exercises and resources. Validation lists describe each issue and show its JSON path when available. Choose **Go to approval** and confirm access for each listed exercise assignment.
4. Choose **Approve and save inactive plan**. The planner opens the new program. Edit or activate it using the existing planner controls. Cancel closes the preview without writing a program.

### Prompt for ChatGPT

> Return only a UTF-8 JSON object conforming to the attached ChessForge training-plan v1 schema. Use the exported weekdays and daily minutes. Schedule missions only on those weekdays and keep each mission within its daily budget. Include an objective and rationale for the program. Use calendar dates, Monday week starts and non-overlapping phases. Use only campaign, resource and template UUIDs present in the context. Prefer allowed resources and omit resources that are unnecessary. Avoid blocked resources. A resource requiring confirmation can only be approved later in ChessForge. Include the exercise definition, instructions and completion criteria for every scheduled exercise, even if it references a template. Do not include confirmation flags, budget adjustments, generated entity IDs or markdown fences.

## Context Contract

The current download uses `document_type: "chessforge.training_context"` and integer `schema_version: 2`. It retains every v1 context field. The plan returned for import still uses the separate training-plan v1 contract. The export reads the saved profile, schedule, campaign, library, templates, active plan and training history in one SQLite read transaction. The file includes a UTC `exported_at`, optional rating as a nullable value, training weekdays, session minutes and their derived weekly budget. A current campaign includes its UUID, goal, target date and time control. The active plan summary contains UUID, revision, inclusive dates, objective, rationale, phase summaries and its own `campaign_id`. The ID is the saved association, including a campaign that has since been deactivated, and is null for an unassociated plan. Absent current campaign and active plan values are null.

The resource section includes non-archived library records with UUIDs, descriptive metadata, access model, availability and access status. The template section includes non-archived definitions and their current revisions and linked resource UUIDs. Eligibility is `allowed`, `confirmation_required` or `blocked`. A template's eligibility reflects its currently linked resource and is `allowed` when it has none.

The export includes nullable `url` and `reference` fields for library resources. A URL keeps its public path and recognized material selectors with simple values (`id`, `v`, `list`, `chapter`, `lesson`, `course`, `p`, `page`, `t`, `start`). It drops URL credentials, fragments and other query parameters. URLs in textual references use the same policy. The export redacts common explicit filesystem paths and credential patterns in resource text, and omits the display name, Chess.com username, and unrelated application records. Inspect free-form notes and links before sharing the file. Links that require authentication or rely on removed parameters may need to be opened from the local library.

### Training outcomes and game evidence

- `training_history` lists finalized regular, bonus and manual sessions with the latest saved corrections. It includes the saved session plan and budget, completion percentage, and each exercise's planned minutes, completion status, active milliseconds, planned and reported difficulty, result and notes. Active time excludes pauses and uses the effective saved or manually recorded value. An empty history means there are no finalized sessions. Empty feedback becomes null and recorded zero time stays zero.
- `game_performance.source_results` contains existing result metrics over the eligible corpus, with ratings grouped by cohort. `selected_cohort_results` contains existing metrics, coverage, Phase Analytics and Time Analytics for the default Performance cohort, analysis profile and attained-depth slice. It uses the unbounded, non-comparison scope, with the established diagnostic exclusions. `weakness_observations` carries descriptive observations, counts and rates for the same selected corpus. Interpret counts, denominators, coverage and support flags together. A null value means unavailable under the source methodology. A zero value represents a measured zero. Clock coverage is limited to the approved archive scope.
- `analytical_provenance` records scope, available cohorts and profile identities, selection, coverage exclusions, method versions and parameters, verification tiers and limitations. The nested analytical metric names, units and conventions follow the [Performance API](PERFORMANCE_API.md#response-and-evidence) and the [descriptive evidence contract](WEAKNESS_SPECIFICATION.md#evidence--observation-engine--0963b). Both analytical sections derive from the same SQLite snapshot, read separately from the configuration and training snapshot.
- `game_performance.evidence` lists canonical local game and source IDs, game date, color, result, analysis eligibility, and the selected run and its stored standard position IDs and indexes where available. An observation can refer to a game and ply. UUIDs in native analytics objects can appear in compact form without hyphens. Game IDs open the local Game Viewer at `/analysis/games/{game_id}`, with optional `run` and `ply` query parameters. Position index zero identifies the initial board; subsequent indexes identify the board after that ply. References resolve in the originating local database as long as that evidence is retained.
- The extension omits game/player names, online game IDs and URLs, raw PGNs, engine options, and history correction logs. Training feedback uses the existing text redaction for URLs, paths and credential patterns. Review notes and other free text before sharing. All calculations run locally at download time, and large local datasets can take longer to export. The file is created by the same Training action and is shared only by the user.

## Plan Contract and Validation

The file marker is `document_type: "chessforge.training_plan"` with integer `schema_version: 1`. The program defines `name`, `objective`, `rationale`, `start_date`, `end_date` and `phases`. Its optional or null `campaign_id` references the currently active campaign. A phase has `name`, `objective`, `start_date`, `end_date` and `weeks`. Each week has `starts_on` and `missions`. Each mission has `day`, `objective` and `exercises`. Array order defines exercise order.

An exercise uses the Planner's `name`, `exercise_type`, `minutes`, `instructions` and `completion_criteria`. Optional fields are `category`, `competency_labels`, `difficulty`, `tool`, `resource_id`, `template_id`, `result_metrics` and `repetition_rules`. A template UUID is provenance. The file's exercise definition and explicit resource UUID are authoritative for that scheduled snapshot. A template's current fields are never copied over the imported definition.

Files are limited to 1 MiB. The parser rejects malformed UTF-8 JSON, duplicate keys, unexpected fields, wrong document markers and versions, invalid types, invalid calendar dates, and bad UUIDs. The Planner also validates inclusive date ranges, phase and week order, mission placement and uniqueness, non-empty exercise lists, and positive whole-minute durations. A mission must fit the current recurring daily limit on a training day. A v1 file cannot carry a budget override. A plan may leave training dates unscheduled. An import never changes availability.

Referenced resources must exist and be non-archived, available or explicitly confirmed, and accessible to the user. An unknown resource requires a separate checkbox for every scheduled exercise using it. Missing, archived, unavailable and no-access resources block the file. Template references must exist and be non-archived. The backend assigns all new IDs. File payloads have no approval fields and a submitted confirmation flag is rejected.

## Local API and Persistence

| Endpoint | Contract |
| --- | --- |
| `GET /api/planner/training-context` | Returns the versioned UTF-8 context JSON as an attachment. |
| `POST /api/planner/imports/preview` | Reads the raw plan JSON. Produces a read-only preview and a token, or errors with JSON Pointer paths. HTTP 413 indicates an oversized file. HTTP 422 indicates invalid content. |
| `POST /api/planner/imports/commit` | Accepts `{"token":"<preview UUID>","confirmations":["<assignment JSON Pointer>"]}`. The confirmation list must exactly match all requested paths. HTTP 201 returns the saved inactive program. HTTP 409 requires renewed preview or approval. |

The server holds up to 32 previews in memory for up to 15 minutes. Restart, expiry or eviction requires a new preview. The token binds the document, assignment-specific confirmation paths, current recurring schedule, associated campaign and referenced library and template records. Commit verifies those records and reuses the Planner validation and write transaction. Changing relevant saved context after a preview requires approval of a new preview. Successful saves record a receipt in SQLite for idempotent retry, including across restart. Previewing a file again creates a distinct token for a deliberate new import.

Migration `0005_plan_import` adds a separate rationale field to plan versions and a committed import receipt table. Program objective and rationale are saved separately. Receipt and complete plan commit atomically. Training execution and later workflow semantics remain **TBD**.

## Manual Acceptance Checklist

Use an isolated demonstration profile with Wednesday available for 30 minutes and keep a previously active program for the final preservation check.

| Check | Expected result |
| --- | --- |
| Download context | The filename contains the UTC date. The document matches context v2 and reflects saved values, current eligibility, and active program metadata. |
| Preview the example plan | The preview shows a 15-minute mission and a 30-minute weekly budget. The program list remains unchanged. |
| Cancel a valid preview | The editor closes and no new program appears. |
| Try a malformed or mismatched file | Errors name the affected field or assignment and approval is unavailable. |
| Add one unknown resource to two exercises | Two confirmations appear. Approving just one keeps the save button disabled. |
| Try an archived resource, rest day or excess minutes | Preview blocks approval and identifies the offending mission or exercise. |
| Change a referenced resource or the saved schedule in another tab after preview | Approval reports a stale preview. A fresh preview uses the new saved context. |
| Approve twice or retry the same commit | One inactive program is added and the editor opens it. A separately previewed and approved import can create another program. |
| Verify preservation | The prior active program stays active. Imported objective, rationale, exercise order and exercise definitions remain after reload. |
| Move a saved mission linked to an unavailable resource | Moving is rejected. An unchanged assignment remains editable with a warning. |
| Move an adjusted mission to another rest day | The previous override does not carry over. A new adjustment approved for the destination date allows the save. |
| Move a mission whose unknown resource was previously confirmed | Access must be confirmed again for the destination date. Editing the existing assignment in place keeps its confirmation. |
