import { RequestError, request } from "../game-sources/api";

export const profiles = {
  eco: {
    label: "Eco",
    description: "Low resource usage",
    share: 25,
    hash: 128,
  },
  balanced: {
    label: "Balanced",
    description: "Everyday analysis",
    share: 50,
    hash: 256,
  },
  performance: {
    label: "Performance",
    description: "Higher CPU allocation",
    share: 75,
    hash: 512,
  },
  maximum: {
    label: "Maximum",
    description: "Full available CPU capacity",
    share: 100,
    hash: 1024,
  },
  custom: {
    label: "Custom",
    description: "Manual allocation",
    share: null,
    hash: null,
  },
} as const;
export type Profile = keyof typeof profiles;
export type Preset = Exclude<Profile, "custom">;
export const profileKeys = Object.keys(profiles) as Profile[];
export const presets = profileKeys.filter(
  (profile): profile is Preset => profile !== "custom",
);

export interface Fault {
  code: string;
  message: string;
}

export interface Installation {
  id: string;
  origin: "managed" | "external";
  name: string;
  path: string;
  sha256: string;
  reported_version: string | null;
  release_tag: string | null;
  release_version: string | null;
  variant: string | null;
  asset_sha256: string | null;
  archive_verification: "publisher_sha256" | "unavailable" | "not_applicable";
  needs_validation: boolean;
  installed_at: number | null;
  validated_at: number;
}

export interface Candidate {
  path: string;
  origin: string;
  status: string;
  detail: string | null;
  installation: Installation | null;
}

export interface EngineJob {
  id: string;
  operation: "select" | "install" | "rollback";
  status: "running" | "completed" | "failed" | "interrupted";
  phase: string;
  downloaded_bytes: number;
  total_bytes: number | null;
  code: string | null;
  error: string | null;
}

export interface EngineStatus {
  host: { distribution: string | null; supported: boolean };
  selected: Candidate | null;
  job: EngineJob | null;
}

export interface Release {
  tag: string;
  version: string;
  asset: {
    name: string;
    size: number;
    variant: string;
    archive_verification: "publisher_sha256" | "unavailable";
  } | null;
}

export interface Update {
  release: Release;
  selected_release: string | null;
  update_available: boolean | null;
}

export interface Hardware {
  cpu_model: string | null;
  architecture: string | null;
  physical_cores: number | null;
  logical_threads: number | null;
  affinity_threads: number | null;
  effective_threads: number | null;
  cpu_capacity: number | null;
  ram_total_bytes: number | null;
  ram_available_bytes: number | null;
  effective_ram_total_bytes: number | null;
  effective_ram_available_bytes: number | null;
  ram_utilization_percent: number | null;
  cpu_utilization_percent: number | null;
  cpu_temperature_c: number | null;
}

export interface Values {
  threads: number;
  hash_mib: number;
}

export interface ResourceStatus {
  requested: {
    profile: Profile;
    threads: number | null;
    hash_mib: number | null;
  };
  saved_custom: Values | null;
  resolved: {
    profile: Profile;
    requested: Values;
    effective: Values;
    safe_hash_mib: number;
    adjustments: string[];
  } | null;
  error: Fault | null;
}

export interface BenchmarkJob {
  id: string;
  status: "running" | "completed" | "failed" | "cancelled";
  profile: Preset | null;
  completed_searches: number;
  total_searches: number;
  cooling_down: boolean;
  error: Fault | null;
  thermal: {
    level: "normal" | "warning" | "critical" | "unavailable";
    sensor: string | null;
    temperature_c: number | null;
    warning_c: number | null;
    stop_c: number | null;
    source: string | null;
  };
}

export interface Measurement {
  duration_seconds: number;
  nps: number | null;
  depth: number | null;
  duration_variability_percent: number | null;
  cpu_utilization_percent: number | null;
  peak_engine_memory_bytes: number | null;
  available_memory_bytes: number | null;
  cpu_temperature_c: number | null;
}

export interface BenchmarkView {
  result: {
    id: string;
    engine: Installation;
    measured_at: number;
    methodology_version: number;
    recommendation_policy_version: number;
    depth: number;
    multipv: number;
    positions: string[];
    repetitions: number;
    profiles: Partial<Record<Preset, Measurement>>;
    recommendation_exclusions: Partial<Record<Preset, string>>;
  };
  stale_reasons: string[];
  recommendation: { profile: Preset; explanation: string } | null;
}

export interface Diagnostics {
  state: "idle" | "starting" | "ready" | "analyzing" | "stopping" | "failed";
  engine: Installation | null;
  options: {
    name: string;
    type: string;
    default: string | boolean | number | null;
    min: number | null;
    max: number | null;
    var: string[] | null;
  }[];
  error: Fault | null;
}

export interface AnalysisResult {
  engine: Installation;
  duration_seconds: number;
  lines: {
    centipawns: number | null;
    mate: number | null;
    mate_winner: "white" | "black" | null;
    score_bound: "lower" | "upper" | null;
    pv: string[] | null;
    depth: number | null;
  }[];
}

export function engineRequest<T>(
  path = "",
  options?: Parameters<typeof request<T>>[1],
): Promise<T> {
  return request<T>(`/api/engines${path}`, options);
}

export async function activeBenchmark(signal?: AbortSignal) {
  try {
    return await engineRequest<BenchmarkJob>("/benchmarks/active", { signal });
  } catch (error) {
    if (error instanceof RequestError && error.status === 404) return null;
    throw error;
  }
}

export function structuredFault(error: unknown): Fault {
  return {
    code:
      error instanceof RequestError
        ? (error.code ?? "request_failed")
        : "request_failed",
    message:
      error instanceof Error ? error.message : "The engine request failed.",
  };
}

export const mib = (bytes: number | null) =>
  bytes == null
    ? "Unavailable"
    : `${Math.round(bytes / 2 ** 20).toLocaleString()} MiB`;
export const gib = (bytes: number | null) =>
  bytes == null ? "Unavailable" : `${(bytes / 2 ** 30).toFixed(1)} GiB`;
export const degrees = (temperature: number | null) =>
  temperature == null ? "Unavailable" : `${temperature.toLocaleString()} °C`;
export const percent = (measurement: number | null) =>
  measurement == null ? "Unavailable" : `${measurement.toFixed(1)}%`;
export const words = (value: string) => value.replaceAll("_", " ");
export const profileLabel = (profile: Profile) => profiles[profile].label;
export const measuredDate = (seconds: number) =>
  new Intl.DateTimeFormat("en-GB", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "UTC",
  }).format(new Date(seconds * 1000)) + " UTC";
