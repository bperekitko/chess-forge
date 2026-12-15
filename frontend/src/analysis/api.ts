import { request, type Summary } from "../game-sources/api";

export interface GameIdentity {
  white_name: string | null;
  black_name: string | null;
  played_on: string | null;
}

export type Coverage = "without_analysis" | "partial" | "eligible";

export interface RecentGame extends GameIdentity {
  id: string;
  user_color: "white" | "black";
  white_rating: number | null;
  black_rating: number | null;
  provider: keyof Summary["providers"];
  result: string | null;
  time_control: string | null;
  coverage: Coverage;
  has_job: boolean;
}

export interface Corpus {
  total: number;
  excluded: number;
  providers: Summary["providers"];
  without_analysis: number;
  partial: number;
  eligible: number;
  recent: RecentGame[];
}

export type Status =
  "queued" | "running" | "paused" | "completed" | "failed" | "cancelled";
export type Action =
  "pause" | "resume" | "cancel" | "retry" | "reanalyze" | "priority";
export interface TimeRange {
  low_ms: number;
  high_ms: number;
}
interface Estimate {
  active: TimeRange | null;
  elapsed: TimeRange | null;
}
export interface Progress {
  completed: number;
  total: number | null;
}

export interface QueueStatus {
  paused: boolean;
  counts: Record<Status, number>;
  eta: Estimate;
}

interface PhaseTiming {
  search_ms: number;
  reuse_ms: number;
  database_ms: number;
  processing_ms: number;
}

export interface Job {
  sequence: number;
  run: {
    id: string;
    game_id: string;
    failure: string | null;
    incomplete_reason: string | null;
  };
  game: GameIdentity;
  status: Status;
  priority: number;
  reason: string | null;
  progress: {
    phase?: "standard" | "critical" | "finished";
    standard: Progress;
    critical: Progress | null;
  };
  performance: Record<
    "standard" | "critical",
    PhaseTiming & { interrupted: PhaseTiming }
  > & { waiting_ms: number };
  eta: Estimate;
}

export const PAGE_SIZE = 10;
const jobsPath = "/api/analysis/jobs";

export function readOverview(
  after: number,
  activeOnly: boolean,
  signal: AbortSignal,
) {
  return Promise.all([
    request<Corpus>("/api/analysis/overview", { signal }),
    request<QueueStatus>(jobsPath + "/status", { signal }),
    request<Job[]>(
      `${jobsPath}?after=${after}&limit=${PAGE_SIZE + 1}&active_only=${activeOnly}`,
      { signal },
    ),
  ]);
}

export type Command =
  | { paused: boolean }
  | { gameId: string }
  | { runId: string; action: Action; priority?: number };

export function readAnalysisJob(runId: string, signal: AbortSignal) {
  return request<Job>(`${jobsPath}/${runId}`, { signal });
}

export function applyCommand(
  command: Exclude<Command, { paused: boolean }>,
  signal: AbortSignal,
): Promise<Job>;
export function applyCommand(
  command: Command,
  signal: AbortSignal,
): Promise<Job | QueueStatus>;
export function applyCommand(command: Command, signal: AbortSignal) {
  if ("paused" in command) {
    return request<QueueStatus>(jobsPath + "/status", {
      method: "PATCH",
      body: command,
      signal,
    });
  }
  if ("gameId" in command) {
    return request<Job>(jobsPath + "/standard", {
      method: "POST",
      body: { game_id: command.gameId },
      signal,
    });
  }
  const { runId, ...body } = command;
  return request<Job>(`${jobsPath}/${runId}`, {
    method: "PATCH",
    body,
    signal,
  });
}

export const coverageLabels: Record<Coverage, string> = {
  without_analysis: "Without analysis",
  partial: "Partial evidence",
  eligible: "Fully analyzed",
};

export interface LibraryGame extends Omit<RecentGame, "has_job"> {
  providers: RecentGame["provider"][];
  active_job: "queued" | "running" | "paused" | null;
  has_completed_run: boolean;
  included_in_diagnostics: boolean;
}

export interface LibraryPage {
  games: LibraryGame[];
  total: number;
}

export function readLibrary(query: string, signal: AbortSignal) {
  return request<LibraryPage>(`/api/games?${query}`, { signal });
}

export function analyzeGames(games: LibraryGame[]) {
  return request<Job[]>(jobsPath + "/standard/batch", {
    method: "POST",
    body: games.map((game) => ({
      game_id: game.id,
      fresh: game.has_completed_run,
    })),
  });
}

export function setDiagnosticInclusion(game: LibraryGame) {
  return request<void>(`/api/games/${game.id}/diagnostics`, {
    method: "PATCH",
    body: { included: !game.included_in_diagnostics },
  });
}

export function gameHref(gameId: string) {
  return `/analysis/games/${encodeURIComponent(gameId)}`;
}
