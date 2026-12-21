# Onboarding and Local Configuration

Stage 08.3 implements the approved four-step flow and editable settings. On a new installation, any workspace route shows onboarding after the API confirms that no completed configuration exists. A failed read offers a retry. The wizard keeps its draft while navigating between steps and after a save error. D4.4 shows progress above the current form, focuses each new heading and moves focus to the first invalid field or schedule group on a failed Continue. Campaign fields are displayed on opt-in, and skipping keeps the campaign optional. The final confirmation is explicit. While the request is pending, the form announces saving and blocks duplicate submission. A conflict offers **Open saved setup**. A successful save or opening the saved setup takes the user to Overview.

Settings edits are debounced by 350 ms and sent one at a time. Any edits made during a request remain in the draft and are sent against the newly saved revision. A stale revision reports a conflict and leaves the draft visible. The user can discard that draft and load the saved settings. After other failures the user can retry. Drafts are held in memory until saved. In D4.3, the save strip remains visible when editing lower sections. Invalid fields identify their errors, and the strip announces validation, failed saves and conflicts. On Overview, the app displays the saved profile, schedule budget and active campaign when present.

## Validation

| Field | Rule |
| --- | --- |
| Display name | Required. Trim surrounding whitespace, then accept 1–80 characters. |
| Chess.com username | Optional. After trimming, accept 1–64 ASCII letters, digits, hyphens or underscores. The value is local and unverified. |
| Current rating | Optional integer from 1 to 9999. An omitted value is stored as NULL. |
| Training days | One to seven distinct named weekdays. Any combination is accepted and displayed in Monday-to-Sunday order. |
| Session duration | Whole minutes from 1 to 1440. Weekly budget is the number of selected days multiplied by the duration. |
| Campaign goal | Required for an enabled campaign. Trim surrounding whitespace, then accept 1–240 characters. |
| Target date | Required for an enabled campaign. Accept a valid calendar date in YYYY-MM-DD format, including an existing past date. |
| Preferred time control | Required for an enabled campaign. Trim surrounding whitespace, then accept 1–40 characters of free text. |

Omitting a campaign supports general chess improvement. The duration range bounds a single day. It does not impose a training budget or methodology. The saved rating is self-reported, and time control is descriptive text. Opening Overview with a saved Chess.com profile username fetches the latest Rapid rating available from the public Player Stats API. If the rating is unavailable, Overview uses the saved manual rating when present. The lookup does not modify the local profile or require game import. [Chess.com Player Stats](https://www.chess.com/news/view/published-data-api#pubapi-endpoint-player-stats) Schema rules for training plans and campaign progression belong to later stages.

## Local REST API

All endpoints are same-origin and retain the existing Host, Origin and Fetch Metadata protections. The browser does not need external network access.

| Method and path | Behavior |
| --- | --- |
| GET `/api/configuration` | Returns `{"configuration": null}` for incomplete setup or a saved configuration including its revision. |
| GET `/api/configuration/chess-com-rating` | Returns the saved profile username and the Chess.com Rapid rating, or a null rating when unavailable. |
| POST `/api/configuration` | Accepts `profile`, `schedule` and an optional `campaign` in one transaction. Returns the saved configuration. An identical retry returns the saved values. A different request after completion returns 409. |
| PUT `/api/configuration` | Accepts the same configuration with the last saved `revision`. Atomically advances the revision and updates the configuration. Returns 409 if the revision is stale. |

Profile keys are `display_name`, `chess_com_username` and `rating`. Schedule keys are `days` and `session_minutes`. An active campaign uses `goal`, `target_date` and `time_control`. Optional values use JSON null. Invalid input returns HTTP 422. Local database failures return HTTP 503. Disabling a campaign retains its stored row and identity with an inactive flag. Setup data and API schema are detailed further in [Data Model](DATA_MODEL.md#stage-083-configuration-schema).
