import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "../ui/Icon";
import { Button, Card } from "../ui/components";
import type { ScheduledExercise } from "./plans";

export function MissionCard({
  title,
  exercises,
  minutes,
  resources,
  bonus,
  busy,
  onStart,
  children,
}: {
  title?: string;
  exercises?: ScheduledExercise[];
  minutes?: number;
  resources?: Record<string, string>;
  bonus?: boolean;
  busy?: boolean;
  onStart?: () => void;
  children?: ReactNode;
}) {
  const [detailsOpen, setDetailsOpen] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (bonus) heading.current?.focus();
  }, [bonus]);
  return (
    <Card className={exercises ? "dashboard-mission-art" : undefined}>
      <div className="planner-stack dashboard-mission-content">
        <header className="dashboard-mission-header">
          <h2
            className="dashboard-eyebrow dashboard-icon-label"
            ref={heading}
            tabIndex={bonus ? -1 : undefined}
          >
            <Icon name="target" />
            Today’s Mission
          </h2>
          {exercises && (
            <span className="dashboard-daily-badge">
              {bonus ? "Bonus Training" : "Daily Training"}
            </span>
          )}
        </header>
        {exercises && (
          <>
            {title && <p className="dashboard-mission-title">{title}</p>}
            <p className="dashboard-mission-meta">
              {exercises.length}{" "}
              {exercises.length === 1 ? "exercise" : "exercises"}
              <span aria-hidden="true">•</span>
              <span aria-label={`${minutes} minutes planned`}>
                {minutes} min
              </span>
            </p>
            <ol className="planner-today-exercises dashboard-exercise-list">
              {exercises.map((exercise) => (
                <li key={exercise.id}>
                  <div className="dashboard-exercise-title">
                    <Icon
                      name={
                        exercise.exercise_type === "study" ||
                        exercise.exercise_type === "review"
                          ? "book"
                          : exercise.exercise_type === "quantity"
                            ? "puzzle"
                            : "target"
                      }
                    />
                    <strong>{exercise.name}</strong>
                    <span>{exercise.minutes} min</span>
                  </div>
                </li>
              ))}
            </ol>
            {onStart && (
              <div className="dashboard-start-row">
                <Button
                  variant="primary"
                  className="dashboard-start"
                  disabled={busy}
                  onClick={onStart}
                >
                  <Icon name="training" />{" "}
                  {bonus ? "Start Bonus Mission" : "Start Training"}
                </Button>
                <Button
                  aria-expanded={detailsOpen}
                  onClick={() => setDetailsOpen((open) => !open)}
                >
                  {detailsOpen ? "Hide Details" : "View Details"}
                </Button>
              </div>
            )}
            <div className="dashboard-mission-details" hidden={!detailsOpen}>
              <ol className="planner-today-exercises">
                {exercises.map((exercise) => (
                  <li key={exercise.id}>
                    <strong>{exercise.name}</strong>
                    {exercise.instructions && <p>{exercise.instructions}</p>}
                    {exercise.resource_id &&
                      resources?.[exercise.resource_id] && (
                        <p className="field-note">
                          Resource: {resources[exercise.resource_id]}
                        </p>
                      )}
                  </li>
                ))}
              </ol>
            </div>
          </>
        )}
        {children}
      </div>
    </Card>
  );
}
