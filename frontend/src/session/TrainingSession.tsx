import { useRecordDrafts } from "./recordDrafts";
import { useTimerSound } from "./timerSound";
import { useEffect, useRef, useState, type Ref } from "react";
import { Icon } from "../ui/Icon";
import { Button, Card } from "../ui/components";
import {
  elapsedLabel,
  type Command,
  type Execution,
  type RecordFields,
  type Session,
} from "./session";

function Timer({
  activeMs,
  minutes,
  running,
  receivedAt,
  onExpiration,
}: {
  activeMs: number;
  minutes: number;
  running: boolean;
  receivedAt: number;
  onExpiration: () => void;
}) {
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    if (!running) return;
    const tick = () => setNow(performance.now());
    const interval = window.setInterval(tick, 200);
    window.addEventListener("training-timer-tick", tick);
    return () => {
      window.clearInterval(interval);
      window.removeEventListener("training-timer-tick", tick);
    };
  }, [running]);

  const elapsed = activeMs + (running ? Math.max(0, now - receivedAt) : 0);
  const remaining = minutes * 60_000 - elapsed;
  const expired = remaining <= 0;
  useEffect(() => {
    if (running && expired) onExpiration();
  }, [expired, running, onExpiration]);
  return (
    <>
      <p className="session-timer" role="timer">
        <span className="session-timer-label">
          {remaining > 0 ? "Time left" : "Overtime"}
        </span>{" "}
        <span className="session-timer-value">
          {elapsedLabel(
            remaining > 0
              ? Math.ceil(remaining / 1000)
              : Math.floor(-remaining / 1000),
          )}
        </span>
      </p>
      <p className="field-note session-clock-meta">
        <span>{minutes} min planned</span>
        <span>{elapsedLabel(Math.floor(elapsed / 1000))} active</span>
      </p>
      <p className="field-note session-clock-state">
        {running ? "Running" : "Paused"}
      </p>
      <p className="sr-only" role="status">
        {remaining <= 0 &&
          "Planned time has ended. Confirm completion when you are ready."}
      </p>
    </>
  );
}

function CurrentExercise({
  exercise,
  headingRef,
  session,
  receivedAt,
  busy,
  send,
  record,
  setRecord,
  savingRecord,
  pendingOtherRecords,
  onExpiration,
}: {
  exercise: Execution;
  headingRef?: Ref<HTMLHeadingElement>;
  session: Session;
  receivedAt: number;
  busy: boolean;
  send: (command: Command) => void;
  record: RecordFields;
  setRecord: (record: RecordFields) => void;
  savingRecord: boolean;
  pendingOtherRecords: boolean;
  onExpiration: () => void;
}) {
  const [confirmFinish, setConfirmFinish] = useState<boolean | null>(null);
  const finishFocus = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (confirmFinish !== null) finishFocus.current?.focus();
  }, [confirmFinish]);
  const [showRecord, setShowRecord] = useState(
    Boolean(record.result || record.notes || record.difficulty),
  );
  const { definition, exercise_id } = exercise;

  function submit(action: "complete" | "skip" | "finish") {
    send({ action, exercise_id, record: savingRecord ? record : undefined });
  }

  return (
    <div className="planner-stack">
      <div className="session-current">
        <div>
          <p className="field-note">Current exercise</p>
          <h3 ref={headingRef} tabIndex={-1}>
            {definition.name}
          </h3>
        </div>
        <div className="session-clock">
          <Timer
            activeMs={exercise.active_ms}
            minutes={exercise.planned_minutes}
            running={session.running}
            receivedAt={receivedAt}
            onExpiration={onExpiration}
          />
        </div>
      </div>
      <div className="planner-actions session-main-actions">
        <Button
          variant="primary"
          disabled={busy}
          onClick={() => submit("complete")}
        >
          Complete exercise
        </Button>
        <Button
          className="session-pause"
          aria-disabled={busy}
          onClick={() => {
            if (!busy) send({ action: session.running ? "pause" : "resume" });
          }}
        >
          {session.running ? "Pause timer" : "Resume timer"}
        </Button>
        <Button disabled={busy} onClick={() => submit("skip")}>
          Skip exercise
        </Button>
        {!confirmFinish && (
          <Button
            ref={finishFocus}
            disabled={busy}
            onClick={() => setConfirmFinish(true)}
          >
            End session early
          </Button>
        )}
      </div>
      {confirmFinish && (
        <div
          className="session-confirmation planner-stack"
          role="group"
          aria-label="End session early"
        >
          <p>Finish this session with the remaining exercises unfinished?</p>
          {pendingOtherRecords && (
            <p>Waiting for other exercise records to be saved.</p>
          )}
          <div className="planner-actions">
            <Button
              ref={finishFocus}
              disabled={busy}
              onClick={() => setConfirmFinish(false)}
            >
              Keep training
            </Button>
            <Button
              disabled={busy || pendingOtherRecords}
              onClick={() => submit("finish")}
            >
              Confirm finish
            </Button>
          </div>
        </div>
      )}
      <div className="session-guidance">
        {(definition.instructions ||
          exercise.resource_name ||
          exercise.resource_reference) && (
          <div className="planner-stack">
            {definition.instructions && (
              <p className="session-text">{definition.instructions}</p>
            )}
            {exercise.resource_name && (
              <p>
                {exercise.resource_url ? (
                  <a
                    href={exercise.resource_url}
                    target="_blank"
                    rel="noopener noreferrer"
                  >
                    {exercise.resource_name} (opens in a new tab)
                  </a>
                ) : (
                  exercise.resource_name
                )}
              </p>
            )}
            {exercise.resource_reference && (
              <p className="session-text">{exercise.resource_reference}</p>
            )}
          </div>
        )}
        {definition.completion_criteria && (
          <div>
            <p className="field-note">Completion criteria</p>
            <p className="session-text">{definition.completion_criteria}</p>
          </div>
        )}
      </div>
      {(definition.result_metrics || definition.repetition_rules) && (
        <details className="session-disclosure">
          <summary>Exercise metrics and repetition rules</summary>
          <dl className="configuration-summary session-text">
            {definition.result_metrics && (
              <div>
                <dt>Result metrics</dt>
                <dd>{definition.result_metrics}</dd>
              </div>
            )}
            {definition.repetition_rules && (
              <div>
                <dt>Repetition rules</dt>
                <dd>{definition.repetition_rules}</dd>
              </div>
            )}
          </dl>
        </details>
      )}
      <div>
        <Button
          aria-expanded={showRecord}
          onClick={() => setShowRecord(!showRecord)}
        >
          Result, difficulty and notes
        </Button>
      </div>
      {showRecord && (
        <fieldset className="planner-stack" disabled={busy}>
          <legend>Optional exercise record</legend>
          <label className="planner-stack">
            Result
            <input
              maxLength={4000}
              value={record.result}
              onChange={(event) =>
                setRecord({ ...record, result: event.target.value })
              }
            />
          </label>
          <label className="planner-stack">
            Difficulty
            <select
              value={record.difficulty ?? ""}
              onChange={(event) =>
                setRecord({
                  ...record,
                  difficulty: event.target.value
                    ? Number(event.target.value)
                    : null,
                })
              }
            >
              <option value="">Not recorded</option>
              {[1, 2, 3, 4, 5].map((value) => (
                <option key={value}>{value}</option>
              ))}
            </select>
          </label>
          <label className="planner-stack">
            Notes
            <textarea
              maxLength={4000}
              value={record.notes}
              onChange={(event) =>
                setRecord({ ...record, notes: event.target.value })
              }
            />
          </label>
          <p className="field-note" role="status">
            {savingRecord ? "Saving record…" : "Saved automatically."}
          </p>
        </fieldset>
      )}
    </div>
  );
}

function QueueItem({
  exercise,
  index,
  length,
  current,
  draft,
  busy,
  send,
}: {
  exercise: Execution;
  index: number;
  length: number;
  current: boolean;
  draft?: RecordFields;
  busy: boolean;
  send: (command: Command) => void;
}) {
  const { exercise_id, definition } = exercise;
  const [minutes, setMinutes] = useState(String(exercise.planned_minutes));
  return (
    <li>
      <strong>{definition.name}</strong> · {exercise.planned_minutes} min
      {current && " · Current"}
      <form
        className="planner-actions"
        onSubmit={(event) => {
          event.preventDefault();
          send({ action: "duration", exercise_id, minutes: Number(minutes) });
        }}
      >
        <label>
          <span>Minutes for {definition.name}</span>{" "}
          <input
            type="number"
            min={1}
            max={1440}
            required
            disabled={busy}
            value={minutes}
            onChange={(event) => setMinutes(event.target.value)}
          />
        </label>
        <Button
          type="submit"
          disabled={busy || Number(minutes) === exercise.planned_minutes}
        >
          Apply duration
        </Button>
        <Button
          disabled={busy || index === 0}
          onClick={() => send({ action: "move", exercise_id, direction: "up" })}
        >
          Move up
        </Button>
        <Button
          disabled={busy || index === length - 1}
          onClick={() =>
            send({ action: "move", exercise_id, direction: "down" })
          }
        >
          Move down
        </Button>
        {!current && (
          <Button
            disabled={busy}
            onClick={() =>
              send({
                action: "skip",
                exercise_id,
                record: draft,
              })
            }
          >
            Skip
          </Button>
        )}
      </form>
    </li>
  );
}

export function TrainingSession({
  session,
  title,
  headingRef,
  receivedAt,
  busy,
  send,
  onRecordSaved,
}: {
  session: Session;
  title?: string;
  headingRef?: Ref<HTMLHeadingElement>;
  receivedAt: number;
  busy: boolean;
  send: (command: Command) => void;
  onRecordSaved: (exerciseId: string, record: RecordFields) => void;
}) {
  const { drafts, warning, edit } = useRecordDrafts(session, onRecordSaved);
  const sound = useTimerSound(session.id);
  const { id, running } = session;
  useEffect(() => {
    if (!running || typeof EventSource === "undefined") return;
    const source = new EventSource(`/api/planner/sessions/${id}/presence`);
    source.onmessage = () =>
      window.dispatchEvent(new Event("training-timer-tick"));
    return () => source.close();
  }, [id, running]);

  const pending = session.exercises.filter(
    (exercise) => exercise.status === "unfinished",
  );
  const current = pending.find(
    (exercise) => exercise.exercise_id === session.current_id,
  );
  if (!current) return null;
  const currentId = current.exercise_id;
  const processed = session.exercises.length - pending.length;
  return (
    <Card className="mission-panel session-panel session-panel-active">
      <div className="planner-stack">
        <header className="dashboard-mission-header">
          <h2 className="dashboard-eyebrow dashboard-icon-label">
            <Icon name="target" />
            Training session
          </h2>
          <span className="dashboard-daily-badge">
            {session.kind === "bonus" ? "Bonus Mission" : "Regular Mission"}
          </span>
        </header>
        {title && <p className="dashboard-mission-title">{title}</p>}
        <div className="session-progress">
          <p className="field-note">
            {processed} of {session.exercises.length} exercises processed ·{" "}
            {pending.length} remaining
          </p>
          <progress
            aria-label="Exercises processed"
            max={session.exercises.length}
            value={processed}
          />
        </div>
        <CurrentExercise
          key={current.exercise_id}
          exercise={current}
          headingRef={headingRef}
          session={session}
          receivedAt={receivedAt}
          busy={busy}
          send={send}
          record={
            drafts[currentId] ?? {
              result: current.result,
              notes: current.notes,
              difficulty: current.difficulty,
            }
          }
          setRecord={(record) => edit(currentId, record)}
          savingRecord={Boolean(drafts[currentId])}
          pendingOtherRecords={Object.keys(drafts).some(
            (key) => key !== currentId,
          )}
          onExpiration={() =>
            sound.signal(currentId, current.duration_revision)
          }
        />
        {warning && (
          <p className="field-error" role="alert">
            {warning}
          </p>
        )}
        <details className="session-disclosure">
          <summary>Adjust remaining exercises</summary>
          <ol className="planner-stack">
            {pending.map((exercise, index) => (
              <QueueItem
                key={`${exercise.exercise_id}:${exercise.planned_minutes}`}
                exercise={exercise}
                draft={drafts[exercise.exercise_id]}
                index={index}
                length={pending.length}
                current={exercise.exercise_id === session.current_id}
                busy={busy}
                send={send}
              />
            ))}
          </ol>
        </details>
        <details className="session-disclosure">
          <summary>Timer settings</summary>
          <Button onClick={() => void sound.toggle()}>{sound.label}</Button>
          {sound.unavailable && (
            <p role="status">
              Timer sound is unavailable. The visual timer is still active.
            </p>
          )}
        </details>
      </div>
    </Card>
  );
}

export function SessionSummary({
  session,
  title,
  headingRef,
  busy,
  onReset,
}: {
  session: Session;
  title?: string;
  headingRef?: Ref<HTMLHeadingElement>;
  busy: boolean;
  onReset: () => void;
}) {
  const outcome = session.status === "completed" ? "Completed" : "Partial";
  return (
    <Card className="mission-panel session-panel">
      <div className="planner-stack">
        <header className="dashboard-mission-header">
          <h2
            ref={headingRef}
            tabIndex={-1}
            className="dashboard-eyebrow dashboard-icon-label"
          >
            <Icon name="perfect" />
            Session summary
          </h2>
          <span className="dashboard-daily-badge">
            {session.kind === "bonus" ? "Bonus Mission" : "Regular Mission"}
          </span>
        </header>
        {title && <p className="dashboard-mission-title">{title}</p>}
        <p className="session-outcome">
          <span
            className="calendar-swatch"
            data-state={session.status}
            aria-hidden="true"
          />
          <span>
            {session.day} · {outcome}
            {session.corrected && " · Corrected"}
          </span>
        </p>
        <div className="session-summary-body">
          <dl className="session-summary-metrics">
            <div>
              <dt>Completion</dt>
              <dd>{Number(session.completion_percentage.toFixed(2))}%</dd>
            </div>
            <div>
              <dt>Actual active duration</dt>
              <dd>{elapsedLabel(Math.floor(session.active_ms / 1000))}</dd>
            </div>
          </dl>
          <div className="session-outcome-groups">
            {(["completed", "skipped", "unfinished"] as const).map((status) => {
              const exercises = session.exercises.filter(
                (exercise) => exercise.status === status,
              );
              return (
                <div key={status} className="session-outcome-group">
                  <h3>
                    {status[0].toUpperCase() + status.slice(1)} (
                    {exercises.length})
                  </h3>
                  {!!exercises.length && (
                    <ul>
                      {exercises.map((exercise) => (
                        <li key={exercise.exercise_id}>
                          <strong>{exercise.definition.name}</strong> ·{" "}
                          {elapsedLabel(Math.floor(exercise.active_ms / 1000))}{" "}
                          active
                          {exercise.result && (
                            <p className="session-text">
                              Result: {exercise.result}
                            </p>
                          )}
                          {exercise.difficulty && (
                            <p>Difficulty: {exercise.difficulty}/5</p>
                          )}
                          {exercise.notes && (
                            <p className="session-text">
                              Notes: {exercise.notes}
                            </p>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              );
            })}
          </div>
        </div>
        <details className="session-disclosure">
          <summary>Original plan and budget</summary>
          <dl className="configuration-summary">
            <div>
              <dt>Original planned duration</dt>
              <dd>{session.planned_minutes} min</dd>
            </div>
            <div>
              <dt>Original mission budget</dt>
              <dd>{session.budget_minutes} min</dd>
            </div>
          </dl>
        </details>
        <div className="session-reset">
          <ResetSession busy={busy} onReset={onReset} manageFocus />
        </div>
      </div>
    </Card>
  );
}

export function ResetSession({
  busy,
  onReset,
  manageFocus = false,
}: {
  busy: boolean;
  onReset: () => void;
  manageFocus?: boolean;
}) {
  const [confirmReset, setConfirmReset] = useState<boolean | null>(null);
  const resetFocus = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (manageFocus && confirmReset !== null) resetFocus.current?.focus();
  }, [confirmReset, manageFocus]);
  return (
    <div
      className="planner-actions"
      role={confirmReset && manageFocus ? "group" : undefined}
      aria-label={
        confirmReset && manageFocus ? "Confirm reset session" : undefined
      }
    >
      {confirmReset ? (
        <>
          <p>
            Resetting this session permanently discards its recorded results,
            notes, difficulty ratings and training time.
          </p>
          <Button variant="destructive" disabled={busy} onClick={onReset}>
            Confirm reset
          </Button>
          <Button
            ref={resetFocus}
            disabled={busy}
            onClick={() => setConfirmReset(false)}
          >
            Cancel
          </Button>
        </>
      ) : (
        <Button
          ref={resetFocus}
          disabled={busy}
          onClick={() => setConfirmReset(true)}
        >
          Reset session
        </Button>
      )}
    </div>
  );
}
