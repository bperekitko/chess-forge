import type { ReactNode } from "react";
import { Button, Card } from "../ui/components";
import type { WindowReport } from "./api";
import {
  comparisonStatus,
  displayValue,
  intervalText,
  metric,
  number,
  valueText,
  type Measure,
} from "./presentation";

export type ShowEvidence = (measure: Measure, prior?: boolean) => void;

export function Summary({
  measure,
  current,
  prior,
  show,
}: {
  measure: Measure;
  current: WindowReport;
  prior?: WindowReport | null;
  show: ShowEvidence;
}) {
  const result = metric(current, measure.key);
  const old = prior && metric(prior, measure.key);
  const compare = result?.comparison;
  const bounds = result?.observable_bounds;
  const unit = measure.key === "time_forfeit" ? "%" : measure.unit;
  const total = result?.denominator ?? 0;
  const tone =
    result?.value == null ||
    (measure.tone === "adverse" && result.numerator === 0)
      ? "neutral"
      : (measure.tone ?? "neutral");
  return (
    <Card className={`performance-metric tone-${tone}`}>
      <h3>{measure.title}</h3>
      <div className="performance-number">{displayValue(measure, result)}</div>
      {measure.key === "population" ? (
        <p className="field-note">Selected cohort</p>
      ) : measure.key === "full_phase_shares" ? (
        <p className="field-note">{number(total)} fully covered games</p>
      ) : measure.key === "clock_contrast" ? (
        <ContrastCounts window={current} />
      ) : (
        <p className="field-note">
          {measure.counts && result?.numerator != null
            ? `${number(result.numerator)} / `
            : ""}
          {number(total)} eligible units · {number(result?.games ?? 0)} games
        </p>
      )}
      {result?.no_observed_loss ? (
        <p className="field-note">No observed loss</p>
      ) : result && !result.supported && measure.key !== "full_phase_shares" ? (
        <p className="field-note">Insufficient evidence</p>
      ) : result?.value == null && measure.key !== "full_phase_shares" ? (
        <p className="field-note">Unavailable</p>
      ) : null}
      {result?.unknown_outcomes ? (
        <p className="field-note">
          {number(result.unknown_outcomes)} known opportunities with unknown
          outcomes
          {bounds?.every((value) => value != null) &&
            ` · observable range ${bounds.map((value) => valueText(value, "%")).join(" to ")}`}
        </p>
      ) : null}
      {measure.key === "time_forfeit" && result?.value != null && (
        <p className="field-note">Rate · {valueText(result.value, "%")}</p>
      )}
      {result?.value != null &&
        (result.uncertainty || result.no_observed_variation) && (
          <p className="field-note">
            {result.no_observed_variation
              ? "No observed variation"
              : `95% game interval · ${intervalText(result.uncertainty, unit)}`}
          </p>
        )}
      <p>{measure.description}</p>
      {compare && (
        <div className="performance-comparison">
          <p>
            Prior · {valueText(old?.value, unit)} ·{" "}
            {number(old?.denominator ?? 0)} eligible units in{" "}
            {number(old?.games ?? 0)} games
          </p>
          <p>
            Current minus prior ·{" "}
            {valueText(compare.delta, unit === "%" ? "pp" : unit, true)}
          </p>
          <p>
            {comparisonStatus[compare.status]}
            {compare.direction ? ` · ${compare.direction}` : ""}
          </p>
          <details>
            <summary>Comparison uncertainty</summary>
            <p>
              95% game interval ·{" "}
              {intervalText(
                compare.game_uncertainty,
                unit === "%" ? "pp" : unit,
              )}
            </p>
            <p>
              95% session interval ·{" "}
              {intervalText(
                compare.session_uncertainty,
                unit === "%" ? "pp" : unit,
              )}
            </p>
          </details>
          <Button
            className="performance-link"
            onClick={() => show(measure, true)}
          >
            Review prior evidence
          </Button>
        </div>
      )}
      {measure.key !== "full_phase_shares" && (
        <Button className="performance-link" onClick={() => show(measure)}>
          Review evidence <span className="sr-only">for {measure.title}</span> →
        </Button>
      )}
    </Card>
  );
}

function ContrastCounts({ window }: { window: WindowReport }) {
  const { rapid, intermediate } =
    window.time_analytics.rapid_vs_intermediate.overall.loss.sides;
  return (
    <p className="field-note">
      Rapid {number(rapid.common.denominator)} in {number(rapid.common.games)}{" "}
      games · intermediate {number(intermediate.common.denominator)} in{" "}
      {number(intermediate.common.games)} games
    </p>
  );
}

export function Panel({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <Card className="performance-panel">
      <h2>{title}</h2>
      {children}
    </Card>
  );
}

export function MetricRow({
  measure,
  window,
  show,
  bar = false,
}: {
  measure: Measure;
  window: WindowReport;
  show: ShowEvidence;
  bar?: boolean;
}) {
  const result = metric(window, measure.key);
  return (
    <div className={`performance-metric-row tone-${measure.tone ?? "neutral"}`}>
      <div className="performance-spread">
        <button
          type="button"
          className="performance-link"
          onClick={() => show(measure)}
        >
          {measure.title}
        </button>
        <strong>{displayValue(measure, result)}</strong>
      </div>
      {bar && result?.value != null && (
        <meter
          aria-label={measure.title}
          min={0}
          max={100}
          value={result.value}
        />
      )}
      <small>
        {measure.counts && result?.numerator != null
          ? `${number(result.numerator)} / `
          : ""}
        {number(result?.denominator ?? 0)} eligible units ·{" "}
        {number(result?.games ?? 0)} games
        {!result?.supported ? " · Insufficient evidence" : ""}
      </small>
      {result?.value != null && result.uncertainty && (
        <small>
          {" "}
          · 95% game interval {intervalText(result.uncertainty, measure.unit)}
        </small>
      )}
    </div>
  );
}
