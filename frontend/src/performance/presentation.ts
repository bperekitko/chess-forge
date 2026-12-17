import type { Cohort, Metric, Uncertainty, WindowReport } from "./api";

export interface Measure {
  key: string;
  title: string;
  unit: string;
  description: string;
  tone?: "adverse" | "review" | "favorable";
  counts?: boolean;
}

export const overview: Measure[] = [
  {
    key: "loss",
    title: "Move quality",
    unit: "pp",
    description:
      "Mean expected score lost per eligible move. Engine expectation describes the position.",
  },
  {
    key: "preliminary_major",
    title: "Major errors",
    unit: "%",
    tone: "adverse",
    counts: true,
    description:
      "Preliminary Mistake and Blunder labels. Targeted verification has its own sample.",
  },
  {
    key: "concentration",
    title: "Error concentration",
    unit: "%",
    tone: "review",
    description:
      "Share of total expected loss from the highest-loss 10% of eligible moves.",
  },
  {
    key: "converted",
    title: "Conversion",
    unit: "%",
    counts: true,
    description: "Observed wins after the first eligible advantage.",
  },
];

export const outcomes: Measure[] = [
  overview[3],
  {
    key: "recovered",
    title: "Defensive recovery",
    unit: "%",
    counts: true,
    description:
      "Observed return to at least 50% expectation. Opponent decisions can contribute.",
  },
  {
    key: "missed",
    title: "Missed opportunities",
    unit: "%",
    tone: "adverse",
    counts: true,
    description:
      "Known-outcome opportunities with a significant expectation loss.",
  },
];

export const phaseCards: Measure[] = [
  {
    key: "first_error_rate",
    title: "First opening error",
    unit: "%",
    tone: "adverse",
    counts: true,
    description:
      "First significant loss in the initial opening segment, with an eligible prefix.",
  },
  {
    key: "first_error_median",
    title: "Typical first error",
    unit: "",
    description:
      "Median full-move number among first significant opening errors.",
  },
  {
    key: "snapshot_change",
    title: "Opening checkpoints",
    unit: "pp",
    tone: "review",
    description: "Move 15 minus move 10 on games with both positions eligible.",
  },
  {
    key: "phase:endgame:loss",
    title: "Endgame quality",
    unit: "pp",
    description: "Mean expected loss for moves starting in the Endgame phase.",
  },
];

export const clockCards: Measure[] = [
  {
    key: "time:debit_seconds",
    title: "Recorded clock debit",
    unit: "s",
    description:
      "Mean nominal decrease between eligible same-side clock readings.",
  },
  {
    key: "clock_coverage",
    title: "Clock coverage",
    unit: "%",
    counts: true,
    description:
      "Share of recorded player decisions with eligible archive debits.",
  },
  {
    key: "clock_contrast",
    title: "Rapid vs intermediate",
    unit: "pp",
    description:
      "Adjusted difference in expected loss on common phase and position-state support. Observed association only.",
  },
  {
    key: "full_phase_shares",
    title: "Full-game phase shares",
    unit: "%",
    description: "Phase shares are deferred under the approved clock scope.",
  },
];

export const competitive: Measure[] = [
  {
    key: "population",
    title: "Games",
    unit: "",
    description:
      "Canonical games in the selected window, independent of engine coverage.",
  },
  outcomes[0],
  outcomes[1],
  {
    key: "time_forfeit",
    title: "Time losses",
    unit: "",
    tone: "adverse",
    counts: true,
    description:
      "Confirmed player losses on time, with source-corroborated termination.",
  },
];

export function metric(window: WindowReport, key: string): Metric | undefined {
  const phase = window.phase_analytics;
  const time = window.time_analytics;
  const coverage = time.coverage;
  if (key === "population")
    return {
      value: window.population,
      denominator: window.population,
      games: window.population,
      supported: true,
    };
  if (key === "clock_coverage")
    return {
      value: coverage.decisions
        ? (100 * coverage.eligible_debits) / coverage.decisions
        : null,
      numerator: coverage.eligible_debits,
      denominator: coverage.decisions,
      games: coverage.archive_games,
      supported: true,
    };
  if (key === "full_phase_shares")
    return {
      value: null,
      denominator: coverage.full_clock_and_phase_games,
      games: coverage.full_clock_and_phase_games,
      supported: false,
    };
  if (key === "clock_contrast") {
    const contrast = time.rapid_vs_intermediate.overall.loss;
    return {
      value: contrast.adjusted,
      denominator:
        contrast.sides.rapid.common.denominator +
        contrast.sides.intermediate.common.denominator,
      games: 0,
      supported: contrast.supported,
      uncertainty: contrast.uncertainty?.adjusted,
    };
  }
  if (key === "snapshot_change") return phase.paired_snapshot_change;
  if (key === "first_error_rate") return phase.first_opening_error.rate;
  if (key === "first_error_median")
    return phase.first_opening_error.median_full_move;
  if (key.startsWith("snapshot_")) return phase.opening_snapshots[key.slice(9)];
  if (key.startsWith("phase:")) {
    const [, name, kind] = key.split(":");
    return kind === "loss"
      ? phase.phases[name]?.loss
      : phase.phases[name]?.preliminary_major;
  }
  if (key.startsWith("material:")) {
    const [, kind, index] = key.split(":");
    return phase.endgame_material[kind]?.[Number(index)]?.loss;
  }
  if (key.startsWith("time:"))
    return time.means[key.slice(5)] ?? time.frequencies[key.slice(5)];
  return window.metrics[key];
}

export const number = new Intl.NumberFormat("en", { maximumFractionDigits: 2 })
  .format;

export function valueText(
  value: number | null | undefined,
  unit: string,
  signed = false,
) {
  if (value == null) return "—";
  return `${signed && value > 0 ? "+" : ""}${number(value)}${unit === "%" ? "%" : unit ? ` ${unit}` : ""}`;
}

export function displayValue(measure: Measure, value: Metric | undefined) {
  if (measure.key === "time_forfeit")
    return valueText(value?.denominator ? value.numerator : null, "");
  return valueText(
    value?.value,
    measure.unit,
    ["snapshot_change", "clock_contrast"].includes(measure.key),
  );
}

export function intervalText(
  uncertainty: Uncertainty | null | undefined,
  unit: string,
) {
  if (!uncertainty?.interval) return "Interval unavailable";
  if (uncertainty.degenerate) return "No observed variation in resamples";
  return uncertainty.interval.map((v) => valueText(v, unit)).join(" to ");
}

export const readable = (key: string) => key.replaceAll("_", " ");
export const providerName = (key: string) =>
  ({ chess_com: "Chess.com", lichess: "Lichess", pgn: "PGN" })[key] ?? key;

export function cohortName({ dimensions: d }: Cohort) {
  const control = d.control?.match(/^(\d+)(?:\+(\d+))?$/);
  const time = control
    ? `${Number(control[1]) / 60}+${control[2] ?? "0"}`
    : d.control;
  return [
    providerName(d.provider),
    d.setting === "unknown" ? "Unknown setting" : d.setting,
    d.rated == null ? "Unknown rating status" : d.rated ? "Rated" : "Unrated",
    d.category ?? "Unknown category",
    time ?? "Unknown control",
    d.variant ?? "Unknown variant",
    d.start_type ?? "Unknown start",
  ].join(" · ");
}

export const comparisonStatus: Record<string, string> = {
  insufficient_support: "Insufficient evidence for a trend",
  unknown_metadata: "Cohort metadata is insufficient for a trend",
  uncertain_direction: "Direction uncertain",
  review_composition_or_coverage: "Review changes in coverage or composition",
  supported_direction: "Supported direction",
};
