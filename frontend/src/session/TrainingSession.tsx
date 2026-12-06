import { useRecordDrafts } from "./recordDrafts";
import { useTimerSound } from "./timerSound";
import { useEffect, useState } from "react";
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
        {remaining > 0 ? "Time left" : "Overtime"}{" "}
        {elapsedLabel(
          remaining > 0
            ? Math.ceil(remaining / 1000)
            : Math.floor(-remaining / 1000),
        )}
      </p>
      <p className="field-note">
        {minutes} min planned · {elapsedLabel(Math.floor(elapsed / 1000))}{" "}
        active
        {!running && " · Paused"}
      </p>
      <p role="status">
        {remaining <= 0 &&
          "Planned time has ended. Confirm completion when you are ready."}
      </p>
    </>
  );
}

function CurrentExercise({
  exercise,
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
  const [confirmFinish, setConfirmFinish] = useState(false);
  const [showRecord, setShowRecord] = useState(
    Boolean(record.result || record.notes || record.difficulty),
  );
  const { definition, exercise_id } = exercise;

  function submit(action: "complete" | "skip" | "finish") {
    send({ action, exercise_id, record: savingRecord ? record : undefined });
  }

  return (
    <div className="planner-stack">
      <h3>{definition.name}</h3>
      <Timer
        activeMs={exercise.active_ms}
        minutes={exercise.planned_minutes}
        running={session.running}
        receivedAt={receivedAt}
        onExpiration={onExpiration}
      />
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
      <dl className="configuration-summary session-text">
        {definition.completion_criteria && (
          <div>
            <dt>Completion criteria</dt>
            <dd>{definition.completion_criteria}</dd>
          </div>
        )}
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
      <div className="planner-actions">
        <Button disabled={busy} onClick={() => submit("complete")}>
          Complete exercise
        </Button>
        <Button
          disabled={busy}
          onClick={() => send({ action: session.running ? "pause" : "resume" })}
        >
          {session.running ? "Pause timer" : "Resume timer"}
        </Button>
        <Button disabled={busy} onClick={() => submit("skip")}>
          Skip exercise
        </Button>
      </div>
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
            {savingRecord
              ? "Saving record…"
              : "Changes are saved automatically."}
          </p>
        </fieldset>
      )}
      <div className="planner-actions">
        {confirmFinish ? (
          <>
            <p>Finish this session with the remaining exercises unfinished?</p>
            {pendingOtherRecords && (
              <p>Waiting for other exercise records to be saved.</p>
            )}
            <Button
              disabled={busy || pendingOtherRecords}
              onClick={() => submit("finish")}
            >
              Confirm finish
            </Button>
            <Button disabled={busy} onClick={() => setConfirmFinish(false)}>
              Keep training
            </Button>
          </>
        ) : (
          <Button disabled={busy} onClick={() => setConfirmFinish(true)}>
            End session early
          </Button>
        )}
      </div>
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
  receivedAt,
  busy,
  send,
  onRecordSaved,
}: {
  session: Session;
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
  return (
    <Card>
      {session.kind === "bonus" && (
        <p className="dashboard-eyebrow">Bonus Mission</p>
      )}
      <div className="planner-stack">
        <h2 className="configuration-heading">Training session</h2>
        <p>
          {session.exercises.length - pending.length} of{" "}
          {session.exercises.length} exercises processed · {pending.length}{" "}
          remaining
        </p>
        <div>
          <Button onClick={() => void sound.toggle()}>{sound.label}</Button>
          {sound.unavailable && (
            <p role="status">
              Timer sound is unavailable. The visual timer is still active.
            </p>
          )}
        </div>
        {warning && <p role="alert">{warning}</p>}
        <CurrentExercise
          key={current.exercise_id}
          exercise={current}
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
        <details>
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
      </div>
    </Card>
  );
}

export function SessionSummary({
  session,
  busy,
  onReset,
}: {
  session: Session;
  busy: boolean;
  onReset: () => void;
}) {
  return (
    <Card>
      {session.kind === "bonus" && (
        <p className="dashboard-eyebrow">Bonus Mission</p>
      )}
      <div className="planner-stack">
        <h2 className="configuration-heading">Session summary</h2>
        <p>
          {session.day} ·{" "}
          {session.status === "completed" ? "Completed" : "Partial"}
          {session.corrected && " · Corrected"}
        </p>
        <dl className="configuration-summary">
          <div>
            <dt>Original planned duration</dt>
            <dd>{session.planned_minutes} min</dd>
          </div>
          <div>
            <dt>Original mission budget</dt>
            <dd>{session.budget_minutes} min</dd>
          </div>
          <div>
            <dt>Actual active duration</dt>
            <dd>{elapsedLabel(Math.floor(session.active_ms / 1000))}</dd>
          </div>
          <div>
            <dt>Completion</dt>
            <dd>{Number(session.completion_percentage.toFixed(2))}%</dd>
          </div>
        </dl>
        {(["completed", "skipped", "unfinished"] as const).map((status) => {
          const exercises = session.exercises.filter(
            (exercise) => exercise.status === status,
          );
          return (
            <div key={status}>
              <h3>
                {status[0].toUpperCase() + status.slice(1)} ({exercises.length})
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
                        <p className="session-text">Notes: {exercise.notes}</p>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          );
        })}
        <ResetSession busy={busy} onReset={onReset} />
      </div>
    </Card>
  );
}

export function ResetSession({
  busy,
  onReset,
}: {
  busy: boolean;
  onReset: () => void;
}) {
  const [confirmReset, setConfirmReset] = useState(false);
  return (
    <div className="planner-actions">
      {confirmReset ? (
        <>
          <p>
            Resetting this session permanently discards its recorded results,
            notes, difficulty ratings and training time.
          </p>
          <Button variant="destructive" disabled={busy} onClick={onReset}>
            Confirm reset
          </Button>
          <Button disabled={busy} onClick={() => setConfirmReset(false)}>
            Cancel
          </Button>
        </>
      ) : (
        <Button disabled={busy} onClick={() => setConfirmReset(true)}>
          Reset session
        </Button>
      )}
    </div>
  );
}
