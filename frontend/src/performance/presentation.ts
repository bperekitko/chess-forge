import type { Cohort, Metric, SourceWindow, WindowReport } from "./api";

export interface Measure {
  key: string;
  title: string;
  unit?: string;
  caption: string;
  detail?: string;
  tone?: "adverse" | "review" | "favorable";
  count?: boolean;
  source?: boolean;
}

export const loss: Measure = {
  key: "loss",
  title: "Move quality",
  unit: "pp",
  caption: "Mean expected loss per move",
  detail:
    "Average reduction in engine-estimated outcome expectation after eligible decisions. Lower observed loss is preferable.",
};
export const major: Measure = {
  key: "preliminary_major",
  title: "Major errors",
  unit: "%",
  caption: "Classified decisions",
  detail:
    "Mistakes and blunders under the stored preliminary analysis policy. Verification is separate.",
  tone: "adverse",
};
export const concentration: Measure = {
  key: "concentration",
  title: "Error concentration",
  unit: "%",
  caption: "Share of total expected loss",
  detail:
    "Expected loss contributed by the highest-loss 10% of eligible decisions.",
  tone: "review",
};
export const conversion: Measure = {
  key: "converted",
  title: "Advantage conversion",
  unit: "%",
  caption: "Games after advantage",
  detail: "Share of eligible games won after the first observed advantage.",
  tone: "favorable",
};
export const recovery: Measure = {
  key: "recovered",
  title: "Recovered from disadvantage",
  unit: "%",
  caption: "Games after disadvantage",
  detail:
    "Share of eligible games that returned to at least 50% expectation. Opponent decisions can contribute.",
  tone: "favorable",
};
export const missed: Measure = {
  key: "missed",
  title: "Missed opportunities",
  unit: "%",
  caption: "Opportunities with known outcomes",
  detail:
    "Eligible opportunities followed by a significant loss of expectation.",
  tone: "adverse",
};
export const score: Measure = {
  key: "score",
  title: "Game score",
  unit: "%",
  caption: "Games with a valid result",
  detail:
    "A win counts as one point and a draw as half a point. Games without engine analysis are included.",
  source: true,
};
export const first: Measure = {
  key: "first_error_rate",
  title: "First opening error",
  unit: "%",
  caption: "Classifiable opening games",
  detail:
    "First significant loss in the initial opening segment, with a complete eligible prefix.",
  tone: "adverse",
};
export const typical: Measure = {
  key: "first_error_median",
  title: "Typical first error",
  unit: "move",
  caption: "Median full-move number",
};
export const endgame: Measure = {
  key: "phase:endgame:loss",
  title: "Endgame loss",
  unit: "pp",
  caption: "Mean expected loss per endgame move",
};
export const analyzed: Measure = {
  key: "analyzed",
  title: "Analyzed games",
  caption: "Selected compatible analysis group",
};
export const checkpoints: Measure = {
  key: "snapshot_change",
  title: "Paired opening checkpoints",
  unit: "pp",
  caption: "Move 15 minus move 10 on the same games",
};
export const debit: Measure = {
  key: "time:debit_seconds",
  title: "Average clock debit",
  unit: "s",
  caption: "Mean recorded clock decrease",
  detail:
    "Uses eligible pairs of archived clock readings. Recorded debit can include archive quantization, lag and correction uncertainty.",
};
export const clock: Measure = {
  key: "clock_coverage",
  title: "Clock coverage",
  unit: "%",
  caption: "Eligible recorded decisions",
};
export const timeout: Measure = {
  key: "time_forfeit",
  title: "Time losses",
  count: true,
  caption: "Games with known termination",
  detail: "Confirmed player losses on time, corroborated by source outcomes.",
  tone: "adverse",
  source: true,
};
export const timing: Measure = {
  key: "full_phase_shares",
  title: "Full-game phase timing",
  caption: "Unavailable under the approved clock scope",
};
export const contrast: Measure = {
  key: "clock_contrast",
  title: "Rapid vs intermediate",
  unit: "pp",
  caption: "Adjusted difference in expected loss",
  detail:
    "Rapid minus intermediate across shared phase and position-state groups. This describes an association.",
};
export const results: Measure[] = [
  { key: "win", title: "Wins", tone: "favorable" },
  { key: "draw", title: "Draws" },
  { key: "loss_result", title: "Losses", tone: "adverse" },
].map((item) => ({
  ...item,
  count: true,
  caption: "Share of valid results",
  source: true,
})) as Measure[];

export function metric(
  window: WindowReport,
  source: SourceWindow,
  measure: Measure,
): Metric | undefined {
  const { key } = measure;
  if (measure.source) return source.metrics[key];
  const phase = window.phase_analytics;
  const time = window.time_analytics;
  if (key === "analyzed")
    return {
      value: window.analyzed_games,
      denominator: window.population,
      games: window.analyzed_games,
      supported: true,
    };
  if (key === "clock_coverage") {
    const { decisions, eligible_debits, games_with_eligible_debits } =
      time.coverage;
    return {
      value: decisions ? (100 * eligible_debits) / decisions : null,
      numerator: eligible_debits,
      denominator: decisions,
      games: games_with_eligible_debits,
      supported: true,
    };
  }
  if (key === "full_phase_shares") return undefined;
  if (key === "clock_contrast") {
    const association = time.rapid_vs_intermediate.overall.loss;
    return {
      value: association.adjusted,
      denominator:
        association.sides.rapid.common.denominator +
        association.sides.intermediate.common.denominator,
      games: 0,
      supported: association.supported,
      uncertainty: association.uncertainty?.adjusted,
    };
  }
  if (key === "snapshot_change") return phase.paired_snapshot_change;
  if (key === "first_error_rate") return phase.first_opening_error.rate;
  if (key === "first_error_median")
    return phase.first_opening_error.median_full_move;
  if (key === "phase:endgame:loss") return phase.phases.endgame.loss;
  if (key === "time:debit_seconds") return time.means.debit_seconds;
  return window.metrics[key];
}

export const number = new Intl.NumberFormat("en", { maximumFractionDigits: 2 })
  .format;
export function valueText(
  value: number | null | undefined,
  unit = "",
  signed = false,
) {
  if (value == null) return "—";
  return `${signed && value > 0 ? "+" : ""}${number(value)}${unit === "%" ? "%" : unit ? ` ${unit}` : ""}`;
}

export function shownValue(measure: Measure, result: Metric | undefined) {
  return valueText(
    measure.count && result?.denominator ? result.numerator : result?.value,
    measure.unit,
    ["snapshot_change", "clock_contrast"].includes(measure.key),
  );
}

export function sampleText(measure: Measure, result: Metric | undefined) {
  if (
    !result?.denominator ||
    ["analyzed", "first_error_median"].includes(measure.key)
  )
    return measure.caption;
  if (measure.key === "clock_contrast")
    return `${number(result.denominator)} decisions on common support`;
  if (measure.count && measure.key !== "time_forfeit")
    return `${valueText(result.value, "%")} of ${number(result.denominator)} results`;
  if (
    [
      "preliminary_major",
      "converted",
      "recovered",
      "missed",
      "first_error_rate",
      "clock_coverage",
      "time_forfeit",
    ].includes(measure.key)
  ) {
    return `${valueText(result.numerator)} of ${number(result.denominator)} · ${measure.caption.toLowerCase()}`;
  }
  if (measure.source)
    return `${number(result.denominator)} ${measure.caption.toLowerCase()}`;
  return `${measure.caption} · ${number(result.games)} games`;
}

export const readable = (key: string) => key.replaceAll("_", " ");
export const providerName = (key: string) =>
  ({ chess_com: "Chess.com", lichess: "Lichess", pgn: "PGN" })[key] ?? key;

export function cohortName({ dimensions: d }: Cohort) {
  const control = d.control?.match(/^(\d+)(?:\+(\d+))?$/);
  const time = control
    ? `${Number(control[1]) / 60}+${control[2] ?? "0"}`
    : d.control;
  const category = d.category
    ? d.category[0].toUpperCase() + d.category.slice(1)
    : "Unknown category";
  return [
    providerName(d.provider),
    d.rated === true
      ? "Rated"
      : d.rated === false
        ? "Unrated"
        : "Rating status unknown",
    category,
    time ?? "Unknown control",
    d.start_type === "standard" ? null : (d.start_type ?? "Unknown start"),
    d.variant === "standard" ? null : d.variant,
  ]
    .filter(Boolean)
    .join(" ");
}

export const comparisonStatus: Record<string, string> = {
  insufficient_support: "Insufficient evidence for a trend",
  unknown_metadata: "Comparable cohort metadata unavailable",
  uncertain_direction: "Direction uncertain",
  review_composition_or_coverage: "Coverage or composition changed",
  supported_direction: "Supported direction",
};
