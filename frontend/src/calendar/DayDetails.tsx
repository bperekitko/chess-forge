import { GuidedFindings } from "../session/GuidedExercise";
import { ResetSession } from "../session/TrainingSession";
import { useLayoutEffect, useRef, useState } from "react";
import { CalendarDays } from "lucide-react";
import { CalendarState } from "./CalendarState";
import { duration, localDate, plannerRequest } from "../planner/plans";
import type { Mission } from "../planner/plans";
import type { Session } from "../session/session";
import { Button, Card } from "../ui/components";
import {
  compactActiveTime,
  fullDate,
  states,
  type CalendarDay,
  type History,
  type Outcome,
} from "./calendar";

function useEditorHeading() {
  const heading = useRef<HTMLHeadingElement>(null);
  useLayoutEffect(() => heading.current?.focus(), []);
  return heading;
}

type Submit = (path: string, body: object) => Promise<void>;

export function MissionDetails({ mission }: { mission: Mission }) {
  return (
    <>
      {mission.objective && <p>{mission.objective}</p>}
      <ol className="calendar-exercises">
        {mission.exercises.map((exercise) => (
          <li key={exercise.id}>
            <strong>{exercise.name}</strong> · {exercise.minutes} min
            {exercise.instructions && (
              <p className="session-text">{exercise.instructions}</p>
            )}
          </li>
        ))}
      </ol>
    </>
  );
}

function Outcomes({ session }: { session: Session }) {
  return (
    <ul className="calendar-exercises">
      {session.exercises.map((exercise) => (
        <li key={exercise.exercise_id}>
          <div className="calendar-record-row">
            <div>
              <strong>{exercise.definition.name}</strong>
              <small>
                {compactActiveTime(exercise.active_ms)} active ·{" "}
                {exercise.planned_minutes} min planned
                {exercise.difficulty &&
                  ` · Difficulty ${exercise.difficulty}/5`}
              </small>
            </div>
            <span>
              {exercise.status[0].toUpperCase() + exercise.status.slice(1)}
            </span>
          </div>
          {exercise.guided_progress && (
            <GuidedFindings
              progress={exercise.guided_progress}
              steps={exercise.guided_steps}
            />
          )}
          {(exercise.result ||
            exercise.notes ||
            exercise.definition.instructions) && (
            <details>
              <summary>
                {exercise.result || exercise.notes
                  ? "Result and notes"
                  : "Original instructions"}
              </summary>
              {exercise.result && (
                <p className="session-text">Result: {exercise.result}</p>
              )}
              {exercise.notes && (
                <p className="session-text">Notes: {exercise.notes}</p>
              )}
              {exercise.definition.instructions && (
                <p className="session-text">
                  Instructions: {exercise.definition.instructions}
                </p>
              )}
            </details>
          )}
        </li>
      ))}
    </ul>
  );
}

function OutcomeForm({
  entries,
  submit,
  close,
  label,
  title,
}: {
  entries: { name: string; outcome: Outcome }[];
  submit: (outcomes: Outcome[]) => Promise<void>;
  close: (saved: boolean) => void;
  label: string;
  title: string;
}) {
  const [outcomes, setOutcomes] = useState(
    entries.map(({ outcome }) => outcome),
  );
  const [busy, setBusy] = useState(false);

  const heading = useEditorHeading();

  function edit(index: number, patch: Partial<Outcome>) {
    setOutcomes((previous) =>
      previous.map((outcome, position) =>
        position === index ? { ...outcome, ...patch } : outcome,
      ),
    );
  }

  return (
    <form
      className="planner-stack"
      onSubmit={(event) => {
        event.preventDefault();
        setBusy(true);
        void submit(outcomes)
          .then(
            () => close(true),
            () => undefined,
          )
          .finally(() => setBusy(false));
      }}
    >
      <h3 ref={heading} tabIndex={-1}>
        {title}
      </h3>
      {outcomes.map((item, index) => (
        <fieldset
          key={item.exercise_id}
          disabled={busy}
          className="calendar-outcome"
        >
          <legend>{entries[index].name}</legend>
          <label>
            Outcome
            <select
              value={item.status}
              onChange={(event) =>
                edit(index, { status: event.target.value as Outcome["status"] })
              }
            >
              <option value="unfinished">Unfinished</option>
              <option value="completed">Completed</option>
              <option value="skipped">Skipped</option>
            </select>
          </label>
          <label>
            Actual active time (seconds)
            <input
              type="number"
              required
              min={0}
              max={9007199254740}
              step="0.001"
              defaultValue={item.active_ms / 1000}
              onChange={(event) =>
                edit(index, {
                  active_ms: Math.round(event.target.valueAsNumber * 1000),
                })
              }
            />
          </label>
          <label>
            Result
            <input
              maxLength={4000}
              value={item.result}
              onChange={(event) => edit(index, { result: event.target.value })}
            />
          </label>
          <label>
            Notes
            <textarea
              maxLength={4000}
              value={item.notes}
              onChange={(event) => edit(index, { notes: event.target.value })}
            />
          </label>
          <label>
            Difficulty
            <select
              value={item.difficulty ?? ""}
              onChange={(event) =>
                edit(index, { difficulty: Number(event.target.value) || null })
              }
            >
              <option value="">Not recorded</option>
              {[1, 2, 3, 4, 5].map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          </label>
        </fieldset>
      ))}
      <div className="planner-actions">
        <Button type="submit" variant="primary" disabled={busy}>
          {label}
        </Button>
        <Button disabled={busy} onClick={() => close(false)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

function SessionDetails({
  history,
  submit,
  reset,
}: {
  history: History;
  submit: Submit;
  reset: (id: string) => Promise<void>;
}) {
  const { session, manual, changes } = history;
  const [editing, setEditing] = useState<number>();
  const heading = useRef<HTMLHeadingElement>(null);
  const correctionButton = useRef<HTMLButtonElement>(null);
  const returnToCorrection = useRef(false);
  useLayoutEffect(() => {
    if (editing === undefined && returnToCorrection.current) {
      correctionButton.current?.focus();
      returnToCorrection.current = false;
    }
  }, [editing]);
  const [resetting, setResetting] = useState(false);
  const status =
    session.status === "in_progress"
      ? session.running
        ? "In progress · Running"
        : "In progress · Paused"
      : states[session.status];
  const revision = changes.at(-1)?.id ?? 0;
  return (
    <section className="planner-stack calendar-session">
      <h3 tabIndex={-1} ref={heading}>
        {session.kind === "bonus" ? "Bonus Mission" : "Recorded session"}
      </h3>
      <p>
        {status} · {compactActiveTime(session.active_ms)} active ·{" "}
        {session.completion_percentage.toFixed(2)}% completion
      </p>
      {(manual || changes.length > 0) && (
        <p>
          {[
            manual && "Manually recorded",
            changes.some((change) => change.before) && "Corrected",
          ]
            .filter(Boolean)
            .join(" · ")}
        </p>
      )}
      <Outcomes session={session} />
      {session.status !== "in_progress" &&
        (editing !== undefined ? (
          <OutcomeForm
            label="Save correction"
            title="Correct session"
            close={(saved) => {
              if (saved) heading.current?.focus();
              else returnToCorrection.current = true;
              setEditing(undefined);
            }}
            entries={session.exercises.map(
              ({
                exercise_id,
                status,
                active_ms,
                result,
                notes,
                difficulty,
                definition,
              }) => ({
                name: definition.name,
                outcome: {
                  exercise_id,
                  status,
                  active_ms,
                  result,
                  notes,
                  difficulty,
                },
              }),
            )}
            submit={(exercises) =>
              submit(`/sessions/${session.id}/corrections`, {
                revision: editing,
                exercises,
              })
            }
          />
        ) : (
          <div className="calendar-session-actions">
            <Button ref={correctionButton} onClick={() => setEditing(revision)}>
              Correct session
            </Button>
          </div>
        ))}
      {session.kind === "bonus" &&
        session.status !== "in_progress" &&
        editing === undefined && (
          <ResetSession
            busy={resetting}
            onReset={() => {
              setResetting(true);
              void reset(session.id).finally(() => setResetting(false));
            }}
          />
        )}
      {changes.length > 0 && (
        <details>
          <summary>History of changes ({changes.length})</summary>
          {changes.map((change) => (
            <details key={change.id}>
              <summary>
                {new Date(change.recorded_at).toLocaleString("en")} ·{" "}
                {change.before ? "Correction" : "Manual recording"}
              </summary>
              {change.before && (
                <>
                  <h4>Previous values</h4>
                  <Outcomes session={change.before} />
                </>
              )}
              <h4>Recorded values</h4>
              <Outcomes session={change.after} />
            </details>
          ))}
        </details>
      )}
    </section>
  );
}

function RescheduleForm({
  day,
  submit,
  close,
}: {
  day: CalendarDay;
  submit: Submit;
  close: (saved: boolean) => void;
}) {
  const heading = useEditorHeading();
  const [destination, setDestination] = useState("");
  const [budget, setBudget] = useState("");
  const [approved, setApproved] = useState(false);
  const [confirmed, setConfirmed] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const resources = new Map(
    day.mission?.exercises.flatMap((exercise) =>
      exercise.resource_id
        ? [[exercise.resource_id, exercise.name] as const]
        : [],
    ),
  );
  return (
    <form
      className="planner-stack"
      onSubmit={(event) => {
        event.preventDefault();
        setBusy(true);
        void submit(`/${day.day}/reschedule`, {
          version_id: day.version_id,
          destination,
          adjusted_minutes: approved ? Number(budget) : null,
          confirmed_resources: confirmed,
        })
          .then(
            () => close(true),
            () => undefined,
          )
          .finally(() => setBusy(false));
      }}
    >
      <h3 ref={heading} tabIndex={-1}>
        Reschedule mission
      </h3>
      <label>
        Destination date
        <input
          type="date"
          required
          min={localDate()}
          value={destination}
          onChange={(event) => {
            setDestination(event.target.value);
            setApproved(false);
            setConfirmed([]);
          }}
        />
      </label>
      <label>
        <input
          type="checkbox"
          checked={approved}
          disabled={!destination}
          onChange={(event) => setApproved(event.target.checked)}
        />{" "}
        Approve a budget override for this date
      </label>
      {approved && (
        <label>
          Approved minutes
          <input
            type="number"
            min={1}
            max={1440}
            required
            value={budget}
            onChange={(event) => setBudget(event.target.value)}
          />
        </label>
      )}
      {Array.from(resources, ([id, name]) => (
        <label key={id}>
          <input
            type="checkbox"
            disabled={!destination}
            checked={confirmed.includes(id)}
            onChange={(event) =>
              setConfirmed(
                event.target.checked
                  ? [...confirmed, id]
                  : confirmed.filter((value) => value !== id),
              )
            }
          />{" "}
          Confirm resource access for {name} on this date
        </label>
      ))}
      <div className="planner-actions">
        <Button type="submit" variant="primary" disabled={busy}>
          Move mission
        </Button>
        <Button disabled={busy} onClick={() => close(false)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

export function DayDetails({
  day,
  refresh,
}: {
  day: CalendarDay;
  refresh: () => void;
}) {
  const [form, setForm] = useState<"record" | "move">();
  const [error, setError] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const recordButton = useRef<HTMLButtonElement>(null);
  const moveButton = useRef<HTMLButtonElement>(null);
  const returnToAction = useRef<typeof form>(undefined);
  useLayoutEffect(() => {
    if (!form && returnToAction.current) {
      const trigger =
        returnToAction.current === "move" ? moveButton : recordButton;
      (trigger.current ?? heading.current)?.focus();
      returnToAction.current = undefined;
    }
  }, [form]);

  const close = (saved: boolean) => {
    if (saved) heading.current?.focus();
    else returnToAction.current = form;
    setForm(undefined);
    setError("");
  };

  async function submit(path: string, body: object) {
    setError("");
    try {
      await plannerRequest(`/calendar${path}`, { method: "POST", body });
      refresh();
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Unable to update training history.",
      );
      throw failure;
    }
  }

  async function reset(id: string) {
    setError("");
    try {
      await plannerRequest(`/sessions/${id}`, { method: "DELETE" });
      refresh();
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : "Unable to reset the bonus session.",
      );
    }
  }

  return (
    <Card className="calendar-details">
      <div className="planner-stack">
        <header className="calendar-detail-head">
          <div>
            <p className="calendar-detail-label">
              <CalendarDays size={20} aria-hidden="true" /> Selected Day
            </p>
            <h2 tabIndex={-1} ref={heading}>
              <time dateTime={day.day}>
                {fullDate(day.day, {
                  weekday: "long",
                  day: "numeric",
                  month: "long",
                })}
              </time>
            </h2>
            <p className="calendar-secondary">{day.day.slice(0, 4)}</p>
          </div>
          <span
            className="calendar-swatch calendar-status-label"
            data-state={day.state}
          >
            <CalendarState state={day.state} /> {states[day.state]}
          </span>
        </header>
        {(day.mission || day.sessions.length > 0) && (
          <dl className="calendar-day-metrics">
            <div>
              <dt>Active time</dt>
              <dd>{compactActiveTime(day.active_ms)}</dd>
            </div>
            {day.mission && (
              <div>
                <dt>Planned budget</dt>
                <dd>{day.budget_minutes} min</dd>
              </div>
            )}
          </dl>
        )}
        {day.state === "rest" && !day.mission && (
          <p className="calendar-secondary">No regular mission scheduled.</p>
        )}
        {day.sessions.map((history) => (
          <SessionDetails
            key={history.session.id}
            history={history}
            reset={reset}
            submit={submit}
          />
        ))}
        {day.mission && (
          <section className="calendar-detail-section">
            <h3>
              {day.sessions.length
                ? "Original scheduled mission"
                : "Scheduled mission"}
            </h3>
            <details open={day.sessions.length === 0 || undefined}>
              <summary>Exercises · {duration(day.mission)} min planned</summary>
              <MissionDetails mission={day.mission} />
            </details>
          </section>
        )}
        {day.moves.map((move, index) => (
          <details key={index}>
            <summary>
              Moved from {move.source} to {move.destination}
            </summary>
            <p>{new Date(move.recorded_at).toLocaleString("en")}</p>
            {move.mission && <MissionDetails mission={move.mission} />}
          </details>
        ))}
        {error && <p role="alert">{error}</p>}
        {!form && (day.can_record || day.can_reschedule) && (
          <div className="planner-actions">
            {day.can_record && (
              <Button ref={recordButton} onClick={() => setForm("record")}>
                Record past training
              </Button>
            )}
            {day.can_reschedule && (
              <Button ref={moveButton} onClick={() => setForm("move")}>
                Reschedule mission
              </Button>
            )}
          </div>
        )}
        {form === "move" && (
          <RescheduleForm day={day} submit={submit} close={close} />
        )}
        {form === "record" && day.mission && (
          <OutcomeForm
            label="Save manual session"
            title="Record past training"
            close={close}
            entries={day.mission.exercises.flatMap((exercise) =>
              exercise.id
                ? [
                    {
                      name: exercise.name,
                      outcome: {
                        exercise_id: exercise.id,
                        status: "unfinished",
                        active_ms: 0,
                        result: "",
                        notes: "",
                        difficulty: null,
                      },
                    },
                  ]
                : [],
            )}
            submit={(exercises) =>
              submit(`/${day.day}/manual`, {
                revision: 0,
                mission_id: day.mission?.id,
                version_id: day.version_id,
                exercises,
              })
            }
          />
        )}
      </div>
    </Card>
  );
}
