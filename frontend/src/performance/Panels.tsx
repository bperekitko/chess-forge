import { useState } from "react";
import { Button } from "../ui/components";
import type { Report, SourceWindow, WindowReport } from "./api";
import {
  Bar,
  DetailButton,
  MetricCard,
  Panel,
  type ShowEvidence,
} from "./Metric";
import {
  analyzed,
  checkpoints,
  clock,
  cohortName,
  concentration,
  contrast,
  conversion,
  debit,
  endgame,
  first,
  loss,
  major,
  metric,
  missed,
  number,
  recovery,
  results,
  score,
  shownValue,
  timeout,
  timing,
  typical,
  valueText,
  type Measure,
} from "./presentation";

export const tabs = [
  "Overview",
  "Phase quality",
  "Time management",
  "Competitive results",
] as const;
export type Tab = (typeof tabs)[number];

const cards: Record<Tab, Measure[]> = {
  Overview: [loss, major, conversion, score],
  "Phase quality": [first, typical, endgame, analyzed],
  "Time management": [debit, clock, timeout, timing],
  "Competitive results": [score, ...results],
};

export function DashboardView({
  report,
  window,
  source,
  tab,
  show,
}: {
  report: Report;
  window: WindowReport;
  source: SourceWindow;
  tab: Tab;
  show: ShowEvidence;
}) {
  const stat = (measure: Measure) => metric(window, source, measure);
  const review = {
    Overview: [
      concentration,
      "Review costly decisions",
      "Start with the highest-loss moves and review the position before each decision.",
    ],
    "Phase quality": [
      first,
      "Review opening decisions",
      "Inspect early significant losses and the positions reached at the opening checkpoints.",
    ],
    "Time management": [
      contrast,
      "Investigate time usage",
      "Review the clock readings alongside the positions and decisions they describe.",
    ],
    "Competitive results": [
      score,
      "Review competitive results",
      "Use the game records to compare results within the same rating pool and time control.",
    ],
  } as const;
  const [measure, title, description] = review[tab];
  return (
    <>
      <div className="performance-grid">
        {cards[tab].map((measure) => (
          <MetricCard
            key={measure.key}
            measure={measure}
            result={stat(measure)}
            show={show}
          />
        ))}
      </div>
      <div className="performance-panels">
        {tab === "Overview" && (
          <>
            <Panel
              title="Where your losses come from"
              action={
                <DetailButton
                  name={concentration.title}
                  onClick={() => show(concentration)}
                />
              }
            >
              <Bar
                measure={{
                  ...concentration,
                  title: "Highest-loss 10% of decisions",
                }}
                result={stat(concentration)}
              />
              {stat(concentration)?.no_observed_loss ? (
                <p className="field-note">No observed loss in this sample.</p>
              ) : (
                <p className="field-note">
                  Shares describe the selected comparable analysis group.
                </p>
              )}
            </Panel>
            <Panel title="Position outcomes">
              {[conversion, recovery, missed].map((measure) => (
                <Bar
                  key={measure.key}
                  measure={measure}
                  result={stat(measure)}
                  show={show}
                />
              ))}
            </Panel>
          </>
        )}
        {tab === "Phase quality" && (
          <>
            <Panel
              title="Opening checkpoints"
              action={
                <DetailButton
                  name={checkpoints.title}
                  onClick={() => show(checkpoints)}
                />
              }
            >
              <div className="performance-data">
                {[10, 15].map((move) => (
                  <div key={move}>
                    <span>After move {move}</span>
                    <strong>
                      {valueText(
                        window.phase_analytics.opening_snapshots[move]?.value,
                        "%",
                      )}
                    </strong>
                  </div>
                ))}
                <div>
                  <span>Paired change</span>
                  <strong>{shownValue(checkpoints, stat(checkpoints))}</strong>
                </div>
              </div>
              <p className="field-note">
                {number(stat(checkpoints)?.games ?? 0)} paired games. The change
                compares the same games at both checkpoints.
              </p>
            </Panel>
            <Panel
              title="Endgame evidence"
              action={
                <DetailButton
                  name={endgame.title}
                  onClick={() => show(endgame)}
                />
              }
            >
              <div className="performance-data">
                {["opening", "middlegame", "endgame"].map((phase) => {
                  const result = window.phase_analytics.phases[phase]?.loss;
                  return (
                    <div key={phase}>
                      <span>{phase[0].toUpperCase() + phase.slice(1)}</span>
                      <strong>{valueText(result?.value, "pp")}</strong>
                    </div>
                  );
                })}
              </div>
              <p className="field-note">
                Mean expected loss by phase at the start of each decision.
              </p>
            </Panel>
          </>
        )}
        {tab === "Time management" && (
          <>
            <Panel
              title="Time and decision quality"
              action={
                <DetailButton
                  name={contrast.title}
                  onClick={() => show(contrast)}
                />
              }
            >
              <div className="performance-data">
                <div>
                  <span>Rapid vs intermediate · adjusted</span>
                  <strong>{shownValue(contrast, stat(contrast))}</strong>
                </div>
              </div>
              <p className="field-note">
                {stat(contrast)?.value == null
                  ? "Insufficient evidence for a comparison."
                  : "This is an observed association. Position difficulty and selection can affect the result."}
              </p>
            </Panel>
            <Panel title="Clock data">
              <Bar
                measure={{ ...clock, title: "Reliable readings" }}
                result={stat(clock)}
                show={show}
              />
              <p className="field-note">
                Recorded clock changes include timing and archive uncertainty.
              </p>
            </Panel>
          </>
        )}
        {tab === "Competitive results" && (
          <>
            <Panel title="Results breakdown">
              <Results source={source} />
              <p className="field-note">
                Results include games without engine analysis.
              </p>
            </Panel>
            <RatingHistory report={report} source={source} show={show} />
          </>
        )}
      </div>
      <div className="performance-focus">
        <div>
          <h2>{title}</h2>
          <p>{description}</p>
        </div>
        <Button
          variant="primary"
          aria-label={`Understand & Improve for ${measure.title} review`}
          onClick={() => show(measure)}
        >
          Understand &amp; Improve
        </Button>
      </div>
    </>
  );
}

function Results({ source }: { source: SourceWindow }) {
  const total = source.metrics.score?.denominator;
  if (!total) return <p className="field-note">No valid results available.</p>;
  const items = results.map((item) => ({
    ...item,
    value: source.metrics[item.key]?.numerator,
  }));
  return (
    <>
      <div
        className="performance-results"
        role="img"
        aria-label={items
          .map((item) => `${item.title} ${valueText(item.value)}`)
          .join(", ")}
      >
        {items.map(
          ({ key, value }) =>
            value != null &&
            value > 0 && (
              <span
                key={key}
                className={key}
                style={{ width: `${(100 * value) / total}%` }}
              >
                {value / total > 0.12 && value}
              </span>
            ),
        )}
      </div>
      <div className="performance-result-legend">
        {items.map((item) => (
          <span key={item.key}>
            <i className={item.key} />
            {item.title} {valueText(item.value)}
          </span>
        ))}
      </div>
    </>
  );
}

const ratingMeasure: Measure = {
  key: "rating",
  title: "Rating history",
  caption: "Dated pregame ratings within one comparable group",
  source: true,
};

function RatingHistory({
  report,
  source,
  show,
}: {
  report: Report;
  source: SourceWindow;
  show: ShowEvidence;
}) {
  const [choice, setChoice] = useState("");
  const pools = Object.keys(source.ratings).sort(
    (a, b) =>
      source.ratings[b].observations.length -
      source.ratings[a].observations.length,
  );
  const pool = pools.includes(choice) ? choice : pools[0];
  const rating = source.ratings[pool];
  return (
    <Panel
      title="Rating history"
      action={
        rating && (
          <DetailButton
            name="Rating history"
            onClick={() => show(ratingMeasure, pool)}
          />
        )
      }
    >
      {rating ? (
        <>
          {pools.length > 1 ? (
            <label className="performance-rating-filter">
              Rating group{" "}
              <select
                value={pool}
                onChange={(event) => setChoice(event.target.value)}
              >
                {pools.map((id) => (
                  <option key={id} value={id}>
                    {cohortName(report.cohorts[id])}
                  </option>
                ))}
              </select>
            </label>
          ) : (
            <p className="field-note">{cohortName(report.cohorts[pool])}</p>
          )}
          <RatingPlot rating={rating} />
          <p className="field-note">
            {rating.endpoints
              ? `${rating.endpoints[0].rating} → ${rating.endpoints[1].rating} · ${valueText(rating.delta, "", true)} across ${number(rating.observations.length)} observations`
              : `${number(rating.observations.length)} dated observations · endpoint change unavailable`}
          </p>
        </>
      ) : (
        <p className="field-note">No dated pregame ratings available.</p>
      )}
    </Panel>
  );
}

function RatingPlot({ rating }: { rating: SourceWindow["ratings"][string] }) {
  const observations = rating.observations;
  const low = Math.min(...observations.map((point) => point.rating));
  const high = Math.max(...observations.map((point) => point.rating));
  const start = Date.parse(observations[0].date);
  const end = Date.parse(observations.at(-1)!.date);
  const x = (date: string) =>
    end === start
      ? 180
      : 8 + (344 * (Date.parse(date) - start)) / (end - start);
  const y = (value: number) =>
    high === low ? 35 : 62 - (54 * (value - low)) / (high - low);
  return (
    <svg
      className="performance-rating-plot"
      viewBox="0 0 360 70"
      role="img"
      aria-label={`Observed pregame ratings from ${low} to ${high}, ${observations[0].date} to ${observations.at(-1)!.date}`}
    >
      {rating.endpoints && (
        <polyline
          fill="none"
          stroke="currentColor"
          points={observations
            .map((point) => `${x(point.date)},${y(point.rating)}`)
            .join(" ")}
        />
      )}
      {observations.map((point) => (
        <circle
          key={point.game_id}
          cx={x(point.date)}
          cy={y(point.rating)}
          r="2"
          fill="currentColor"
        />
      ))}
    </svg>
  );
}
