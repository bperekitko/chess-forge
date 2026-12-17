import type { Report } from "./api";
import { Evidence, ReportDialog, type OpenGame } from "./Evidence";
import { guidance, linkedExercise } from "./guidance";
import {
  comparisonStatus,
  metric,
  number,
  sampleText,
  shownValue,
  valueText,
  type Measure,
} from "./presentation";

function interval(bounds: [number, number] | null | undefined, unit?: string) {
  return bounds
    ? bounds.map((value) => valueText(value, unit)).join(" to ")
    : "Unavailable";
}

export function MetricDialog({
  report,
  measure,
  ratingCohort,
  openGame,
  reload,
  close,
}: {
  report: Report;
  measure: Measure;
  ratingCohort?: string;
  openGame: OpenGame;
  reload: () => void;
  close: () => void;
}) {
  const { current, prior, source_results: source } = report;
  if (!current || !source) return null;
  const guide = guidance[measure.key];
  const exercise = linkedExercise(measure.key);
  const rating = ratingCohort
    ? source.current.ratings[ratingCohort]
    : undefined;
  const result = metric(current, source.current, measure);
  const baseline =
    prior && source.prior ? metric(prior, source.prior, measure) : undefined;
  const comparison = result?.comparison;
  const unit = measure.count ? "%" : measure.unit;
  const deltaUnit = unit === "%" ? "pp" : unit;
  const latestRating =
    rating?.endpoints?.[1] ??
    (rating?.observations.length === 1 ? rating.observations[0] : undefined);
  const value =
    measure.key === "rating"
      ? valueText(latestRating?.rating)
      : shownValue(measure, result);
  const decisions = [
    "loss",
    "concentration",
    "phase:endgame:loss",
    "time:debit_seconds",
  ];
  let sample = sampleText(measure, result);
  if (rating) {
    sample = `${number(rating.observations.length)} dated pregame ratings · ${latestRating?.date ?? "Latest rating unavailable"}`;
  } else if (result?.denominator) {
    if (decisions.includes(measure.key))
      sample = `${number(result.denominator)} eligible decisions · ${number(result.games)} games`;
    if (measure.key === "first_error_median")
      sample = `Median across ${number(result.denominator)} first opening errors`;
    if (measure.key === "analyzed")
      sample = `Of ${number(result.denominator)} games in the compatible group`;
  }

  return (
    <ReportDialog title={measure.title} close={close}>
      <div className="performance-dialog-reading">
        <strong className="performance-number">{value}</strong>
        <span className="field-note">
          {sample}
          {result && !result.supported && " · Insufficient evidence"}
        </span>
      </div>
      <div className="performance-guidance">
        <section>
          <h3>What it means</h3>
          <p>{guide.meaning}</p>
        </section>
        <section>
          <h3>Possible causes</h3>
          <p>
            <span className="field-note">Hypotheses to check. </span>
            {guide.hypotheses}
          </p>
        </section>
        <section>
          <h3>How to improve</h3>
          <p>{guide.practice}</p>
          <a
            href={exercise.href}
            onClick={(event) => openGame(event, exercise.href)}
          >
            {exercise.name}
          </a>
          <span className="field-note"> · Exercise template</span>
        </section>
      </div>
      <details className="performance-disclosure">
        <summary>Supporting evidence</summary>
        <Evidence
          report={report}
          measure={measure}
          ratingCohort={ratingCohort}
          openGame={openGame}
          reload={reload}
        />
      </details>
      <details className="performance-disclosure">
        <summary>Methodology</summary>
        <p>{guide.method}</p>
        {result?.unknown_outcomes ? (
          <p>
            {number(result.unknown_outcomes)} known opportunities with unknown
            outcomes.
          </p>
        ) : null}
        {(result?.denominator &&
          measure.key !== "analyzed" &&
          measure.key !== "clock_coverage") ||
        comparison ? (
          <p>
            {result?.no_observed_variation || result?.uncertainty?.degenerate
              ? "No observed variation in the eligible sample or resamples."
              : `95% game interval · ${interval(result?.uncertainty?.interval, unit)}`}
          </p>
        ) : null}
        {result?.uncertainty?.interval && !result.uncertainty.degenerate && (
          <p>
            Game resampling describes sampling uncertainty. Coverage, engine
            estimates and game composition can also affect the result.
          </p>
        )}
        {comparison && (
          <p>
            Prior · {shownValue(measure, baseline)} ·{" "}
            {valueText(baseline?.denominator)} eligible units
            <br />
            Current minus prior · {valueText(
              comparison.delta,
              deltaUnit,
              true,
            )}{" "}
            · {comparisonStatus[comparison.status]}
            {comparison.direction ? ` · ${comparison.direction}` : ""}
            <br />
            95% game interval ·{" "}
            {interval(comparison.game_uncertainty?.interval, deltaUnit)}
            <br />
            95% session interval ·{" "}
            {interval(comparison.session_uncertainty?.interval, deltaUnit)}
          </p>
        )}
      </details>
    </ReportDialog>
  );
}
