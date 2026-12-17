# Training Library

Stage 08.4.1 implements the Approved basic library in [MVP 0.1](MVP.md). The user accepted this stage after code review and nine manual checks. The Library workspace is available after onboarding and uses the local database for browsing, searching, filtering, and managing resources. It requires no library setup or remote account connection.

The D4.2 category grid derives its counts from the active catalogue. The resource browser keeps search and category selection visible, with type, availability and provider access model in **More filters**. Each result identifies effective availability and shows the provider's access model and the user's access or ownership. The resource editor groups those preferences, with level, difficulty and competency labels under **Additional resource details**. See the [D4.2 manual acceptance checklist](UI_UX_AUDIT.md#d42-manual-acceptance-checklist).

## Resource records

The seven resource types are training platform, book, course, personal material, training position, local tool, and video. A stable UUID identifies each record. The definition holds the name, description, type, training category, competency labels, recommended player level, material difficulty, external URL, textual reference, access model, origin, and archive state. Player level and difficulty are descriptive fields. Competency labels are plain text.

Availability and access or ownership are recorded separately in `resource_access`. The user can set availability to available, unavailable, or unknown. Access status is unknown, has access, owned, or no access. No access makes the resource unavailable for display and availability filtering. An unknown value means the user has not supplied that information. The provider's access model is independent: free, partially free, paid, or unspecified.

Both built-in and personal entries can be edited. Archiving retains the definition, UUID, and preferences and removes the entry from active listings. An explicit archived view supports inspection. UUID lookups continue to work after archive. Restoration and permanent deletion are outside this stage. Planner and v1 training-plan import reference resources through their stable UUIDs. Import eligibility is defined in [Training Plan Import](TRAINING_PLAN_IMPORT.md).

## Built-in catalogue

The catalogue ships with the app and is seeded after startup migration. It uses fixed UUIDs. Repeat startup inserts missing rows in a single transaction and leaves existing definitions, archive state, and access settings intact. The two free Lichess entries are available by default. Entries with limited free access and optional purchases start with unknown user availability. Provider accounts, tier limits, and purchases are managed on the external sites.

| Resource | UUID | Access model and official source |
| --- | --- | --- |
| [Lichess Puzzles](https://lichess.org/training) | `03319b77-a09e-5b3b-b6d5-993c019e6b30` | Free tactical puzzles. [Lichess features](https://lichess.org/features) |
| [Lichess Practice](https://lichess.org/practice) | `820585ee-bde8-5a75-837a-7f03c69b051b` | Free interactive checkmates, tactics, and endgames. [Lichess features](https://lichess.org/features) |
| [Chess.com Puzzles](https://www.chess.com/puzzles) | `4a64ad8f-1731-5776-8cee-e10f0ef1fea7` | Basic membership offers limited puzzle access. Premium expands access. [Puzzle access](https://support.chess.com/en/articles/8608686-how-do-puzzles-work-on-chess-com) |
| [Chess.com Lessons](https://www.chess.com/lessons) | `0010f68c-ea9f-55e1-9627-a3424f21aced` | Basic membership offers a limited lesson selection. Premium expands access. [Lesson access](https://support.chess.com/en/articles/8609703-how-do-lessons-work-on-chess-com) |
| [ChessTempo](https://chesstempo.com/) | `f99e6e6b-80c8-569f-ab72-5b1ba9eea279` | Free training features and optional paid tiers. [ChessTempo memberships](https://mobileapp.chesstempo.com/memberships/) |
| [Chessable](https://www.chess.com/courses) | `5f45b312-f09c-5a15-a8f7-dcf4d196eb5e` | Chessable courses via the official Chess.com Courses catalogue, which includes free starter material and paid courses. [Chess.com Courses announcement](https://www.chess.com/news/view/announcing-courses) |

The catalogue performs no live requests. Opening an external link is a user action and may require internet access and an account or subscription. Text references remain plain text and can describe local tools or training positions.

## Validation

- Name (1–120 characters) and resource type are required. Optional text is trimmed and blank values are stored as null.
- Category, recommended level, and difficulty accept up to 80 characters each. Descriptions accept 2,000 characters and textual references accept 500.
- Up to 20 competency labels are supported, each 1–80 characters. Commas delimit labels in the editor.
- URLs accept up to 2,048 characters and must be absolute HTTP or HTTPS addresses. Embedded credentials, whitespace within the address, control characters, and backslashes are rejected. The API normalizes valid URLs. The UI opens links in a new tab without opener or referrer. The server never fetches links or executes textual references.
- Origin, archive state, and UUID are server-owned. A normal edit retains the UUID and origin. An archive request can be repeated safely.

## Local API

These endpoints use the existing same-origin localhost protections and `Cache-Control: no-store`. Invalid input returns 422, unresolved UUIDs or attempts to edit an archived resource return 404, and local data-store failures return 503.

| Method and path | Behavior |
| --- | --- |
| `GET /api/resources` | List active records. Optional filters: `q` (case-insensitive name substring), `resource_type`, `category` (case-insensitive exact match), `availability` (effective availability), and `access_model`. Set `archived=true` to list archived records only. |
| `GET /api/resources/{id}` | Resolve a stable UUID, including archived records. |
| `POST /api/resources` | Create a personal resource and preferences atomically, returning the saved record with HTTP 201. |
| `PUT /api/resources/{id}` | Replace editable fields of an active resource atomically and return the saved record. |
| `POST /api/resources/{id}/archive` | Archive the record and return HTTP 204. |

See the [SQLite schema and migration](DATA_MODEL.md#stage-0841-training-library-schema). Progress records and the extended catalogue remain future work.

Performance guidance links to the existing Tactical warm-up and Endgame practice templates via `/training?exercise=<template-id>`. The link opens and focuses the saved exercise and shows its current instructions and linked library resource. Archived or unavailable resources have no launch link. See [Dashboard implementation](PERFORMANCE_SPECIFICATION.md#dashboard-implementation--0956).
