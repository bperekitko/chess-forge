import { useEffect, useRef, useState } from "react";
import { fullDate } from "../calendar/calendar";
import type { Resource } from "../library/resources";
import { Icon } from "../ui/Icon";
import { Button, Card } from "../ui/components";
import { MissionEditor } from "./MissionEditor";
import {
  BudgetUsage,
  ProgramStatus,
  programDate,
} from "./trainingPresentation";
import {
  asPlan,
  baseline,
  dateLabel,
  duration,
  errorText,
  localDate,
  monday,
  offsetDay,
  plannerRequest,
  type Mission,
  type Phase,
  type Plan,
  type PlannerContext,
  type SavedPlan,
  type Template,
} from "./plans";

function defaultPlan(): Plan {
  const starts_on = localDate();
  const ends_on = offsetDay(monday(starts_on), 6);
  return {
    name: "",
    description: "",
    objective: "",
    starts_on,
    ends_on,
    campaign_id: null,
    status: "inactive",
    phases: [
      { name: "Initial phase", objective: "", starts_on, ends_on, weeks: [] },
    ],
  };
}

function allMissions(plan: Plan) {
  return plan.phases.flatMap((phase) =>
    phase.weeks.flatMap((week) => week.missions),
  );
}

function replaceMission(
  plan: Plan,
  previousDay: string,
  mission?: Mission,
): Plan {
  return {
    ...plan,
    phases: plan.phases.map((phase) => {
      const weeks = phase.weeks.map((week) => ({
        ...week,
        missions: week.missions.filter(({ day }) => day !== previousDay),
      }));
      if (
        mission &&
        phase.starts_on <= mission.day &&
        mission.day <= phase.ends_on
      ) {
        const starts_on = monday(mission.day);
        const week = weeks.find((item) => item.starts_on === starts_on);
        if (week) week.missions.push(mission);
        else weeks.push({ starts_on, missions: [mission] });
        weeks.sort((first, second) =>
          first.starts_on.localeCompare(second.starts_on),
        );
      }
      return { ...phase, weeks };
    }),
  };
}

export function PlanEditor({
  saved,
  context,
  templates,
  resources,
  onSaved,
  onClose,
}: {
  saved?: SavedPlan;
  context: PlannerContext;
  templates: Template[];
  resources: Resource[];
  onSaved: (plan: SavedPlan) => void;
  onClose: () => void;
}) {
  const [draft, setDraft] = useState<Plan>(() =>
    saved ? asPlan(saved) : defaultPlan(),
  );
  const [week, setWeek] = useState(() => monday(draft.starts_on));
  const [editing, setEditing] = useState<string>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const weekHeading = useRef<HTMLHeadingElement>(null);
  const missionButtons = useRef(new Map<string, HTMLButtonElement>());
  const restoreDay = useRef<string>(null);

  useEffect(() => heading.current?.focus(), []);

  useEffect(() => {
    if (!editing && restoreDay.current) {
      (
        missionButtons.current.get(restoreDay.current) ?? weekHeading.current
      )?.focus();
      restoreDay.current = null;
    }
  }, [editing, week]);

  function finishEditing(day: string) {
    restoreDay.current = day;
    setEditing(undefined);
  }

  const readonly = draft.status === "archived";
  const missions = allMissions(draft);
  const dates = Array.from({ length: 7 }, (_, index) => offsetDay(week, index));
  const activeMission = missions.find((mission) => mission.day === editing);
  const base = (day: string) => baseline(context.schedule, day);
  const recurringBudget =
    context.schedule.days.length * context.schedule.session_minutes;
  const planned = dates.reduce((total, day) => {
    const mission = missions.find((item) => item.day === day);
    return total + (mission ? duration(mission) : 0);
  }, 0);
  const budget = dates.reduce(
    (total, day) =>
      total +
      (missions.find((item) => item.day === day)?.adjusted_minutes ??
        base(day)),
    0,
  );

  function setRange(key: "starts_on" | "ends_on", date: string) {
    const initial =
      draft.phases.length === 1 &&
      draft.phases[0][key] === draft[key] &&
      !draft.phases[0].weeks.length;
    setDraft({
      ...draft,
      [key]: date,
      phases: initial ? [{ ...draft.phases[0], [key]: date }] : draft.phases,
    });
    if (key === "starts_on" && date) setWeek(monday(date));
  }

  function editPhase(index: number, patch: Partial<Phase>) {
    setDraft({
      ...draft,
      phases: draft.phases.map((phase, position) =>
        position === index ? { ...phase, ...patch } : phase,
      ),
    });
  }

  function moveError(day: string) {
    if (
      !draft.phases.some(
        (phase) => phase.starts_on <= day && phase.ends_on >= day,
      )
    ) {
      return "Choose a date covered by a training phase.";
    }
    if (day !== editing && missions.some((mission) => mission.day === day)) {
      return "A mission is already scheduled on that date.";
    }
    return undefined;
  }

  async function save() {
    if (busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await plannerRequest<SavedPlan>(
        saved ? `/plans/${saved.id}` : "/plans",
        {
          method: saved ? "PUT" : "POST",
          body: saved ? { ...draft, revision: saved.revision } : draft,
        },
      );
      setDraft(asPlan(result));
      setNotice("Plan saved.");
      onSaved(result);
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="training-stack">
      <div className="training-toolbar">
        <Button className="training-subtle" disabled={busy} onClick={onClose}>
          <span aria-hidden="true">‹</span> Back to programs
        </Button>
        <ProgramStatus status={draft.status} />
      </div>
      <Card className="training-card">
        <form
          className="training-stack"
          onInvalidCapture={(event) => {
            const disclosure = (event.target as HTMLElement).closest("details");
            if (disclosure) disclosure.open = true;
          }}
          onSubmit={(event) => {
            event.preventDefault();
            if (!readonly && !editing) void save();
          }}
        >
          <div className="training-toolbar">
            <h2 className="training-heading" ref={heading} tabIndex={-1}>
              <Icon name="target" />{" "}
              {saved ? "Program details" : "Create Training Plan"}
            </h2>
            {!readonly && (
              <Button
                type="submit"
                variant="primary"
                disabled={busy || Boolean(editing)}
              >
                {busy ? "Saving…" : "Save training plan"}
              </Button>
            )}
          </div>
          {saved && <p className="training-plan-name">{saved.name}</p>}
          {error && (
            <p role="alert" className="training-notice" data-tone="error">
              {error}
            </p>
          )}
          {notice === "Plan saved." && (
            <p role="status" className="training-notice" data-tone="success">
              {notice}
            </p>
          )}
          <fieldset
            className="planner-fields"
            disabled={readonly || busy || editing !== undefined}
          >
            <legend className="sr-only">Program details</legend>
            <label>
              Program name
              <input
                required
                maxLength={120}
                value={draft.name}
                onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              />
            </label>
            <label>
              Campaign
              <select
                value={draft.campaign_id ?? ""}
                onChange={(e) =>
                  setDraft({ ...draft, campaign_id: e.target.value || null })
                }
              >
                <option value="">No campaign</option>
                {context.campaign_id && (
                  <option value={context.campaign_id}>
                    {context.campaign_goal}
                  </option>
                )}
                {draft.campaign_id &&
                  draft.campaign_id !== context.campaign_id && (
                    <option value={draft.campaign_id}>
                      {saved?.campaign_goal ?? "Associated campaign"} (inactive)
                    </option>
                  )}
              </select>
            </label>
            <label>
              Program start
              <input
                required
                type="date"
                value={draft.starts_on}
                onChange={(e) => setRange("starts_on", e.target.value)}
              />
            </label>
            <label>
              Program end
              <input
                required
                type="date"
                value={draft.ends_on}
                onChange={(e) => setRange("ends_on", e.target.value)}
              />
            </label>
            <label className="planner-wide">
              Program objective
              <textarea
                rows={2}
                maxLength={4000}
                value={draft.objective}
                onChange={(e) =>
                  setDraft({ ...draft, objective: e.target.value })
                }
              />
            </label>
          </fieldset>
          <details>
            <summary>Additional program details</summary>
            <fieldset
              className="planner-fields"
              disabled={readonly || busy || Boolean(editing)}
            >
              <legend className="sr-only">Additional program details</legend>
              {saved?.rationale && (
                <label className="planner-wide">
                  Rationale
                  <textarea
                    rows={2}
                    maxLength={4000}
                    value={draft.rationale ?? ""}
                    onChange={(event) =>
                      setDraft({ ...draft, rationale: event.target.value })
                    }
                  />
                </label>
              )}
              <label className="planner-wide">
                Description
                <textarea
                  rows={2}
                  maxLength={4000}
                  value={draft.description}
                  onChange={(e) =>
                    setDraft({ ...draft, description: e.target.value })
                  }
                />
              </label>
            </fieldset>
          </details>
          <details>
            <summary>Training phases ({draft.phases.length})</summary>
            <fieldset
              className="planner-stack"
              disabled={readonly || busy || editing !== undefined}
            >
              <legend className="sr-only">Training phases</legend>
              {draft.phases.map((phase, index) => (
                <fieldset
                  key={phase.id ?? index}
                  className="planner-fields planner-exercise"
                >
                  <legend>Phase {index + 1}</legend>
                  <label>
                    Phase name
                    <input
                      required
                      maxLength={120}
                      value={phase.name}
                      onChange={(e) =>
                        editPhase(index, { name: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    Phase objective
                    <input
                      maxLength={4000}
                      value={phase.objective}
                      onChange={(e) =>
                        editPhase(index, { objective: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    Phase start
                    <input
                      required
                      type="date"
                      value={phase.starts_on}
                      onChange={(e) =>
                        editPhase(index, { starts_on: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    Phase end
                    <input
                      required
                      type="date"
                      value={phase.ends_on}
                      onChange={(e) =>
                        editPhase(index, { ends_on: e.target.value })
                      }
                    />
                  </label>
                  <div className="planner-actions planner-wide">
                    <p className="field-note">
                      {phase.weeks.length} weekly plans
                    </p>
                    {!readonly && (
                      <Button
                        disabled={phase.weeks.some(
                          (item) => item.missions.length > 0,
                        )}
                        onClick={() =>
                          setDraft({
                            ...draft,
                            phases: draft.phases.filter(
                              (_, position) => index !== position,
                            ),
                          })
                        }
                      >
                        Remove empty phase
                      </Button>
                    )}
                  </div>
                </fieldset>
              ))}
              {!readonly && (
                <div>
                  <Button
                    onClick={() => {
                      const end = draft.phases.at(-1)?.ends_on;
                      const start = end ? offsetDay(end, 1) : draft.starts_on;
                      setDraft({
                        ...draft,
                        phases: [
                          ...draft.phases,
                          {
                            name: "",
                            objective: "",
                            starts_on: start,
                            ends_on: draft.ends_on,
                            weeks: [],
                          },
                        ],
                      });
                    }}
                  >
                    <span aria-hidden="true">+</span> Add phase
                  </Button>
                </div>
              )}
            </fieldset>
          </details>
          <p className="field-note">
            Program duration:{" "}
            {missions.reduce((total, mission) => total + duration(mission), 0)}{" "}
            min planned
          </p>
        </form>
      </Card>
      <Card className="training-card">
        <div className="training-toolbar">
          <h2 className="training-heading" ref={weekHeading} tabIndex={-1}>
            <Icon name="calendar" /> Weekly plan
          </h2>
          <div className="planner-actions training-week-controls">
            <Button
              disabled={
                !draft.starts_on ||
                week <= monday(draft.starts_on) ||
                editing !== undefined
              }
              onClick={() => setWeek(offsetDay(week, -7))}
            >
              <span aria-hidden="true">‹</span> Previous week
            </Button>
            <strong aria-live="polite">
              {programDate(week)} – {programDate(dates[6])}
            </strong>
            <Button
              disabled={
                !draft.ends_on ||
                week >= monday(draft.ends_on) ||
                editing !== undefined
              }
              onClick={() => setWeek(offsetDay(week, 7))}
            >
              Next week <span aria-hidden="true">›</span>
            </Button>
          </div>
        </div>
        <dl className="training-week-budget">
          <div className="training-budget">
            <dt>Recurring weekly budget</dt>
            <dd>{recurringBudget} min</dd>
          </div>
          <div className="training-budget">
            <dt>Planned this week</dt>
            <dd>{planned} min</dd>
          </div>
          <div className="training-budget">
            <dt>Available this week</dt>
            <dd>{budget} min</dd>
          </div>
        </dl>
        <BudgetUsage
          planned={planned}
          budget={budget}
          label="Weekly budget used"
        />
        {budget !== recurringBudget && (
          <p className="field-note">
            Available time includes date-specific adjustments.
          </p>
        )}
        {planned > budget && (
          <p className="field-error">
            Planned duration exceeds this week’s adjusted budget.
          </p>
        )}
        {notice && notice !== "Plan saved." && (
          <p role="status" className="training-notice" data-tone="success">
            {notice}
          </p>
        )}
        <ol className="training-week" role="list">
          {dates.map((day) => {
            const mission = missions.find((item) => item.day === day);
            const phase = draft.phases.find(
              (item) => item.starts_on <= day && item.ends_on >= day,
            );
            const available = mission?.adjusted_minutes ?? base(day);
            return (
              <li
                key={day}
                className="training-day"
                data-selected={editing === day}
                data-rest={!base(day) && !mission?.adjusted_minutes}
              >
                <time dateTime={day} className="training-day-date">
                  <strong>{fullDate(day, { weekday: "short" })}</strong>
                  <span>
                    {fullDate(day, { day: "numeric", month: "short" })}
                  </span>
                </time>
                <p
                  className="training-day-status"
                  data-planned={Boolean(mission)}
                >
                  {mission?.adjusted_minutes
                    ? "Adjusted day"
                    : mission
                      ? "Planned"
                      : base(day)
                        ? "Training day"
                        : "Rest day"}
                </p>
                <p className="training-day-objective">
                  {mission
                    ? mission.objective ||
                      mission.exercises.map(({ name }) => name).join(", ")
                    : "No mission"}
                </p>
                <p className="field-note">
                  {mission ? duration(mission) : 0} / {available} min
                </p>
                {mission && (duration(mission) > available || !available) && (
                  <p className="field-error">Review availability</p>
                )}
                <div className="training-day-actions">
                  {mission && (
                    <details>
                      <summary>View exercises</summary>
                      <ol className="planner-today-exercises">
                        {mission.exercises.map((exercise, index) => (
                          <li key={exercise.id ?? index}>
                            <strong>{exercise.name}</strong> ·{" "}
                            {exercise.minutes} min
                            {readonly && exercise.instructions && (
                              <p>{exercise.instructions}</p>
                            )}
                            {readonly && exercise.resource_id && (
                              <p className="field-note">
                                Resource:{" "}
                                {
                                  resources.find(
                                    ({ id }) => id === exercise.resource_id,
                                  )?.name
                                }
                              </p>
                            )}
                          </li>
                        ))}
                      </ol>
                    </details>
                  )}
                  {phase && !readonly && (
                    <Button
                      ref={(button) => {
                        if (button) missionButtons.current.set(day, button);
                        else missionButtons.current.delete(day);
                      }}
                      disabled={editing !== undefined || busy}
                      onClick={() => {
                        setNotice("");
                        setEditing(day);
                      }}
                      aria-label={`${mission ? "Edit" : "Add"} mission on ${day}`}
                    >
                      {mission ? "Edit mission" : "Add mission"}
                    </Button>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
        {saved?.warnings
          .filter(({ day }) => dates.includes(day))
          .map((warning, index) => (
            <p className="field-error" key={`${warning.day}-${index}`}>
              {dateLabel(warning.day)} · {warning.message}
            </p>
          ))}
        {editing && (
          <MissionEditor
            key={editing}
            mission={activeMission}
            date={editing}
            minimum={draft.starts_on}
            maximum={draft.ends_on}
            base={base}
            resources={resources}
            templates={templates}
            moveError={moveError}
            selectedDay={editing}
            onApply={(mission) => {
              setDraft(replaceMission(draft, editing, mission));
              setWeek(monday(mission.day));
              setNotice(
                "Mission applied to the draft. Save the training plan to keep the change.",
              );
              finishEditing(mission.day);
            }}
            onRemove={() => {
              setDraft(replaceMission(draft, editing));
              setNotice(
                "Mission removed from the draft. Save the training plan to keep the change.",
              );
              finishEditing(editing);
            }}
            onClose={() => finishEditing(editing)}
          />
        )}
      </Card>
    </div>
  );
}
