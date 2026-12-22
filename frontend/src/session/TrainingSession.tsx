import { GuidedExercise, GuidedFindings } from "./GuidedExercise";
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

      <p className="sr-only" role="status">
        {remaining <= 0 &&
          "Planned time has ended. Confirm completion when you are ready."}
      </p>
    </>
  );
}

function CurrentExercise({
  exercise,
  title,
  pendingCount,
  onAdjustQueue,
  headingRef,
  session,
  receivedAt,
  busy,
  send,
  record,
  setRecord,
  savingRecord,
  recordConflict,
  pendingOtherRecords,
  onExpiration,
}: {
  exercise: Execution;
  title?: string;
  pendingCount: number;
  onAdjustQueue: () => void;
  headingRef?: Ref<HTMLHeadingElement>;
  session: Session;
  receivedAt: number;
  busy: boolean;
  send: (command: Command) => void;
  record: RecordFields;
  setRecord: (record: RecordFields) => void;
  savingRecord: boolean;
  recordConflict: boolean;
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
  const guided = record.guided_progress;
  const waitingForGuidedSave = Boolean(guided && savingRecord);

  function submit(action: "complete" | "skip" | "finish") {
    send({
      action,
      exercise_id,
      record: savingRecord && !guided ? record : undefined,
    });
  }

  const guidance = (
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
                  className="button session-resource"
                  href={exercise.resource_url}
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  <Icon name="book" />
                  {exercise.resource_name}
                  <span className="sr-only"> (opens in a new tab)</span>
                  <Icon name="external" />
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
  );

  return (
    <div className="planner-stack">
      <header className="session-current">
        <div className="session-heading">
          <Icon name="target" />
          <div>
            <h2 className="session-eyebrow">Today’s Mission</h2>
            <p className="dashboard-mission-title">
              {title || "Training session"}
            </p>
            <p className="field-note">
              {session.kind === "bonus" ? "Bonus Mission" : "Regular Mission"} ·{" "}
              {session.running ? "In progress" : "Paused"}
            </p>
          </div>
        </div>
        <div className="session-timing">
          <Icon name="clock" />
          <div className="session-clock">
            <Timer
              activeMs={exercise.active_ms}
              minutes={exercise.planned_minutes}
              running={session.running}
              receivedAt={receivedAt}
              onExpiration={onExpiration}
            />
          </div>
          <div className="session-timer-actions">
            <Button
              className="session-icon-button"
              aria-label={session.running ? "Pause timer" : "Resume timer"}
              title={session.running ? "Pause timer" : "Resume timer"}
              aria-disabled={busy}
              onClick={() => {
                if (!busy)
                  send({ action: session.running ? "pause" : "resume" });
              }}
            >
              <Icon name={session.running ? "pause" : "training"} />
            </Button>
            <Button
              className="session-icon-button"
              ref={confirmFinish ? undefined : finishFocus}
              aria-label="End session early"
              title="End session early"
              disabled={busy || Boolean(confirmFinish)}
              onClick={() => setConfirmFinish(true)}
            >
              <Icon name="stop" />
            </Button>
          </div>
        </div>
      </header>
      <div className="session-progress">
        <p>
          Exercise {session.exercises.length - pendingCount + 1} of{" "}
          {session.exercises.length}
        </p>
        {session.exercises.length <= 12 ? (
          <div
            className="session-segments"
            role="progressbar"
            aria-label="Exercises processed"
            aria-valuemin={0}
            aria-valuemax={session.exercises.length}
            aria-valuenow={session.exercises.length - pendingCount}
          >
            {session.exercises.map((item) => (
              <span
                key={item.exercise_id}
                data-current={item.exercise_id === exercise_id}
                data-processed={item.status !== "unfinished"}
                aria-hidden="true"
              />
            ))}
          </div>
        ) : (
          <progress
            aria-label="Exercises processed"
            max={session.exercises.length}
            value={session.exercises.length - pendingCount}
          />
        )}
        <p className="field-note">{pendingCount} remaining</p>
      </div>
      <div className="session-exercise-heading">
        <Icon name="clipboard" />
        <div>
          <p className="field-note">Current Exercise</p>
          <h3 ref={headingRef} tabIndex={-1}>
            {definition.name}
          </h3>
        </div>
      </div>
      {guided && (
        <GuidedExercise
          progress={guided}
          steps={exercise.guided_steps}
          minutes={exercise.planned_minutes}
          busy={busy || recordConflict}
          saving={savingRecord}
          recordConflict={recordConflict}
          guidance={guidance}
          onChange={(guided_progress) =>
            setRecord({ ...record, guided_progress })
          }
          onComplete={() => submit("complete")}
        />
      )}
      <div className="planner-actions session-main-actions">
        {!guided && (
          <Button
            variant="primary"
            disabled={busy}
            onClick={() => submit("complete")}
          >
            <Icon name="check" /> Complete exercise
          </Button>
        )}
        <Button
          disabled={busy || waitingForGuidedSave}
          onClick={() => submit("skip")}
        >
          <Icon name="skip" /> Skip exercise
        </Button>
        <Button onClick={onAdjustQueue}>
          <Icon name="adjust" /> Adjust Queue
        </Button>
      </div>
      {confirmFinish && (
        <div
          className="session-confirmation planner-stack"
          role="group"
          aria-label="End session early"
        >
          <p>Finish this session with the remaining exercises unfinished?</p>
          {(pendingOtherRecords || waitingForGuidedSave) && (
            <p>Waiting for exercise records to be saved.</p>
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
              disabled={busy || pendingOtherRecords || waitingForGuidedSave}
              onClick={() => submit("finish")}
            >
              Confirm finish
            </Button>
          </div>
        </div>
      )}
      {!guided && guidance}
      <div className="session-disclosures">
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
        <div className="session-record">
          <Button
            aria-expanded={showRecord}
            onClick={() => setShowRecord(!showRecord)}
          >
            Result, difficulty and notes
          </Button>
          {showRecord && (
            <fieldset
              className="planner-stack"
              disabled={busy || recordConflict}
            >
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
            disabled={busy || Boolean(draft?.guided_progress)}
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
  const queue = useRef<HTMLDetailsElement>(null);
  const { drafts, warning, conflicts, discard, edit } = useRecordDrafts(
    session,
    onRecordSaved,
  );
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
    <Card className="mission-panel session-panel session-panel-active">
      <div className="planner-stack">
        <CurrentExercise
          key={current.exercise_id}
          exercise={current}
          title={title}
          pendingCount={pending.length}
          onAdjustQueue={() => {
            if (queue.current) {
              queue.current.open = !queue.current.open;
              if (queue.current.open)
                queue.current.querySelector("summary")?.focus();
            }
          }}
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
              guided_progress: current.guided_progress,
            }
          }
          setRecord={(record) => edit(currentId, record)}
          savingRecord={Boolean(drafts[currentId])}
          recordConflict={conflicts.includes(currentId)}
          pendingOtherRecords={Object.keys(drafts).some(
            (key) => key !== currentId,
          )}
          onExpiration={() =>
            sound.signal(currentId, current.duration_revision)
          }
        />
        <div className="session-disclosures">
          {warning && (
            <p className="field-error" role="alert">
              {warning}
            </p>
          )}
          {conflicts.map((exerciseId) => {
            const exercise = session.exercises.find(
              (item) => item.exercise_id === exerciseId,
            );
            const progress = drafts[exerciseId]?.guided_progress;
            return (
              <div key={exerciseId} className="planner-stack">
                <p className="field-error" role="alert">
                  The record for {exercise?.definition.name} changed before this
                  draft could be saved.
                </p>
                {exercise && progress && (
                  <GuidedFindings
                    progress={progress}
                    steps={exercise.guided_steps}
                  />
                )}
                <Button onClick={() => discard(exerciseId)}>
                  Discard draft and use saved progress
                </Button>
              </div>
            );
          })}
          <details className="session-disclosure" ref={queue}>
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
        <header className="session-summary-header">
          <div className="session-heading">
            <Icon name="checkCircle" />
            <div>
              <h2 ref={headingRef} tabIndex={-1} className="session-eyebrow">
                Session summary
              </h2>
              {title && <p className="dashboard-mission-title">{title}</p>}
              <p className="field-note">
                {session.kind === "bonus" ? "Bonus Mission" : "Regular Mission"}{" "}
                · {session.day}
              </p>
            </div>
          </div>
          <p className="session-outcome" data-state={session.status}>
            <Icon name={session.status === "completed" ? "check" : "partial"} />
            <span>
              {outcome}
              {session.corrected && " · Corrected"}
            </span>
          </p>
        </header>
        <div className="session-summary-body">
          <dl className="session-summary-metrics">
            <div>
              <dt>
                <Icon name="target" /> Exercises
              </dt>
              <dd>
                {
                  session.exercises.filter(
                    (exercise) => exercise.status === "completed",
                  ).length
                }{" "}
                / {session.exercises.length}
              </dd>
            </div>
            <div>
              <dt>
                <Icon name="rating" /> Completion
              </dt>
              <dd>{Number(session.completion_percentage.toFixed(2))}%</dd>
            </div>
            <div>
              <dt>
                <Icon name="clock" /> Active time
              </dt>
              <dd>{elapsedLabel(Math.floor(session.active_ms / 1000))}</dd>
            </div>
            <div>
              <dt>
                <Icon name="star" /> Outcome
              </dt>
              <dd>{outcome}</dd>
            </div>
          </dl>
          <section className="session-outcome-groups">
            <h3>
              <Icon name="clipboard" /> Exercise outcomes
            </h3>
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
                        <li
                          key={exercise.exercise_id}
                          className="session-outcome-entry"
                        >
                          <strong>{exercise.definition.name}</strong>
                          <p className="field-note">
                            {status[0].toUpperCase() + status.slice(1)} ·{" "}
                            {elapsedLabel(
                              Math.floor(exercise.active_ms / 1000),
                            )}{" "}
                            active
                          </p>
                          {exercise.guided_progress && (
                            <GuidedFindings
                              progress={exercise.guided_progress}
                              steps={exercise.guided_steps}
                            />
                          )}
                          {(exercise.result ||
                            exercise.difficulty ||
                            exercise.notes) && (
                            <details open>
                              <summary>Exercise record</summary>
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
                            </details>
                          )}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              );
            })}
          </section>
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
