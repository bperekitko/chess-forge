import { useEffect, useState } from "react";
import { Button, Card } from "../ui/components";
import {
  elapsedLabel,
  type Command,
  type Execution,
  type RecordFields,
  type Session,
} from "./session";

const emptyRecord = { result: "", notes: "", difficulty: null };

function Timer({
  activeMs,
  minutes,
  running,
  receivedAt,
}: {
  activeMs: number;
  minutes: number;
  running: boolean;
  receivedAt: number;
}) {
  const [now, setNow] = useState(() => performance.now());
  useEffect(() => {
    if (!running) return;
    const interval = window.setInterval(() => setNow(performance.now()), 200);
    return () => window.clearInterval(interval);
  }, [running]);

  const elapsed = activeMs + (running ? Math.max(0, now - receivedAt) : 0);
  const remaining = minutes * 60_000 - elapsed;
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
}: {
  exercise: Execution;
  session: Session;
  receivedAt: number;
  busy: boolean;
  send: (command: Command) => void;
}) {
  const [record, setRecord] = useState<RecordFields>({
    result: exercise.result,
    notes: exercise.notes,
    difficulty: exercise.difficulty,
  });
  const [confirmFinish, setConfirmFinish] = useState(false);
  const [showRecord, setShowRecord] = useState(
    Boolean(record.result || record.notes || record.difficulty),
  );
  const { definition, exercise_id } = exercise;

  function submit(action: "save" | "complete" | "skip" | "finish") {
    send({ action, exercise_id, record });
  }

  return (
    <div className="planner-stack">
      <h3>{definition.name}</h3>
      <Timer
        activeMs={exercise.active_ms}
        minutes={exercise.planned_minutes}
        running={session.running}
        receivedAt={receivedAt}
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
          <p className="field-note">
            Save to keep this record before leaving the exercise.
          </p>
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
          <div>
            <Button onClick={() => submit("save")}>Save exercise record</Button>
            {record.result === exercise.result &&
              record.notes === exercise.notes &&
              record.difficulty === exercise.difficulty &&
              (record.result || record.notes || record.difficulty) && (
                <span role="status"> Record saved.</span>
              )}
          </div>
        </fieldset>
      )}
      <div className="planner-actions">
        {confirmFinish ? (
          <>
            <p>Finish this session with the remaining exercises unfinished?</p>
            <Button disabled={busy} onClick={() => submit("finish")}>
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
  busy,
  send,
}: {
  exercise: Execution;
  index: number;
  length: number;
  current: boolean;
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
                record: {
                  ...emptyRecord,
                  result: exercise.result,
                  notes: exercise.notes,
                  difficulty: exercise.difficulty,
                },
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
}: {
  session: Session;
  receivedAt: number;
  busy: boolean;
  send: (command: Command) => void;
}) {
  const pending = session.exercises.filter(
    (exercise) => exercise.status === "unfinished",
  );
  const current = pending.find(
    (exercise) => exercise.exercise_id === session.current_id,
  );
  if (!current) return null;
  return (
    <Card>
      <div className="planner-stack">
        <h2 className="configuration-heading">Training session</h2>
        <p>
          {session.exercises.length - pending.length} of{" "}
          {session.exercises.length} exercises processed · {pending.length}{" "}
          remaining
        </p>
        <CurrentExercise
          key={current.exercise_id}
          exercise={current}
          session={session}
          receivedAt={receivedAt}
          busy={busy}
          send={send}
        />
        <details>
          <summary>Adjust remaining exercises</summary>
          <ol className="planner-stack">
            {pending.map((exercise, index) => (
              <QueueItem
                key={`${exercise.exercise_id}:${exercise.planned_minutes}`}
                exercise={exercise}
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

export function SessionSummary({ session }: { session: Session }) {
  return (
    <Card>
      <div className="planner-stack">
        <h2 className="configuration-heading">Session summary</h2>
        <p>
          {session.day} ·{" "}
          {session.status === "completed" ? "Completed" : "Partial"}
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
      </div>
    </Card>
  );
}
