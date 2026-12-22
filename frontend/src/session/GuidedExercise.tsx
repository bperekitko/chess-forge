import { useLayoutEffect, useRef, type ReactNode } from "react";
import { Button } from "../ui/components";
import { elapsedLabel, type GuidedProgress, type GuidedStep } from "./session";
import "./guidedExercise.css";

type GuidedDetails = { progress: GuidedProgress; steps: GuidedStep[] };

function Observations({ progress, steps }: GuidedDetails) {
  const recorded = steps.filter(({ id }) => progress.notes[id]?.trim());
  return recorded.length ? (
    <dl className="guided-observations">
      {recorded.map(({ id, title }) => (
        <div key={id}>
          <dt>{title}</dt>
          <dd className="session-text">{progress.notes[id]}</dd>
        </div>
      ))}
    </dl>
  ) : (
    <p className="field-note">No step notes recorded.</p>
  );
}

export function GuidedFindings({ progress, steps }: GuidedDetails) {
  const index = steps.findIndex(({ id }) => id === progress.step);
  return (
    <details className="session-disclosure">
      <summary>
        Guided progress · Step {index + 1} of {steps.length}
      </summary>
      <Observations progress={progress} steps={steps} />
    </details>
  );
}

export function GuidedExercise({
  progress,
  steps,
  minutes,
  busy,
  saving,
  recordConflict,
  onChange,
  onComplete,
  guidance,
}: GuidedDetails & {
  minutes: number;
  busy: boolean;
  saving: boolean;
  recordConflict: boolean;
  onChange: (progress: GuidedProgress) => void;
  onComplete: () => void;
  guidance: ReactNode;
}) {
  const index = steps.findIndex(({ id }) => id === progress.step);
  const step = steps[index];
  const last = index === steps.length - 1;
  const totalWeight = steps.reduce((sum, item) => sum + item.weight, 0);
  const previousWeight = steps
    .slice(0, index)
    .reduce((sum, item) => sum + item.weight, 0);
  const secondsPerWeight = (minutes * 60) / totalWeight;
  const seconds =
    Math.round((previousWeight + step.weight) * secondsPerWeight) -
    Math.round(previousWeight * secondsPerWeight);
  const note = progress.notes[step.id] ?? "";
  const heading = useRef<HTMLHeadingElement>(null);
  const focusStep = useRef(false);

  useLayoutEffect(() => {
    if (focusStep.current) {
      focusStep.current = false;
      heading.current?.focus();
    }
  }, [step.id]);

  function goTo(next: GuidedStep) {
    focusStep.current = true;
    onChange({ ...progress, step: next.id });
  }

  return (
    <section className="guided-exercise" aria-label="Guided exercise">
      <div className="guided-progress">
        <span>
          Step {index + 1} of {steps.length}
        </span>
        <div className="session-segments" aria-hidden="true">
          {steps.map(({ id }, position) => (
            <span
              key={id}
              data-current={position === index}
              data-processed={position < index}
            />
          ))}
        </div>
        <span className="field-note">
          Suggested ·{" "}
          {Number.isInteger(seconds / 60)
            ? `${seconds / 60} min`
            : elapsedLabel(seconds)}
        </span>
      </div>
      <div className="guided-focus">
        <div className="planner-stack">
          <h4 ref={heading} tabIndex={-1}>
            {step.title}
          </h4>
          <p>{step.objective}</p>
          <ul className="guided-prompts">
            {step.prompts.map((prompt) => (
              <li key={prompt}>{prompt}</li>
            ))}
          </ul>
          {step.show_guidance && guidance}
          <details key={step.id} className="session-disclosure">
            <summary>Step notes (optional)</summary>
            <label className="planner-stack">
              <span className="sr-only">Notes for {step.title}</span>
              <textarea
                maxLength={4000}
                rows={3}
                disabled={busy}
                value={note}
                onChange={(event) =>
                  onChange({
                    ...progress,
                    notes: { ...progress.notes, [step.id]: event.target.value },
                  })
                }
              />
            </label>
          </details>
          {last && <Observations progress={progress} steps={steps} />}
        </div>
        <details className="guided-outline" open>
          <summary>Exercise outline</summary>
          <ol>
            {steps.map(({ id, title }) => (
              <li key={id} aria-current={id === step.id ? "step" : undefined}>
                {title}
              </li>
            ))}
          </ol>
        </details>
      </div>
      <footer className="guided-actions">
        <Button
          disabled={busy || index === 0}
          onClick={() => goTo(steps[index - 1])}
        >
          Previous step
        </Button>
        <span className="field-note" role="status">
          {recordConflict
            ? "Draft needs attention"
            : saving
              ? "Saving progress…"
              : "Progress saved"}
        </span>
        <Button
          variant="primary"
          disabled={busy || (last && saving)}
          onClick={last ? onComplete : () => goTo(steps[index + 1])}
        >
          {last ? "Complete exercise" : "Next step"}
        </Button>
      </footer>
    </section>
  );
}
