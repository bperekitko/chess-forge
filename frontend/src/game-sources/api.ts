export const providers = ["chess-com", "lichess"] as const;
export type Provider = (typeof providers)[number];
export type Color = "white" | "black";
export type Encoding = "utf-8" | "windows-1252" | "iso-8859-1";

export const providerName = {
  "chess-com": "Chess.com",
  chess_com: "Chess.com",
  lichess: "Lichess",
  pgn: "PGN",
} as const;

export interface Limits {
  max_files: number;
  max_file_bytes: number;
  max_batch_bytes: number;
  max_games: number;
  encodings: Encoding[];
}

export interface Summary {
  total: number;
  providers: Record<"chess_com" | "lichess" | "pgn", number>;
  revision: string;
  pgn_limits: Limits;
}

export type SyncStatus =
  | "idle"
  | "running"
  | "completed"
  | "interrupted"
  | "retry"
  | "failed"
  | "reconfirmation_required";

export interface Filters {
  count: number;
  time_class: string | null;
  rating: "rated" | "unrated" | "any";
  since: string | null;
  until: string | null;
  startup: boolean;
}

interface RecordMessage {
  month?: string;
  record: number;
  external_id: string | null;
  reason: string;
}

export interface Account {
  generation: string;
  username: string;
  filters: Filters;
  state: {
    status: SyncStatus;
    started_at: number | null;
    finished_at: number | null;
    succeeded_at: number | null;
    retry_at: number | null;
    failure_count: number;
    error: string | null;
    current_month?: string | null;
    cursor_ms?: number | null;
    history_cursor_ms?: number | null;
    progress: {
      imported: number;
      linked: number;
      duplicate: number;
      review: number;
      suppressed: number;
      malformed: number;
      unsupported: number;
      warnings: number;
      archives_checked?: number;
      scanned?: number;
      errors: RecordMessage[];
      record_warnings: RecordMessage[];
    };
  };
}

export interface SourceStatus {
  suggested_username?: string | null;
  account: Account | null;
  pending_reviews: number;
  suppressed_games: number;
}

export interface GameEvidence {
  white: string | null;
  black: string | null;
  played_on: string | null;
  result: string | null;
}

export interface Candidate extends GameEvidence {
  game_id: string;
  started_at_ms: number | null;
  user_color: Color | null;
}

export interface PGNCandidate extends Candidate {
  pending: boolean;
  conflicts: string[];
  identity_conflicts: string[];
}

export interface OnlineCandidate extends Candidate {
  primary_provider: "chess_com" | "lichess" | "pgn";
  verified_url: boolean;
  blockers: string[];
  metadata_conflicts: string[];
  can_link: boolean;
}

export interface Review extends GameEvidence {
  id: string;
  external_id: string;
  reason:
    | "ambiguous"
    | "metadata_conflict"
    | "identity_conflict"
    | "provider_conflict";
  original_pgn: string | null;
  note: string | null;
  provider_metadata: Record<string, unknown> | null;
  can_keep_separate: boolean | null;
  candidates: OnlineCandidate[];
}

export interface Suppression {
  external_id: string;
  username: string | null;
  deleted_at: number;
  month?: string | null;
  player_id?: string | null;
}

export type GameStatus =
  | "new"
  | "duplicate"
  | "ambiguous"
  | "conflict"
  | "error"
  | "created"
  | "merged"
  | "skipped";

export interface PGNGame extends GameEvidence {
  entry_id: string;
  ordinal: number;
  status: GameStatus;
  ply_count: number | null;
  suggested_color: Color | null;
  game_id: string | null;
  candidates: PGNCandidate[];
  candidates_limited: boolean;
  errors: string[];
  warnings: string[];
}

export interface ImportResult {
  token: string;
  counts: Record<GameStatus, number>;
  file_errors: number;
  files: {
    file_number: number;
    name: string;
    encoding: Encoding;
    file_error: string | null;
    games: PGNGame[];
  }[];
}

export interface Preview extends ImportResult {
  expires_in_seconds: number;
}

export class RequestError extends Error {
  constructor(
    public status: number,
    message: string,
    public retryAt?: number,
    public code?: string,
  ) {
    super(message);
  }
}

export function message(error: unknown) {
  return error instanceof Error
    ? error.message
    : "The request failed. Try again.";
}

export const READ_TIMEOUT_MS = 10_000;
export const WRITE_TIMEOUT_MS = 30_000;
export const RESTORE_TIMEOUT_MS = 60_000;

export function uncertainWrite(error: unknown) {
  return (
    !(error instanceof RequestError) ||
    error.status === 0 ||
    error.status === 408 ||
    error.status >= 500
  );
}

async function responseError(response: Response, signal: AbortSignal) {
  const { detail } = (await response.json().catch(() => ({}))) as {
    detail?: unknown;
  };
  if (signal.aborted) throw signal.reason;
  if (typeof detail === "string")
    return new RequestError(response.status, detail);
  if (Array.isArray(detail)) {
    const validation = detail
      .map((entry: { msg?: string }) => entry?.msg)
      .filter(Boolean);
    if (validation.length)
      return new RequestError(response.status, validation.join(" "));
  }
  if (
    detail &&
    typeof detail === "object" &&
    "message" in detail &&
    typeof detail.message === "string"
  ) {
    const retryAt =
      "retry_at" in detail && typeof detail.retry_at === "number"
        ? detail.retry_at
        : undefined;
    return new RequestError(
      response.status,
      detail.message,
      retryAt,
      "code" in detail && typeof detail.code === "string"
        ? detail.code
        : undefined,
    );
  }
  return new RequestError(
    response.status,
    `Request failed (${response.status}). Try again.`,
  );
}

export async function request<T>(
  path: string,
  options: {
    method?: string;
    body?: unknown;
    signal?: AbortSignal;
    timeoutMs?: number;
  } = {},
): Promise<T> {
  const {
    method = "GET",
    body,
    signal,
    timeoutMs = method === "GET" ? READ_TIMEOUT_MS : WRITE_TIMEOUT_MS,
  } = options;
  if (signal?.aborted) throw signal.reason;

  const abort = new AbortController();
  const cancel = () => abort.abort(signal?.reason);
  signal?.addEventListener("abort", cancel, { once: true });
  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    abort.abort();
  }, timeoutMs);

  try {
    const response = await fetch(path, {
      method,
      signal: abort.signal,
      cache: "no-store",
      ...(body === undefined
        ? {}
        : {
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          }),
    });
    if (!response.ok) throw await responseError(response, abort.signal);
    // Keep the deadline active while the browser is still receiving the body.
    return response.status === 204
      ? (undefined as T)
      : ((await response.json()) as T);
  } catch (error) {
    if (signal?.aborted) throw error;
    if (timedOut) {
      throw new RequestError(
        0,
        "The request timed out. Check the local connection and try again.",
      );
    }
    if (error instanceof RequestError) throw error;
    throw new RequestError(
      0,
      "The local connection or response was interrupted. Check the connection and try again.",
    );
  } finally {
    clearTimeout(timer);
    signal?.removeEventListener("abort", cancel);
  }
}

export const sourcePath = (provider: Provider, path = "") =>
  `/api/game-sources/${provider}${path}`;
export const pgnPath = "/api/games/imports/pgn";
export const summaryPath = "/api/games/summary";
