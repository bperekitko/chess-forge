import { useEffect, useRef, useState } from "react";
import { Icon } from "../ui/Icon";
import { Button, Card } from "../ui/components";
import {
  dateLabel,
  duration,
  errorText,
  exerciseTypes,
  type Plan,
  type SavedPlan,
} from "./plans";
import { BudgetUsage, programDate } from "./trainingPresentation";

type Issue = { path: string; message: string };
type Confirmation = {
  path: string;
  day: string;
  exercise: string;
  resource: string;
};
type Preview = {
  token: string;
  plan: Plan;
  campaign_goal: string | null;
  weekly_planned_minutes: Record<string, number>;
  weekly_budget_minutes: number;
  daily_budget_minutes: number;
  resource_names: Record<string, string>;
  template_names: Record<string, string>;
  confirmations: Confirmation[];
};

class ImportError extends Error {
  constructor(
    public readonly status: number,
    public readonly issues: Issue[],
  ) {
    super(issues[0]?.message ?? "The plan import failed.");
  }
}

async function importRequest<T>(
  step: "preview" | "commit",
  body: File | string,
): Promise<T> {
  const response = await fetch(`/api/planner/imports/${step}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body,
    signal: AbortSignal.timeout(15_000),
    cache: "no-store",
  });
  const result = await response.json();
  if (!response.ok) {
    const detail: unknown = result.detail;
    const issues = Array.isArray(detail)
      ? detail.map((item) => ({
          path:
            item.path ?? (item.loc ? `/${item.loc.slice(1).join("/")}` : "/"),
          message: item.message ?? item.msg,
        }))
      : [
          {
            path: "/",
            message:
              typeof detail === "string" ? detail : "The plan import failed.",
          },
        ];
    throw new ImportError(response.status, issues);
  }
  return result as T;
}

function PlanPreview({ preview }: { preview: Preview }) {
  const { plan, resource_names, template_names } = preview;
  const weeks = Object.entries(preview.weekly_planned_minutes).sort(
    ([a], [b]) => a.localeCompare(b),
  );
  return (
    <Card className="training-card">
      <h3 className="training-preview-title">{plan.name}</h3>
      <div className="training-meta">
        <span>
          <Icon name="calendar" /> {programDate(plan.starts_on)} –{" "}
          {programDate(plan.ends_on)}
        </span>
        {preview.campaign_goal && (
          <span>
            <Icon name="flag" /> {preview.campaign_goal}
          </span>
        )}
      </div>
      {plan.objective && <p>{plan.objective}</p>}
      {plan.rationale && (
        <details>
          <summary>Rationale</summary>
          <p className="field-note">{plan.rationale}</p>
        </details>
      )}
      <h4>Weekly budgets</h4>
      <ul
        className="training-preview-list"
        role="list"
        aria-label="Weekly budgets"
      >
        {weeks.map(([week, minutes]) => (
          <li key={week} className="training-budget">
            <div className="training-toolbar">
              <span>Week of {programDate(week)}</span>
              <strong>
                {minutes} / {preview.weekly_budget_minutes} min
              </strong>
            </div>
            <BudgetUsage
              planned={minutes}
              budget={preview.weekly_budget_minutes}
              label={`Budget for week of ${programDate(week)}`}
            />
          </li>
        ))}
      </ul>
      <h4>Training phases</h4>
      <ol
        className="training-preview-list"
        role="list"
        aria-label="Training phases"
      >
        {plan.phases.map((phase, phaseIndex) => (
          <li key={phase.starts_on}>
            <details open={phaseIndex === 0}>
              <summary>
                {phase.name} · {programDate(phase.starts_on)} –{" "}
                {programDate(phase.ends_on)}
              </summary>
              <div className="training-preview-list">
                {phase.objective && (
                  <p className="field-note">{phase.objective}</p>
                )}
                {phase.weeks.map((week, weekIndex) => (
                  <details
                    key={week.starts_on}
                    open={phaseIndex === 0 && weekIndex === 0}
                  >
                    <summary>Week of {programDate(week.starts_on)}</summary>
                    <ul className="training-preview-list" role="list">
                      {week.missions.map((mission) => (
                        <li key={mission.day}>
                          <details className="training-preview-mission">
                            <summary>
                              {dateLabel(mission.day)} · {duration(mission)} /{" "}
                              {mission.adjusted_minutes ??
                                preview.daily_budget_minutes}{" "}
                              min
                              {mission.objective && (
                                <span>{mission.objective}</span>
                              )}
                            </summary>
                            <ol className="training-numbered-list">
                              {mission.exercises.map((exercise, index) => (
                                <li key={index}>
                                  <strong>{exercise.name}</strong> ·{" "}
                                  {exerciseTypes[exercise.exercise_type]} ·{" "}
                                  {exercise.minutes} min
                                  {exercise.resource_id && (
                                    <p className="field-note">
                                      Resource:{" "}
                                      {resource_names[exercise.resource_id]}
                                    </p>
                                  )}
                                  {exercise.template_id && (
                                    <p className="field-note">
                                      Template reference:{" "}
                                      {template_names[exercise.template_id]}
                                    </p>
                                  )}
                                  {exercise.instructions && (
                                    <p>{exercise.instructions}</p>
                                  )}
                                  {exercise.completion_criteria && (
                                    <p className="field-note">
                                      Completion criteria:{" "}
                                      {exercise.completion_criteria}
                                    </p>
                                  )}
                                </li>
                              ))}
                            </ol>
                          </details>
                        </li>
                      ))}
                    </ul>
                  </details>
                ))}
              </div>
            </details>
          </li>
        ))}
      </ol>
    </Card>
  );
}

export function PlanImport({
  onSaved,
  onCancel,
}: {
  onSaved: (plan: SavedPlan) => void;
  onCancel: () => void;
}) {
  const [file, setFile] = useState<File>();
  const [preview, setPreview] = useState<Preview>();
  const [selected, setSelected] = useState<string[]>([]);
  const [issues, setIssues] = useState<Issue[]>([]);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const title = useRef<HTMLHeadingElement>(null);
  const errors = useRef<HTMLDivElement>(null);
  const summary = useRef<HTMLHeadingElement>(null);
  const approval = useRef<HTMLHeadingElement>(null);
  const remaining = (preview?.confirmations.length ?? 0) - selected.length;
  const prerequisites = remaining
    ? `${remaining} resource confirmation${remaining === 1 ? "" : "s"} remaining.`
    : preview?.confirmations.length
      ? "All resource confirmations complete."
      : "No resource confirmations required.";

  useEffect(() => title.current?.focus(), []);
  useEffect(() => {
    if (issues.length) errors.current?.focus();
  }, [issues]);
  useEffect(() => {
    if (preview) summary.current?.focus();
  }, [preview]);

  async function submit(step: "preview" | "commit") {
    if (!file || submitting.current || (step === "commit" && !preview)) return;
    submitting.current = true;
    setBusy(true);
    setIssues([]);
    if (step === "preview") {
      setPreview(undefined);
      setSelected([]);
    }
    try {
      if (step === "preview") {
        setPreview(await importRequest<Preview>("preview", file));
      } else if (preview) {
        onSaved(
          await importRequest<SavedPlan>(
            "commit",
            JSON.stringify({
              token: preview.token,
              confirmations: selected,
            }),
          ),
        );
      }
    } catch (failure) {
      setIssues(
        failure instanceof ImportError
          ? failure.issues
          : [{ path: "/", message: errorText(failure) }],
      );
      if (
        failure instanceof ImportError &&
        (failure.status === 409 || failure.status === 422)
      ) {
        setPreview(undefined);
        setSelected([]);
      }
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  return (
    <div className="training-stack">
      <div>
        <Button className="training-subtle" disabled={busy} onClick={onCancel}>
          <span aria-hidden="true">‹</span> Back to programs
        </Button>
      </div>
      <Card className="training-card">
        <h2 className="training-heading" ref={title} tabIndex={-1}>
          <Icon name="library" /> Import Training Plan
        </h2>
        <p className="field-note">
          Choose a versioned JSON plan, validate it and review the schedule
          before saving.
        </p>
        <form
          className="training-upload"
          onSubmit={(event) => {
            event.preventDefault();
            void submit("preview");
          }}
        >
          <label>
            Training plan JSON file
            <input
              type="file"
              accept=".json,application/json"
              disabled={busy}
              aria-describedby={
                issues.length && !preview ? "training-import-errors" : undefined
              }
              onChange={(event) => {
                const chosen = event.target.files?.[0];
                setPreview(undefined);
                setSelected([]);
                setFile(
                  chosen && chosen.size <= 1024 * 1024 ? chosen : undefined,
                );
                setIssues(
                  chosen && chosen.size > 1024 * 1024
                    ? [
                        {
                          path: "/",
                          message: "Choose a JSON file of at most 1 MiB.",
                        },
                      ]
                    : [],
                );
              }}
            />
          </label>
          <Button
            type="submit"
            className="training-validate"
            variant={preview ? "secondary" : "primary"}
            disabled={!file || busy}
          >
            Validate and preview
          </Button>
          <Button disabled={busy} onClick={onCancel}>
            Cancel import
          </Button>
        </form>
        {issues.length > 0 && (
          <div
            className="training-notice"
            data-tone="error"
            role="alert"
            ref={errors}
            tabIndex={-1}
            id="training-import-errors"
          >
            <h3>Import could not continue</h3>
            <ul className="training-error-list">
              {issues.map((issue, index) => (
                <li key={index}>
                  {issue.message}
                  {issue.path !== "/" && <code>{issue.path}</code>}
                </li>
              ))}
            </ul>
          </div>
        )}
        {preview && (
          <div className="training-notice training-toolbar" data-tone="success">
            <div>
              <h3 ref={summary} tabIndex={-1}>
                Validation passed
              </h3>
              <p className="field-note">{prerequisites}</p>
            </div>
            <Button onClick={() => approval.current?.focus()}>
              Go to approval
            </Button>
          </div>
        )}
        {busy && <p role="status">Working…</p>}
      </Card>
      {preview && (
        <div className="training-import-layout">
          <PlanPreview preview={preview} />
          <Card className="training-card training-import-approval">
            <h3 className="training-heading" ref={approval} tabIndex={-1}>
              <Icon name="target" /> Review &amp; approval
            </h3>
            <dl className="training-budget">
              <dt>Total planned duration</dt>
              <dd>
                {Object.values(preview.weekly_planned_minutes).reduce(
                  (total, minutes) => total + minutes,
                  0,
                )}{" "}
                min
              </dd>
            </dl>
            {preview.confirmations.length > 0 && (
              <fieldset className="training-stack" disabled={busy}>
                <legend>Confirm resource access</legend>
                {preview.confirmations.map(
                  ({ path, day, exercise, resource }) => (
                    <label key={path} className="planner-check">
                      <input
                        type="checkbox"
                        checked={selected.includes(path)}
                        onChange={(event) =>
                          setSelected(
                            event.target.checked
                              ? [...selected, path]
                              : selected.filter((item) => item !== path),
                          )
                        }
                      />
                      {dateLabel(day)} · {exercise}: I can use {resource}
                    </label>
                  ),
                )}
              </fieldset>
            )}
            <p
              className="field-note"
              id="training-import-prerequisites"
              role="status"
            >
              {prerequisites}
            </p>
            <div>
              <Button
                variant="primary"
                aria-describedby="training-import-prerequisites"
                disabled={busy || remaining !== 0}
                onClick={() => void submit("commit")}
              >
                Approve and save inactive plan
              </Button>
            </div>
            <p className="field-note">
              The imported plan remains inactive until you activate it in
              Programs.
            </p>
          </Card>
        </div>
      )}
    </div>
  );
}
