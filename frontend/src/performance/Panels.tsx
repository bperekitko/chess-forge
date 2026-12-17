import { Button } from "../ui/components";
import type { Report, WindowReport } from "./api";
import { CountList } from "./Evidence";
import { MetricRow, Panel, Summary, type ShowEvidence } from "./Metric";
import {
  clockCards,
  metric,
  number,
  outcomes,
  overview,
  readable,
  valueText,
} from "./presentation";

export function OverviewPanels({
  window,
  show,
}: {
  window: WindowReport;
  show: ShowEvidence;
}) {
  return (
    <>
      <Panel title="Where to focus your review">
        <MetricRow measure={overview[2]} window={window} show={show} bar />
        <p className="performance-note">
          Start with the decisions that contributed the most expected loss.
        </p>
        <Button onClick={() => show(overview[2])}>
          Explore contributing games
        </Button>
      </Panel>
      <Panel title="Competitive position outcomes">
        {outcomes.map((measure) => (
          <MetricRow
            key={measure.key}
            measure={measure}
            window={window}
            show={show}
            bar
          />
        ))}
        <p className="field-note">{outcomes[1].description}</p>
      </Panel>
    </>
  );
}

export function PhasePanels({
  window,
  prior,
  show,
}: {
  window: WindowReport;
  prior?: WindowReport | null;
  show: ShowEvidence;
}) {
  return (
    <>
      <Panel title="Opening review">
        {[10, 15].map((move) => (
          <MetricRow
            key={move}
            window={window}
            show={show}
            measure={{
              key: `snapshot_${move}`,
              title: `After move ${move}`,
              unit: "%",
              description:
                "Mean eligible player expectation after both sides completed the move.",
            }}
          />
        ))}
        <p className="performance-note">
          Use the paired change to compare checkpoints on the same games.
        </p>
      </Panel>
      <Panel title="Phase and material breakdown">
        {["opening", "middlegame", "endgame"].map((phase) => {
          const measure = {
            key: `phase:${phase}:loss`,
            title: phase[0].toUpperCase() + phase.slice(1),
            unit: "pp",
            description:
              "Mean expected score loss using the phase of the Before position.",
          };
          const historical =
            prior &&
            phase !== "endgame" &&
            metric(window, measure.key)?.comparison;
          return historical ? (
            <Summary
              key={phase}
              measure={measure}
              current={window}
              prior={prior}
              show={show}
            />
          ) : (
            <MetricRow
              key={phase}
              measure={measure}
              window={window}
              show={show}
            />
          );
        })}
        <details>
          <summary>Endgame material groups</summary>
          {Object.entries(window.phase_analytics.endgame_material).map(
            ([kind, rows]) => (
              <details key={kind}>
                <summary>
                  {kind === "exact"
                    ? "Exact (Q, R, B, N, P)"
                    : "Grouped (Q, R, minor pieces, pawns present)"}{" "}
                  · {rows.length} groups
                </summary>
                {rows.map((row, i) => (
                  <MetricRow
                    key={i}
                    window={window}
                    show={show}
                    measure={{
                      key: `material:${kind}:${i}`,
                      title: row.material
                        .map((side) => side.join(", "))
                        .join(" vs "),
                      unit: "pp",
                      description:
                        "Mean expected loss for this Before material group, with the player’s material first.",
                    }}
                  />
                ))}
              </details>
            ),
          )}
        </details>
      </Panel>
    </>
  );
}

export function TimePanels({
  window,
  show,
}: {
  window: WindowReport;
  show: ShowEvidence;
}) {
  const contrast = window.time_analytics.rapid_vs_intermediate.overall.loss;
  return (
    <>
      <Panel title="Time and decision quality">
        <p>Rapid minus intermediate · adjusted</p>
        <div
          className={`performance-number tone-${contrast.adjusted == null || contrast.adjusted === 0 ? "neutral" : contrast.adjusted < 0 ? "favorable" : "adverse"}`}
        >
          {valueText(contrast.adjusted, "pp", true)}
        </div>
        <p>{contrast.interpretation}</p>
        <p className="performance-note">
          Clock and move-quality associations describe observed play. Position,
          search evidence and selection can affect the comparison.
        </p>
        <Button onClick={() => show(clockCards[2])}>
          Inspect clock and move evidence
        </Button>
      </Panel>
      <Panel title="Clock interpretation">
        <p>
          Archive quantization, lag and correction uncertainty remain. Band
          frequencies describe eligible readings.
        </p>
        <details>
          <summary>Phase and critical-decision means</summary>
          {Object.keys(window.time_analytics.means)
            .filter((key) => key !== "debit_seconds")
            .map((key) => (
              <MetricRow
                key={key}
                window={window}
                show={show}
                measure={{
                  key: `time:${key}`,
                  title: key.startsWith("critical")
                    ? "Selected critical decisions"
                    : readable(key.split("/")[1]),
                  unit: "s",
                  description:
                    "Mean nominal clock debit on eligible decisions in this slice.",
                }}
              />
            ))}
        </details>
        <details>
          <summary>Pressure and debit bands</summary>
          {Object.keys(window.time_analytics.frequencies).map((key) => (
            <MetricRow
              key={key}
              window={window}
              show={show}
              measure={{
                key: `time:${key}`,
                title: readable(key),
                unit: "%",
                counts: true,
                description:
                  "Frequency among eligible decisions with identifiable status in this band family.",
              }}
            />
          ))}
        </details>
        <details>
          <summary>Deferred comparisons</summary>
          <p>
            Pressure and prolonged-debit quality contrasts, full-game phase
            shares and other controls remain deferred.
          </p>
        </details>
      </Panel>
    </>
  );
}

const ratingMeasure = {
  key: "rating",
  title: "Rating observations",
  unit: "",
  description: "Dated pregame ratings from the selected pool.",
};
export function CompetitivePanels({
  window,
  report,
  show,
}: {
  window: WindowReport;
  report: Report;
  show: ShowEvidence;
}) {
  const { endpoints, delta, observations } = window.rating;
  const comparison = report.comparison;
  return (
    <>
      <Panel title="Rating and results">
        {endpoints ? (
          <p>
            Pregame rating · {endpoints[0].rating} ({endpoints[0].date}) →{" "}
            {endpoints[1].rating} ({endpoints[1].date}) ·{" "}
            {valueText(delta, "", true)}
          </p>
        ) : (
          <p>
            Rating endpoints unavailable · {number(observations.length)} dated
            observations
          </p>
        )}
        <Button
          className="performance-link"
          onClick={() => show(ratingMeasure)}
        >
          Review rating records →
        </Button>
        <div className="performance-grid results">
          {Object.entries({
            score: "Score",
            win: "Wins",
            draw: "Draws",
            loss_result: "Losses",
          }).map(([key, title]) => (
            <MetricRow
              key={key}
              window={window}
              show={show}
              measure={{
                key,
                title,
                unit: "%",
                counts: true,
                description:
                  "Observed outcome from valid completed source results.",
              }}
            />
          ))}
        </div>
        <details>
          <summary>Score by opponent strength</summary>
          {Object.entries({
            below: "Below −100",
            even: "Within ±100",
            above: "Above +100",
          }).map(([band, title]) => (
            <MetricRow
              key={band}
              window={window}
              show={show}
              measure={{
                key: `score_gap_${band}`,
                title,
                unit: "%",
                counts: true,
                description:
                  "Score by opponent-minus-player pregame rating difference in the selected pool.",
              }}
            />
          ))}
        </details>
      </Panel>
      <Panel title="Historical comparison">
        {!comparison ? (
          <p className="performance-note">
            Select two dates and enable comparison to see the preceding period
            of equal length.
          </p>
        ) : (
          <>
            <p>
              Current {report.period.since} to {report.period.until} · prior{" "}
              {report.period.prior_since} to {report.period.since} · end dates
              exclusive
            </p>
            {!comparison.comparable_metadata && (
              <p className="performance-note">
                Cohort metadata is insufficient for a historical trend.
              </p>
            )}
            {(
              [
                ["Current", comparison.current_mix],
                ["Prior", comparison.prior_mix],
              ] as const
            ).map(([label, mix]) => (
              <details key={label} open>
                <summary>
                  {label} · {number(mix.analyzed_games)} of{" "}
                  {number(mix.population)} games analyzed
                </summary>
                <p>
                  Mean opponent rating difference ·{" "}
                  {valueText(mix.mean_opponent_gap, "")}
                </p>
                <CountList counts={mix.color} />
                <CountList counts={mix.opponent_band} />
              </details>
            ))}
            <p>
              Prior rating change ·{" "}
              {valueText(report.prior?.rating.delta, "", true)}
            </p>
            <p>
              Difference between rating changes ·{" "}
              {valueText(comparison.rating_delta_difference, "", true)}
            </p>
            <Button
              className="performance-link"
              onClick={() => show(ratingMeasure, true)}
            >
              Review prior rating records →
            </Button>
            <Summary
              measure={{
                key: "score",
                title: "Competitive score",
                unit: "%",
                counts: true,
                description:
                  "Observed points from valid completed source results.",
              }}
              current={window}
              prior={report.prior}
              show={show}
            />
          </>
        )}
      </Panel>
    </>
  );
}
