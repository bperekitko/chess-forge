import { request } from "../game-sources/api";

export interface Uncertainty {
  interval: [number, number] | null;
  degenerate: boolean;
}

export interface Metric {
  value: number | null;
  numerator?: number | null;
  denominator: number;
  games: number;
  supported: boolean;
  uncertainty?: Uncertainty | null;
  unknown_outcomes?: number;
  no_observed_loss?: boolean;
  observable_bounds?: [number | null, number | null];
  no_observed_variation?: boolean;
  comparison?: {
    delta: number | null;
    status: string;
    direction: "increase" | "decrease" | null;
    game_uncertainty: Uncertainty | null;
    session_uncertainty: Uncertainty | null;
  };
}

export type Counts = Record<string, number>;
export interface Profile {
  identity: unknown[];
  games: number;
  attained_depths?: number[];
}

export interface Cohort {
  id: string;
  dimensions: {
    provider: string;
    setting: string;
    category: string | null;
    control: string | null;
    rated: boolean | null;
    variant: string | null;
    start_type: string | null;
  };
  population: number;
  profiles: Record<string, Profile>;
}

interface Anchor {
  status?: string;
  eligibility?: string;
  outcome?: string;
  ply?: number;
  first_ply?: number | null;
  crossing_ply?: number | null;
  earlier_gap?: boolean;
  position_index?: number;
}

interface Opening {
  checkpoints: Record<string, Anchor>;
  first_error: Anchor;
}

interface Rating {
  game_id: string;
  date: string;
  rating: number;
}

export interface GameRecord {
  id: string;
  white_name: string | null;
  black_name: string | null;
  date: string | null;
  color: string;
  result: string | null;
  termination: string | null;
  contributions: Record<string, [number, number]>;
}

export interface Game extends GameRecord {
  top_loss_rank: number | null;
  clock_contrast_decisions?: number;
  run_id: string | null;
  coverage: Counts;
  unknown_outcomes: Counts;
  episodes: Record<string, Anchor>;
  phase_opening: Opening;
  time_coverage: { coverage: Counts; exclusions: Counts } | null;
}

interface Quality {
  loss: Metric;
  preliminary_major: Metric;
  coverage: Counts;
}

interface Contrast {
  adjusted: number | null;
  unadjusted: number | null;
  supported: boolean;
  sides: { rapid: { common: Metric }; intermediate: { common: Metric } };
  strata: { phase: string; before_state: string; common: boolean }[];
  uncertainty: { adjusted: Uncertainty; unadjusted: Uncertainty } | null;
  interpretation: string;
}

export interface WindowReport {
  population: number;
  analyzed_games: number;
  games: Game[];
  coverage: Counts;
  metrics: Record<string, Metric>;
  rating: {
    observations: Rating[];
    endpoints: [Rating, Rating] | null;
    delta: number | null;
    missing_rating: number;
    undated_rating: number;
  };
  phase_analytics: {
    opening_snapshots: Record<string, Metric & { coverage: Counts }>;
    first_opening_error: { rate: Metric; median_full_move: Metric };
    paired_snapshot_change: Metric;
    phases: Record<string, Quality>;
    endgame_material: Record<string, (Quality & { material: unknown[][] })[]>;
  };
  time_analytics: {
    status: string;
    coverage: Counts;
    first_exclusions: Counts;
    means: Record<string, Metric>;
    frequencies: Record<string, Metric>;
    rapid_vs_intermediate: Record<
      string,
      { loss: Contrast; preliminary_major: Contrast }
    >;
  };
}

interface Mix {
  population: number;
  analyzed_games: number;
  color: Counts;
  opponent_band: Counts;
  mean_opponent_gap: number | null;
}

export interface SourceWindow {
  population: number;
  games: (GameRecord & { cohort: string; viewer_url: string })[];
  metrics: Record<string, Metric>;
  ratings: Record<string, WindowReport["rating"]>;
}

export interface Report {
  status: string;
  version: string;
  cohorts: Record<string, Cohort>;
  selected_profile: string | null;
  selected_cohort?: string;
  selected_depth?: number | null;
  source_results?: { current: SourceWindow; prior?: SourceWindow };
  coverage: Counts;
  period: {
    since: string | null;
    until: string | null;
    prior_since: string | null;
  };
  method: {
    game_floor: number;
    points_per_expectation: number;
    move_floor: number;
    replicates: number;
    session_minutes: number;
  };
  manifest_id?: string;
  current?: WindowReport;
  prior?: WindowReport | null;
  comparison?: {
    comparable_metadata: boolean;
    current_mix: Mix;
    prior_mix: Mix;
    rating_delta_difference: number | null;
  } | null;
}

interface Decision {
  ply: number;
  viewer_url: string;
  notation: string | null;
}

export interface Move extends Decision {
  loss: number | null;
  before: [number, string] | null;
  after: [number, string] | null;
  label: string | null;
  verified_label: string | null;
  status: string | null;
  metrics: string[];
  phase_strata: string[];
  standard_exclusion: string | null;
  concentration_top: boolean;
}

export interface Clock extends Decision {
  debit_ms: number | null;
  previous_canonical_ms: number | null;
  canonical_ms: number | null;
  band: string;
  pressure: string;
  phase: string;
  position_state: string;
  standard_loss: number | null;
  preliminary_label: string | null;
  critical_flags: unknown[];
  exclusions: string[];
}

export interface GameEvidence {
  evidence: {
    viewer_url: string;
    moves: Move[];
    time_analytics: { records: Clock[] } | null;
    phase_opening: Opening;
    standard_position_indexes: [number, string][];
    line_ranks: Record<string, number[]>;
    reuse: Record<string, unknown>;
    provider_results: unknown;
    provider_winner: unknown;
  };
}

const path = "/api/analysis/performance";

export function readPerformance(search: string, signal: AbortSignal) {
  return request<Report>(
    path + "?dashboard=true" + (search ? `&${search}` : ""),
    { signal, timeoutMs: 120_000 },
  );
}

export function readEvidence(
  manifest: string,
  game: string,
  signal: AbortSignal,
) {
  return request<GameEvidence>(
    `${path}/evidence/${encodeURIComponent(manifest)}/${encodeURIComponent(game)}`,
    { signal },
  );
}
