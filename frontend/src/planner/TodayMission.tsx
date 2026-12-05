import { createPortal } from "react-dom";
import { useEffect, useRef, useState } from "react";
import { BonusMission, type BonusPreview } from "./BonusMission";
import { MissionCard } from "./MissionCard";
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

export function TodayMission({
  visible = true,
  bonusTarget,
}: {
  visible?: boolean;
  bonusTarget?: HTMLElement | null;
}) {
  const [preview, setPreview] = useState<BonusPreview>();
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
        if (path === "/sessions/bonus") setPreview(undefined);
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
  const bonus = preview?.day === day && visible ? preview : undefined;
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
          {bonus && (
            <MissionCard
              key={bonus.id}
              title="Bonus Mission"
              exercises={bonus.exercises}
              minutes={bonus.exercises.reduce(
                (total, exercise) => total + exercise.minutes,
                0,
              )}
              bonus
              busy={busy}
              onStart={() => {
                const { id, day, minutes, templates } = bonus;
                void submit("/sessions/bonus", { id, day, minutes, templates });
              }}
            />
          )}
          {session && (
            <SessionSummary
              key={session.id}
              session={session}
              busy={busy}
              onReset={() => void submit(`/sessions/${session.id}`)}
            />
          )}
          {!bonus &&
            (!session ||
              session.day !== day ||
              (mission?.id && session.mission_id !== mission.id)) && (
              <MissionCard
                key={mission?.id}
                title={mission?.objective}
                exercises={mission?.exercises}
                minutes={mission ? duration(mission) : undefined}
                resources={today?.resources}
                busy={busy}
                onStart={
                  mission?.id && mission.exercises.length && snapshot
                    ? () =>
                        void submit("/sessions", {
                          day,
                          mission_id: mission.id,
                        })
                    : undefined
                }
              >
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
                  today.warnings.map((warning, index) => (
                    <p className="field-error" key={index}>
                      {warning.message}
                    </p>
                  ))
                ) : (
                  <p>
                    {today.state === "rest"
                      ? "Planned rest day."
                      : "Training day. No mission is scheduled."}
                  </p>
                )}
              </MissionCard>
            )}
          {visible &&
            snapshot &&
            bonusTarget &&
            createPortal(
              <BonusMission
                key={day}
                day={day}
                refreshKey={`${session?.id ?? ""}:${session?.revision ?? ""}:${session?.status ?? ""}`}
                busy={busy}
                preview={bonus}
                setPreview={setPreview}
              />,
              bonusTarget,
            )}
        </>
      )}
    </>
  );
}
