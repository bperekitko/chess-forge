import { useEffect, useState } from "react";
import { Button, Card } from "../ui/components";
import { duration, localDate, plannerRequest, type Today } from "./plans";

export function TodayMission() {
  const [day, setDay] = useState(localDate);
  const [today, setToday] = useState<Today>();
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const timer = window.setInterval(() => setDay(localDate()), 15_000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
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
  }, [day, attempt]);

  const mission = today?.day === day ? today.mission : null;
  return (
    <Card>
      <div className="planner-stack">
        <h2 className="configuration-heading">Today’s training</h2>
        {failed ? (
          <>
            <p className="field-error">Unable to load today’s training.</p>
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
            {mission.objective && <p>{mission.objective}</p>}
            <p>
              <strong>{duration(mission)} minutes planned</strong>
            </p>
            <ol className="planner-today-exercises">
              {mission.exercises.map((exercise) => (
                <li key={exercise.id}>
                  <strong>{exercise.name}</strong> · {exercise.minutes} min
                  {exercise.resource_id && (
                    <p className="field-note">
                      Resource: {today.resources[exercise.resource_id]}
                    </p>
                  )}
                  {exercise.instructions && <p>{exercise.instructions}</p>}
                </li>
              ))}
            </ol>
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
  );
}
