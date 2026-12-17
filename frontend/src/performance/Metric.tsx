import type { ReactNode } from "react";
import { Card } from "../ui/components";
import type { Metric } from "./api";
import { sampleText, shownValue, type Measure } from "./presentation";

export type ShowEvidence = (measure: Measure, ratingCohort?: string) => void;

export function DetailButton({
  onClick,
  label = "Details",
  name,
}: {
  onClick: () => void;
  label?: string;
  name?: string;
}) {
  return (
    <button type="button" className="performance-link" onClick={onClick}>
      {label}
      {name && <span className="sr-only"> for {name}</span>}
    </button>
  );
}

function tone(measure: Measure, result: Metric | undefined) {
  return result?.value != null && result.value !== 0
    ? (measure.tone ?? "neutral")
    : "neutral";
}

export function MetricCard({
  measure,
  result,
  show,
}: {
  measure: Measure;
  result?: Metric;
  show: ShowEvidence;
}) {
  return (
    <Card className="performance-metric">
      <h3>{measure.title}</h3>
      <div className={`performance-number tone-${tone(measure, result)}`}>
        {shownValue(measure, result)}
      </div>
      <p className="field-note">{sampleText(measure, result)}</p>
      {result && !result.supported && (
        <p className="field-note">Insufficient evidence</p>
      )}
      {measure.key !== "full_phase_shares" && (
        <DetailButton name={measure.title} onClick={() => show(measure)} />
      )}
    </Card>
  );
}

export function Panel({
  title,
  children,
  action,
}: {
  title: string;
  children: ReactNode;
  action?: ReactNode;
}) {
  return (
    <Card className="performance-panel">
      <div className="performance-spread">
        <h2>{title}</h2>
        {action}
      </div>
      {children}
    </Card>
  );
}

export function Bar({
  measure,
  result,
  show,
}: {
  measure: Measure;
  result?: Metric;
  show?: ShowEvidence;
}) {
  return (
    <div className={`performance-bar tone-${tone(measure, result)}`}>
      <div className="performance-spread">
        {show ? (
          <DetailButton label={measure.title} onClick={() => show(measure)} />
        ) : (
          <span>{measure.title}</span>
        )}
        <strong>{shownValue(measure, result)}</strong>
      </div>
      {result?.value != null && (
        <meter
          aria-label={measure.title}
          min={0}
          max={100}
          value={result.value}
        />
      )}
      <small>
        {sampleText(measure, result)}
        {result && !result.supported && " · Insufficient evidence"}
      </small>
    </div>
  );
}
