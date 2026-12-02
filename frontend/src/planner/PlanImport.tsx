import { useRef, useState } from "react";
import { Button, Card } from "../ui/components";
import {
  dateLabel,
  duration,
  errorText,
  exerciseTypes,
  type Plan,
  type SavedPlan,
} from "./plans";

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
    <div className="planner-stack">
      <h3 className="configuration-heading">{plan.name}</h3>
      <p>
        {plan.starts_on} – {plan.ends_on} ·{" "}
        {preview.campaign_goal ?? "No campaign"}
      </p>
      <p>
        <strong>Objective:</strong> {plan.objective}
      </p>
      <p>
        <strong>Rationale:</strong> {plan.rationale}
      </p>
      <p>
        <strong>
          {weeks.reduce((total, [, minutes]) => total + minutes, 0)} minutes
          planned
        </strong>
      </p>
      <ul className="planner-list" aria-label="Weekly budgets">
        {weeks.map(([week, minutes]) => (
          <li key={week}>
            Week of {dateLabel(week)} · {minutes} min planned /{" "}
            {preview.weekly_budget_minutes} min available
          </li>
        ))}
      </ul>
      <ol className="planner-stack" aria-label="Training phases">
        {plan.phases.map((phase) => (
          <li key={phase.starts_on} className="planner-stack planner-exercise">
            <h4>
              <strong>{phase.name}</strong> · {phase.starts_on} –{" "}
              {phase.ends_on}
            </h4>
            {phase.objective && <p>{phase.objective}</p>}
            {phase.weeks.map((week) => (
              <details key={week.starts_on} open>
                <summary>Week of {dateLabel(week.starts_on)}</summary>
                <ul className="planner-stack">
                  {week.missions.map((mission) => (
                    <li key={mission.day}>
                      <p>
                        <strong>{dateLabel(mission.day)}</strong> ·{" "}
                        {duration(mission)} / {preview.daily_budget_minutes} min
                      </p>
                      {mission.objective && <p>{mission.objective}</p>}
                      <ol className="planner-today-exercises">
                        {mission.exercises.map((exercise, index) => (
                          <li key={index}>
                            <strong>{exercise.name}</strong> ·{" "}
                            {exerciseTypes[exercise.exercise_type]} ·{" "}
                            {exercise.minutes} min
                            {exercise.resource_id && (
                              <p>
                                Resource: {resource_names[exercise.resource_id]}
                              </p>
                            )}
                            {exercise.template_id && (
                              <p>
                                Template reference:{" "}
                                {template_names[exercise.template_id]}
                              </p>
                            )}
                            {exercise.instructions && (
                              <p>{exercise.instructions}</p>
                            )}
                            {exercise.completion_criteria && (
                              <p>
                                Completion criteria:{" "}
                                {exercise.completion_criteria}
                              </p>
                            )}
                          </li>
                        ))}
                      </ol>
                    </li>
                  ))}
                </ul>
              </details>
            ))}
          </li>
        ))}
      </ol>
    </div>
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
    <Card>
      <div className="planner-stack">
        <h2 className="configuration-heading">Import Training Plan</h2>
        <label>
          Training plan JSON file
          <input
            type="file"
            accept=".json,application/json"
            disabled={busy}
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
        <div className="planner-actions">
          <Button
            disabled={!file || busy}
            onClick={() => void submit("preview")}
          >
            Validate and preview
          </Button>
          <Button disabled={busy} onClick={onCancel}>
            Cancel import
          </Button>
        </div>
        {issues.length > 0 && (
          <ul role="alert" className="field-error">
            {issues.map((issue, index) => (
              <li key={index}>
                {issue.path !== "/" && <code>{issue.path} · </code>}
                {issue.message}
              </li>
            ))}
          </ul>
        )}
        {preview && (
          <>
            <PlanPreview preview={preview} />
            {preview.confirmations.length > 0 && (
              <fieldset className="planner-stack" disabled={busy}>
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
            <div className="planner-actions">
              <Button
                className="button button-primary"
                disabled={
                  busy || selected.length !== preview.confirmations.length
                }
                onClick={() => void submit("commit")}
              >
                Approve and save inactive plan
              </Button>
            </div>
          </>
        )}
        {busy && <p role="status">Working…</p>}
      </div>
    </Card>
  );
}
