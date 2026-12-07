import { useEffect, useRef, useState } from "react";
import type { Resource } from "../library/resources";
import { Button } from "../ui/components";
import { blocked, ExerciseFields } from "./ExerciseFields";
import {
  duration,
  emptyExercise,
  exerciseDefinition,
  type Mission,
  type ScheduledExercise,
  type Template,
} from "./plans";

export function MissionEditor({
  mission,
  date,
  minimum,
  maximum,
  base,
  resources,
  templates,
  moveError,
  selectedDay,
  onApply,
  onClose,
  onRemove,
}: {
  mission?: Mission;
  date: string;
  minimum: string;
  maximum: string;
  base: (date: string) => number;
  resources: Resource[];
  templates: Template[];
  moveError: (day: string) => string | undefined;
  selectedDay: string;
  onApply: (mission: Mission) => void;
  onClose: () => void;
  onRemove: () => void;
}) {
  const [draft, setDraft] = useState<Mission>(
    mission ?? {
      day: date,
      objective: "",
      adjusted_minutes: null,
      exercises: [],
    },
  );
  const [templateId, setTemplateId] = useState("");
  const [error, setError] = useState("");
  const [adjusting, setAdjusting] = useState(draft.adjusted_minutes !== null);
  const dateInput = useRef<HTMLInputElement>(null);
  const errorMessage = useRef<HTMLParagraphElement>(null);
  const budget = draft.adjusted_minutes ?? base(draft.day);
  const total = duration(draft);

  useEffect(() => dateInput.current?.focus(), []);
  useEffect(() => {
    if (error) errorMessage.current?.focus();
  }, [error]);

  function addExercise(template?: Template) {
    const exercise: ScheduledExercise = {
      ...(template ? exerciseDefinition(template) : emptyExercise),
      template_id: template?.id ?? null,
      confirm_access: false,
    };
    setDraft({ ...draft, exercises: [...draft.exercises, exercise] });
    setTemplateId("");
  }

  function editExercise(index: number, exercise: ScheduledExercise) {
    setDraft({
      ...draft,
      exercises: draft.exercises.map((current, position) =>
        position === index ? exercise : current,
      ),
    });
  }

  function reorder(index: number, direction: number) {
    const ordered = [...draft.exercises];
    const other = index + direction;
    [ordered[index], ordered[other]] = [ordered[other], ordered[index]];
    setDraft({ ...draft, exercises: ordered });
  }

  function apply() {
    const issue = moveError(draft.day);
    if (issue) {
      setError(issue);
      return;
    }
    if (!draft.exercises.length) {
      setError("Add at least one exercise.");
      return;
    }
    if (adjusting && !draft.adjusted_minutes) {
      setError("Enter an adjusted budget for this date.");
      return;
    }
    const originalUnchanged =
      mission &&
      mission.day === draft.day &&
      mission.adjusted_minutes === draft.adjusted_minutes &&
      total <= duration(mission);
    if (!originalUnchanged && (!budget || total > budget)) {
      setError(
        budget
          ? `This mission exceeds the ${budget}-minute budget.`
          : "This is a rest day. Approve a budget adjustment for this date.",
      );
      return;
    }
    onApply({
      ...draft,
      adjustment_approved_for:
        adjusting && draft.adjusted_minutes ? draft.day : undefined,
      exercises: draft.exercises.map((exercise) => ({
        ...exercise,
        competency_labels: exercise.competency_labels
          .map((label) => label.trim())
          .filter(Boolean),
      })),
    });
  }

  return (
    <section
      className="training-mission training-stack"
      aria-labelledby="mission-editor-title"
    >
      <div className="training-toolbar">
        <h3 id="mission-editor-title">
          {mission ? "Edit daily mission" : "Add daily mission"}
        </h3>
        <p className="training-mission-budget" aria-live="polite">
          {total} / {budget} min{" "}
          <span className="sr-only">planned / available</span>
        </p>
      </div>
      <form
        className="training-stack"
        onSubmit={(event) => {
          event.preventDefault();
          apply();
        }}
        onChange={() => {
          if (error) setError("");
        }}
        onInvalidCapture={(event) => {
          const disclosure = (event.target as HTMLElement).closest("details");
          if (disclosure) disclosure.open = true;
        }}
      >
        <div className="planner-fields">
          <label>
            Mission date
            <input
              ref={dateInput}
              required
              type="date"
              min={minimum}
              max={maximum}
              value={draft.day}
              onChange={(e) => {
                const day = e.target.value;
                setDraft({
                  ...draft,
                  day,
                  exercises: draft.exercises.map((exercise) => {
                    const resource = resources.find(
                      ({ id }) => id === exercise.resource_id,
                    );
                    return day !== draft.day &&
                      resource?.availability === "unknown"
                      ? {
                          ...exercise,
                          confirm_access: false,
                          access_confirmed_for: undefined,
                        }
                      : exercise;
                  }),
                  adjusted_minutes:
                    e.target.value === selectedDay
                      ? (mission?.adjusted_minutes ?? null)
                      : null,
                });
                setAdjusting(
                  e.target.value === selectedDay &&
                    mission?.adjusted_minutes != null,
                );
              }}
            />
          </label>
          <label>
            Mission objective
            <input
              maxLength={4000}
              value={draft.objective}
              onChange={(e) =>
                setDraft({ ...draft, objective: e.target.value })
              }
            />
          </label>
        </div>
        <label className="planner-check">
          <input
            type="checkbox"
            checked={adjusting}
            onChange={(e) => {
              setAdjusting(e.target.checked);
              setDraft({ ...draft, adjusted_minutes: null });
            }}
          />{" "}
          Approve a one-day budget adjustment
        </label>
        {adjusting && (
          <label>
            Adjusted budget (minutes)
            <input
              required
              type="number"
              min={1}
              max={1440}
              value={draft.adjusted_minutes ?? ""}
              onChange={(e) =>
                setDraft({
                  ...draft,
                  adjusted_minutes: Number(e.target.value) || null,
                })
              }
            />
          </label>
        )}
        <ol className="training-stack" role="list">
          {draft.exercises.map((exercise, index) => {
            const resource = resources.find(
              ({ id }) => id === exercise.resource_id,
            );
            return (
              <li key={exercise.id ?? index} className="training-exercise">
                <fieldset className="training-stack">
                  <legend className="sr-only">
                    Exercise {index + 1}
                    {exercise.name.trim() ? `: ${exercise.name}` : ""}
                  </legend>
                  <div
                    className="training-toolbar training-exercise-head"
                    aria-hidden="true"
                  >
                    <h4>
                      Exercise {index + 1}
                      {exercise.name.trim() ? `: ${exercise.name}` : ""}
                    </h4>
                    <span>{exercise.minutes} min</span>
                  </div>
                  <ExerciseFields
                    value={exercise}
                    onChange={(value) =>
                      editExercise(index, {
                        ...value,
                        confirm_access:
                          value.resource_id === exercise.resource_id &&
                          value.confirm_access,
                        access_confirmed_for:
                          value.resource_id === exercise.resource_id
                            ? value.access_confirmed_for
                            : undefined,
                      })
                    }
                    resources={resources}
                    missionLayout
                  />
                  {resource?.availability === "unknown" &&
                    !blocked(resource) && (
                      <label className="planner-check">
                        <input
                          type="checkbox"
                          checked={exercise.confirm_access}
                          onChange={(e) =>
                            editExercise(index, {
                              ...exercise,
                              confirm_access: e.target.checked,
                              access_confirmed_for: e.target.checked
                                ? draft.day
                                : undefined,
                            })
                          }
                        />
                        Confirm I can use {resource.name}
                      </label>
                    )}
                  <div className="planner-actions">
                    <Button
                      disabled={!index}
                      onClick={() => reorder(index, -1)}
                    >
                      Move up
                    </Button>
                    <Button
                      disabled={index === draft.exercises.length - 1}
                      onClick={() => reorder(index, 1)}
                    >
                      Move down
                    </Button>
                    <Button
                      onClick={() =>
                        setDraft({
                          ...draft,
                          exercises: draft.exercises.filter(
                            (_, position) => index !== position,
                          ),
                        })
                      }
                    >
                      Remove exercise
                    </Button>
                  </div>
                </fieldset>
              </li>
            );
          })}
        </ol>
        <div className="training-upload">
          <label>
            Exercise template
            <select
              value={templateId}
              onChange={(e) => setTemplateId(e.target.value)}
            >
              <option value="">Choose a template</option>
              {templates
                .filter((template) => !template.archived)
                .map((template) => (
                  <option
                    key={template.id}
                    value={template.id}
                    disabled={resources.some(
                      (resource) =>
                        resource.id === template.resource_id &&
                        blocked(resource),
                    )}
                  >
                    {template.name}
                  </option>
                ))}
            </select>
          </label>
          <Button
            disabled={!templateId}
            onClick={() =>
              addExercise(templates.find(({ id }) => id === templateId))
            }
          >
            Add template exercise
          </Button>
          <Button onClick={() => addExercise()}>Add custom exercise</Button>
        </div>
        {error && (
          <p
            className="training-notice"
            data-tone="error"
            role="alert"
            ref={errorMessage}
            tabIndex={-1}
          >
            {error}
          </p>
        )}
        <div className="training-mission-actions">
          <div className="planner-actions">
            <Button type="submit" variant="primary">
              Apply mission
            </Button>
            {mission && (
              <Button variant="destructive" onClick={onRemove}>
                Remove mission
              </Button>
            )}
            <Button onClick={onClose}>Cancel mission edit</Button>
          </div>
          <p className="field-note">
            Apply changes to the draft, then save the training plan to keep
            them.
          </p>
        </div>
      </form>
    </section>
  );
}
