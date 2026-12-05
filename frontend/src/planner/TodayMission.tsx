import { useEffect, useRef, useState } from "react";
import { BonusMission } from "./BonusMission";
import { Icon } from "../ui/Icon";
import { Button, Card } from "../ui/components";
import { SessionSummary, TrainingSession } from "../session/TrainingSession";
import type { Command, RecordFields, Session } from "../session/session";
import {
  duration,
  errorText,
  localDate,
  plannerRequest,
  type Today,
} from "./plans";

export function TodayMission({ visible = true }: { visible?: boolean }) {
  const [day, setDay] = useState(localDate);
  const [today, setToday] = useState<Today>();
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [snapshot, setSnapshot] = useState<{
    session: Session | null;
    receivedAt: number;
  }>();
  const [sessionError, setSessionError] = useState("");
  const [syncFailed, setSyncFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const submitting = useRef(false);
  const commandCount = useRef(0);

  function accept(session: Session | null) {
    setSnapshot({ session, receivedAt: performance.now() });
  }

  useEffect(() => {
    const timer = window.setInterval(() => setDay(localDate()), 15_000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    if (!visible) return;
    const controller = new AbortController();
    void plannerRequest<Today>(
      `/today?day=${day}`,
      undefined,
      controller.signal,
    ).then(
      (result) => {
        if (!controller.signal.aborted) {
          setFailed(false);
          setToday(result);
        }
      },
      () => {
        if (!controller.signal.aborted) setFailed(true);
      },
    );
    return () => controller.abort();
  }, [day, attempt, visible]);

  const displayedSession = snapshot?.session;
  const previousSummaryDay =
    displayedSession &&
    displayedSession.status !== "in_progress" &&
    displayedSession.day !== day
      ? displayedSession.day
      : undefined;

  useEffect(() => {
    if (busy) return;
    const controller = new AbortController();
    let interval: number;
    async function sync() {
      const beforeCommand = commandCount.current;
      try {
        let session = await plannerRequest<Session | null>(
          `/sessions?day=${day}`,
          undefined,
          controller.signal,
        );
        if (!session && previousSummaryDay && !controller.signal.aborted) {
          session = await plannerRequest<Session | null>(
            `/sessions?day=${previousSummaryDay}`,
            undefined,
            controller.signal,
          );
        }
        if (
          !controller.signal.aborted &&
          !submitting.current &&
          beforeCommand === commandCount.current
        ) {
          const receivedAt = performance.now();
          setSyncFailed(false);
          setSnapshot({ session, receivedAt });
        }
      } catch {
        if (
          !controller.signal.aborted &&
          !submitting.current &&
          beforeCommand === commandCount.current
        ) {
          setSyncFailed(true);
        }
      } finally {
        if (!controller.signal.aborted)
          interval = window.setTimeout(sync, 2500);
      }
    }
    void sync();
    return () => {
      controller.abort();
      window.clearTimeout(interval);
    };
  }, [day, busy, visible, previousSummaryDay]);

  function acceptRecord(
    sessionId: string,
    exerciseId: string,
    record: RecordFields,
  ) {
    commandCount.current += 1;
    setSnapshot((previous) => {
      if (
        previous?.session?.id !== sessionId ||
        previous.session.status !== "in_progress"
      ) {
        return previous;
      }
      return {
        ...previous,
        session: {
          ...previous.session,
          exercises: previous.session.exercises.map((exercise) =>
            exercise.exercise_id === exerciseId &&
            exercise.status === "unfinished"
              ? { ...exercise, ...record }
              : exercise,
          ),
        },
      };
    });
  }

  async function submit(path: string, body?: object) {
    if (submitting.current) return;
    submitting.current = true;
    commandCount.current += 1;
    setBusy(true);
    setSessionError("");
    try {
      if (body) {
        accept(await plannerRequest<Session>(path, { method: "POST", body }));
      } else {
        await plannerRequest<void>(path, { method: "DELETE" });
        accept(null);
        setToday(undefined);
        setAttempt((value) => value + 1);
      }
    } catch (error) {
      setSessionError(errorText(error));
      setAttempt((value) => value + 1);
    } finally {
      submitting.current = false;
      setBusy(false);
    }
  }

  const mission = today?.day === day ? today.mission : null;
  const session = snapshot?.session;
  const active = session?.status === "in_progress" ? session : null;
  return (
    <>
      {syncFailed && (
        <Card>
          <p role="alert">
            Unable to synchronize the training session. Retrying…
          </p>
        </Card>
      )}
      {sessionError && (
        <Card>
          <p role="alert">{sessionError}</p>
          <Button onClick={() => setSessionError("")}>Dismiss</Button>
        </Card>
      )}
      {active && snapshot ? (
        <TrainingSession
          key={active.id}
          session={active}
          receivedAt={snapshot.receivedAt}
          busy={busy}
          onRecordSaved={(exerciseId, record) =>
            acceptRecord(active.id, exerciseId, record)
          }
          send={(command: Command) =>
            void submit(`/sessions/${active.id}`, {
              ...command,
              revision: active.revision,
            })
          }
        />
      ) : (
        <>
          {session && (
            <SessionSummary
              key={session.id}
              session={session}
              busy={busy}
              onReset={() => void submit(`/sessions/${session.id}`)}
            />
          )}
          {(!session ||
            session.day !== day ||
            (mission?.id && session.mission_id !== mission.id)) && (
            <Card className={mission ? "dashboard-mission-art" : undefined}>
              <div className="planner-stack">
                <h2 className="dashboard-eyebrow">Today’s mission</h2>
                {failed ? (
                  <>
                    <p className="field-error">
                      Unable to load today’s training.
                    </p>
                    <div>
                      <Button
                        onClick={() => {
                          setFailed(false);
                          setAttempt((value) => value + 1);
                        }}
                      >
                        Retry today’s training
                      </Button>
                    </div>
                  </>
                ) : today?.day !== day ? (
                  <p className="field-note">Loading today’s training…</p>
                ) : mission ? (
                  <>
                    {mission.objective && (
                      <p className="dashboard-mission-title dashboard-icon-label">
                        <Icon name="target" />
                        {mission.objective}
                      </p>
                    )}
                    <p className="field-note">
                      <span>{duration(mission)} minutes planned</span> ·{" "}
                      {mission.exercises.length}{" "}
                      {mission.exercises.length === 1
                        ? "exercise"
                        : "exercises"}
                    </p>
                    {!!mission.exercises.length && mission.id && snapshot && (
                      <div>
                        <Button
                          className="button button-primary dashboard-start"
                          disabled={busy}
                          onClick={() =>
                            void submit("/sessions", {
                              day,
                              mission_id: mission.id,
                            })
                          }
                        >
                          <Icon name="training" /> Start Training
                        </Button>
                      </div>
                    )}
                    <details className="dashboard-exercises">
                      <summary>Mission details</summary>
                      <ol className="planner-today-exercises">
                        {mission.exercises.map((exercise) => (
                          <li key={exercise.id}>
                            <strong>{exercise.name}</strong> ·{" "}
                            {exercise.minutes} min
                            {exercise.resource_id && (
                              <p className="field-note">
                                Resource:{" "}
                                {today.resources[exercise.resource_id]}
                              </p>
                            )}
                            {exercise.instructions && (
                              <p>{exercise.instructions}</p>
                            )}
                          </li>
                        ))}
                      </ol>
                    </details>
                    {today.warnings.map((warning, index) => (
                      <p className="field-error" key={index}>
                        {warning.message}
                      </p>
                    ))}
                  </>
                ) : (
                  <p>
                    {today.state === "rest"
                      ? "Planned rest day."
                      : "Training day. No mission is scheduled."}
                  </p>
                )}
              </div>
            </Card>
          )}
          {visible && snapshot && (
            <BonusMission
              key={day}
              day={day}
              refreshKey={`${session?.id ?? ""}:${session?.revision ?? ""}:${session?.status ?? ""}`}
              busy={busy}
              start={(draft) => void submit("/sessions/bonus", draft)}
            />
          )}
        </>
      )}
    </>
  );
}
