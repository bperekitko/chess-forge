import { useState, type ReactNode } from "react";
import { Board } from "../analysis/GameViewer";
import { Button, Card } from "../ui/components";
import type {
  Candidate,
  Dashboard,
  Finding,
  Hypothesis,
  Metric,
  View,
} from "./Weaknesses";

export type ShowView = (view: View, fields?: Record<string, string>) => void;

const mateRules = {
  missed_mate_in_one: "Missed mates in one",
  allowed_mate_in_one: "Allowed mates in one",
};

interface NextStep {
  status: string;
  known: string;
  open: string;
  title: string;
  description: string;
  action: string;
  view: View;
  fields?: Record<string, string>;
}

function nextStep(hypothesis: Hypothesis, active: boolean): NextStep {
  const fields = { hypothesis: String(hypothesis.id) };
  const workflow = hypothesis.workflow;
  const intervention = workflow?.intervention;
  if (workflow?.pending_validation)
    return {
      status: "Diagnostic review in progress",
      known: "The test criteria and independent sample have been saved.",
      open: "The diagnostic outcome still needs measurements and your review.",
      title: "Continue the diagnostic review",
      description:
        "Pick up with the saved sample and record what you observed.",
      action: "Resume validation",
      view: "Hypotheses",
      fields: {
        ...fields,
        review: "validation",
        record: workflow.pending_validation,
      },
    };
  if (intervention)
    return {
      status:
        intervention.mode === "experimental"
          ? "Experimental training"
          : "Approved training",
      known:
        intervention.outcome === "pending"
          ? "You approved a practice plan and its review criteria."
          : "A training review has been recorded.",
      open: "Use the review to see what the practice and real-game evidence support separately.",
      title: "Review training progress",
      description:
        "Check practice results and whether they carry over to comparable games.",
      action: "Review progress",
      view: "Effectiveness",
      fields: { ...fields, record: intervention.id },
    };
  if (hypothesis.confirmation_current)
    return {
      status: active ? "Active training priority" : "Diagnosis confirmed",
      known:
        "Independent evidence supports this training need and you confirmed it.",
      open: active
        ? "The impact of practice on your games remains to be assessed."
        : "You can decide whether this should become a training priority.",
      title: active ? "Plan focused practice" : "Decide whether to prioritize",
      description: active
        ? "Choose an intervention and how you will review its impact."
        : "Review the evidence and available slots before making a decision.",
      action: active ? "Plan practice" : "Review priority",
      view: active ? "Effectiveness" : "Priorities",
      fields: active ? { ...fields, edit: "true" } : fields,
    };
  if (workflow?.supported_validation)
    return {
      status: "Diagnosis supported",
      known: "An independent diagnostic review supports this hypothesis.",
      open: "Your explicit confirmation is still pending.",
      title: "Review the diagnostic outcome",
      description:
        "Check the findings and decide whether to confirm the training need.",
      action: "Review diagnosis",
      view: "Hypotheses",
      fields: {
        ...fields,
        review: "validation",
        record: workflow.supported_validation,
      },
    };
  if (workflow?.rejected_validation)
    return {
      status: "Hypothesis not supported",
      known:
        "The latest independent diagnostic review rejected this explanation.",
      open: "The observed pattern may have another cause.",
      title: "Revisit the explanation",
      description:
        "Use the diagnostic review to decide whether to revise the hypothesis.",
      action: "Review diagnostic findings",
      view: "Hypotheses",
      fields: {
        ...fields,
        review: "validation",
        record: workflow.rejected_validation,
      },
    };
  return {
    status: active ? "Active training priority" : "Hypothesis proposed",
    known: hypothesis.proposal.rationale || hypothesis.proposal.statement,
    open: "The underlying cause still needs independent verification.",
    title: "Test the hypothesis",
    description:
      "Define what you expect to observe and use positions held out from previous review and practice.",
    action: "Prepare validation",
    view: "Hypotheses",
    fields: { ...fields, review: "validation", edit: "true" },
  };
}

function outcome(metric: Metric | undefined, unit: string) {
  return metric?.known
    ? `${metric.errors} of ${metric.known} ${unit}`
    : "No known outcomes yet";
}

export function AdaptiveWeaknesses({
  view,
  dashboard,
  hypothesis,
  candidate,
  show,
  positionLink,
  history,
  preparing,
  insight,
}: {
  view: "Overview" | "Insights" | "Adaptive Card";
  dashboard: Dashboard;
  hypothesis?: Hypothesis;
  candidate?: Candidate;
  show: ShowView;
  positionLink: (finding: Finding) => ReactNode;
  history: ReactNode;
  preparing: boolean;
  insight: string | null;
}) {
  const { snapshot, candidates, hypotheses, active } = dashboard;
  const [notes, setNotes] = useState<Record<string, string>>({});
  const current = hypotheses.filter((entry) => !entry.proposal.archived);
  const primaryHypothesis =
    current.find((entry) => entry.workflow?.pending_validation) ??
    active.flatMap((slot) =>
      current.filter((entry) => entry.id === slot.hypothesis_id),
    )[0] ??
    current.find(
      (entry) => entry.workflow?.intervention?.outcome === "pending",
    ) ??
    current.find(
      (entry) =>
        entry.in_scope &&
        (entry.confirmation_current || entry.workflow?.supported_validation),
    ) ??
    current.find((entry) => entry.in_scope);
  const fresh = !!snapshot && !candidates.some((entry) => !entry.fresh);
  const findings = candidates.filter(
    (entry) => entry.fresh && entry.review_needed,
  );
  const lead = findings[0];
  const representative = lead?.findings.find((finding) => finding.error);
  const [placement, turn] = representative?.position?.split(" ") ?? [];
  const tacticalTitle = "Tactical awareness";
  const hypothesisFields = (entry: Hypothesis) => ({
    hypothesis: String(entry.id),
  });
  const focusedStep =
    primaryHypothesis &&
    nextStep(
      primaryHypothesis,
      active.some((slot) => slot.hypothesis_id === primaryHypothesis.id),
    );
  const conversion = snapshot?.metrics.conversion;

  if (view === "Overview")
    return (
      <>
        <Card className="weakness-focus">
          <div className="weakness-eyebrow">Your training focus</div>
          <h2>
            {primaryHypothesis?.proposal.statement ??
              (lead
                ? "Find your first training priority"
                : "Build your training picture")}
          </h2>
          <p>
            {focusedStep?.known ??
              (lead
                ? "Your games contain mating patterns worth investigating."
                : preparing
                  ? "Preparing findings from your included games."
                  : snapshot
                    ? "Explore what your games can already show and where evidence is still missing."
                    : "Include games in Analysis to uncover patterns and decide what to work on.")}
          </p>
          {primaryHypothesis &&
            active.some(
              (slot) => slot.hypothesis_id === primaryHypothesis.id,
            ) && (
              <p>
                <small>{active.length} of 3 active priorities</small>
              </p>
            )}
          <Button
            variant="primary"
            onClick={() =>
              primaryHypothesis
                ? show("Adaptive Card", hypothesisFields(primaryHypothesis))
                : show("Insights")
            }
          >
            {focusedStep?.action === "Resume validation"
              ? "Continue diagnostic review"
              : focusedStep
                ? "Open training focus"
                : "Review findings"}{" "}
            →
          </Button>
        </Card>
        {primaryHypothesis?.workflow?.intervention ? (
          <section aria-label="Training impact">
            <h3>Training impact</h3>
            <p>
              Practice improvement and real-game transfer are assessed
              separately.
            </p>
            <button
              className="weakness-row"
              onClick={() =>
                show("Effectiveness", hypothesisFields(primaryHypothesis))
              }
            >
              Review practice and game evidence{" "}
              <span aria-hidden="true">→</span>
            </button>
          </section>
        ) : lead || (snapshot && conversion?.known) || active.length > 1 ? (
          <section aria-label="Related findings">
            <h3>
              {active.length > 1
                ? "Your training priorities"
                : "Worth investigating"}
            </h3>
            {active.length > 1 ? (
              current
                .filter((entry) =>
                  active.some((slot) => slot.hypothesis_id === entry.id),
                )
                .map((entry) => (
                  <button
                    key={entry.id}
                    className="weakness-row"
                    onClick={() =>
                      show("Adaptive Card", hypothesisFields(entry))
                    }
                  >
                    {entry.proposal.statement} <span aria-hidden="true">→</span>
                  </button>
                ))
            ) : (
              <button className="weakness-row" onClick={() => show("Insights")}>
                {lead ? tacticalTitle : "Converting advantages"}{" "}
                <span aria-hidden="true">→</span>
              </button>
            )}
          </section>
        ) : null}
        {primaryHypothesis && (
          <button
            className="performance-link weakness-link"
            onClick={() => show("Insights")}
          >
            All findings →
          </button>
        )}
      </>
    );

  if (view === "Insights")
    return (
      <>
        <Card className="weakness-focus">
          <div className="weakness-eyebrow">
            {lead ? "Worth investigating" : tacticalTitle}
          </div>
          <h2>
            {lead
              ? "Immediate mating patterns deserve a closer look."
              : "What your games can tell us about mating threats"}
          </h2>
          <p>
            {lead
              ? "Review when a mate was missed or an immediate mating reply was allowed. The board shows what happened. Finding out why takes a separate review."
              : fresh
                ? "The observations below reflect the positions that could be checked in this scope."
                : "Current tactical evidence is unavailable while the game scope is empty or being updated."}
          </p>
          <div className="weakness-metrics">
            {Object.entries(mateRules).map(([rule, name]) => {
              const metric = fresh ? snapshot?.metrics[rule] : undefined;
              return (
                <div key={rule}>
                  <strong>{metric?.known ? metric.errors : "—"}</strong>
                  <span>{name}</span>
                  <small>
                    {metric?.known
                      ? `Across ${metric.known} known opportunities`
                      : "No known opportunities yet"}
                  </small>
                  {findings.some((item) => item.rule === rule) && (
                    <button
                      className="performance-link"
                      onClick={() => show("Adaptive Card", { candidate: rule })}
                    >
                      Explore positions
                    </button>
                  )}
                </div>
              );
            })}
          </div>
          {representative && (
            <div className="weakness-example">
              {placement && (turn === "w" || turn === "b") && (
                <div className="viewer-board-slot">
                  <Board
                    position={{
                      placement,
                      turn: turn === "w" ? "white" : "black",
                    }}
                    flipped={turn === "b"}
                    ply={representative.ply}
                  />
                </div>
              )}
              <div>
                <h3>From one of your games</h3>
                <p>{lead.statement}</p>
                {positionLink(representative)}
              </div>
            </div>
          )}
          {lead && (
            <Button
              variant="primary"
              onClick={() => show("Adaptive Card", { candidate: lead.rule })}
            >
              Investigate this pattern →
            </Button>
          )}
          {!lead && !preparing && (
            <a className="button button-primary" href="/analysis/games">
              Review your games →
            </a>
          )}
        </Card>
        <section>
          <h3>Other insights</h3>
          <details
            className="weakness-disclosure"
            open={insight === "conversion" || undefined}
          >
            <summary>Converting advantages</summary>
            {fresh && conversion ? (
              <>
                <p>
                  {outcome(
                    conversion,
                    "games with a known result after a qualifying advantage",
                  )}
                  {conversion.known ? " ended without a win." : "."}
                </p>
                {conversion.supported === false && (
                  <p>Insufficient evidence for a reliable rate.</p>
                )}
                <p>
                  {Number(snapshot?.coverage.conversion_trigger_unknown ?? 0)}{" "}
                  games with an unknown advantage trigger ·{" "}
                  {conversion.unknown ?? 0} qualifying games with an unknown
                  result.
                </p>
                {snapshot?.metrics.conversion_filtered?.known ? (
                  <p>
                    Excluding time and administrative finishes,{" "}
                    {outcome(
                      snapshot.metrics.conversion_filtered,
                      "qualifying games",
                    )}{" "}
                    ended without a win.
                  </p>
                ) : null}
                <p>
                  The first proven advantage uses the engine’s expected score of
                  at least 0.80. These outcomes can guide game review. They do
                  not establish which skill caused a missed win.
                </p>
              </>
            ) : (
              <p>No current conversion result is available for this scope.</p>
            )}
          </details>
          <details className="weakness-disclosure">
            <summary>Explore other skill areas</summary>
            <p>
              See which areas have observations or need a qualitative review.
            </p>
            <button
              className="performance-link"
              onClick={() => show("Skill Profile")}
            >
              Open skill profile →
            </button>
          </details>
          <details className="weakness-disclosure">
            <summary>Hypotheses and training reviews</summary>
            {current.map((entry) => (
              <button
                key={entry.id}
                className="weakness-row"
                onClick={() => show("Adaptive Card", hypothesisFields(entry))}
              >
                {entry.proposal.statement} <span aria-hidden="true">→</span>
              </button>
            ))}
            <button
              className="performance-link"
              onClick={() => show("Hypotheses")}
            >
              Review or create a hypothesis →
            </button>
          </details>
          {history}
        </section>
      </>
    );

  if (!hypothesis && !candidate)
    return <p>This finding is unavailable in the current scope.</p>;

  const linked =
    candidate && current.find((entry) => entry.id === candidate.hypothesis_id);
  const step = hypothesis
    ? nextStep(
        hypothesis,
        active.some((slot) => slot.hypothesis_id === hypothesis.id),
      )
    : undefined;
  const evidence = candidate?.fresh ? candidate.findings : [];
  const firstPosition = evidence.find((finding) => finding.error);
  const noteKey = hypothesis
    ? `hypothesis:${hypothesis.id}`
    : `${snapshot?.id}:${candidate?.rule}`;
  return (
    <>
      <p className="weakness-current">
        {step?.status ??
          (candidate?.fresh
            ? "Needs investigation"
            : "Evidence is being updated")}
      </p>
      <section className="weakness-disclosure">
        <h2 className="weakness-eyebrow">What we know</h2>
        <p>
          {step?.known ??
            (candidate?.fresh
              ? `${outcome(candidate.metric, "known opportunities")} were observed errors.`
              : "There is no current evidence for this finding.")}
        </p>
        <details>
          <summary>View supporting details</summary>
          {hypothesis && (
            <>
              <p>
                {hypothesis.evidence.length
                  ? `${hypothesis.evidence.length} linked observations. Open the full review to see supporting evidence and counterexamples.`
                  : "No evidence is linked to this revision yet."}
              </p>
              <button
                className="performance-link"
                onClick={() => show("Hypotheses", hypothesisFields(hypothesis))}
              >
                Open evidence and competing explanations →
              </button>
            </>
          )}
          {candidate &&
            candidate.limitations.map((limitation) => (
              <p key={limitation}>{limitation}</p>
            ))}
          {firstPosition && <p>{positionLink(firstPosition)}</p>}
          {candidate?.fresh && (
            <button
              className="performance-link"
              onClick={() => show("Hypotheses", { candidate: candidate.rule })}
            >
              All positions and counterexamples →
            </button>
          )}
        </details>
      </section>
      <section>
        <h2 className="weakness-eyebrow">What remains open</h2>
        <p>
          {step?.open ??
            "The underlying cause remains unclear. Pattern recognition, calculation oversight and time pressure require separate evidence."}
        </p>
      </section>
      <Card className="weakness-focus">
        <div className="weakness-eyebrow">Next step</div>
        <h2>
          {step?.title ??
            (linked
              ? "Review the working hypothesis"
              : firstPosition
                ? "Review your mistakes"
                : "Check the latest findings")}
        </h2>
        <p>
          {step?.description ??
            (linked
              ? "See what the saved hypothesis needs next."
              : firstPosition
                ? "Review representative positions before deciding what to train."
                : "Return to Insights for the current observations.")}
        </p>
        <Button
          variant="primary"
          onClick={() => {
            if (step) show(step.view, step.fields);
            else if (linked) show("Adaptive Card", hypothesisFields(linked));
            else if (candidate?.fresh)
              show("Hypotheses", { candidate: candidate.rule });
            else show("Insights");
          }}
        >
          {step?.action ??
            (linked
              ? "Review hypothesis"
              : firstPosition
                ? "Review positions"
                : "Back to insights")}{" "}
          →
        </Button>
      </Card>
      {hypothesis && (
        <details className="weakness-disclosure">
          <summary>More training and review options</summary>
          <div className="weakness-links">
            <button
              className="performance-link"
              onClick={() =>
                show("Hypotheses", {
                  ...hypothesisFields(hypothesis),
                  review: "validation",
                })
              }
            >
              Diagnostic validation
            </button>
            <button
              className="performance-link"
              onClick={() => show("Priorities", hypothesisFields(hypothesis))}
            >
              Manage priority
            </button>
            {(hypothesis.workflow?.can_start_intervention ||
              hypothesis.workflow?.intervention) && (
              <button
                className="performance-link"
                onClick={() =>
                  show("Effectiveness", {
                    ...hypothesisFields(hypothesis),
                    ...(!hypothesis.workflow?.intervention
                      ? { edit: "true" }
                      : {}),
                  })
                }
              >
                {hypothesis.workflow?.intervention
                  ? "Training effectiveness"
                  : hypothesis.confirmation_current
                    ? "Plan practice"
                    : "Review experimental training"}
              </button>
            )}
          </div>
          {hypothesis.workflow?.can_start_intervention &&
            !hypothesis.confirmation_current && (
              <p>
                You can approve an experiment while the diagnosis is unresolved.
                Its practice results and real-game transfer are reviewed
                separately.
              </p>
            )}
        </details>
      )}
      <details className="weakness-disclosure">
        <summary>Add a personal observation</summary>
        <textarea
          aria-label="Personal observation"
          placeholder="What did you notice?"
          value={notes[noteKey] ?? ""}
          onChange={(event) => {
            const value = event.currentTarget.value;
            setNotes((previous) => ({ ...previous, [noteKey]: value }));
          }}
        />
        <small>
          Draft while reviewing. Use the hypothesis editor to keep a record.
        </small>
      </details>
      {history}
    </>
  );
}
