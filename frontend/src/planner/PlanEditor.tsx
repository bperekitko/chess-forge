import { useState } from "react";
import type { Resource } from "../library/resources";
import { Button, Card } from "../ui/components";
import { MissionEditor } from "./MissionEditor";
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
    <div className="planner-stack">
      <Card>
        <div className="planner-heading">
          <h2 className="configuration-heading">
            {saved?.name ?? "Create Training Plan"}
          </h2>
          <Button onClick={onClose}>Back to programs</Button>
        </div>
        <form
          className="planner-stack"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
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
                  </div>
                </fieldset>
              ))}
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
                  Add phase
                </Button>
              </div>
            </fieldset>
          </details>
          <p className="field-note">
            Program duration:{" "}
            {missions.reduce((total, mission) => total + duration(mission), 0)}{" "}
            min planned
          </p>
          {!readonly && (
            <div className="planner-actions">
              <Button
                type="submit"
                className="button button-primary"
                disabled={busy || editing !== undefined}
              >
                {busy ? "Saving…" : "Save training plan"}
              </Button>
              {editing && (
                <p className="field-note">
                  Apply or cancel the current mission edit before saving.
                </p>
              )}
            </div>
          )}
          {error && (
            <p role="alert" className="field-error">
              {error}
            </p>
          )}
          {notice && <p role="status">{notice}</p>}
        </form>
      </Card>
      <Card>
        <div className="planner-heading">
          <h2 className="configuration-heading">Weekly plan</h2>
          <div className="planner-actions">
            <Button
              disabled={
                !draft.starts_on ||
                week <= monday(draft.starts_on) ||
                editing !== undefined
              }
              onClick={() => setWeek(offsetDay(week, -7))}
            >
              Previous week
            </Button>
            <Button
              disabled={
                !draft.ends_on ||
                week >= monday(draft.ends_on) ||
                editing !== undefined
              }
              onClick={() => setWeek(offsetDay(week, 7))}
            >
              Next week
            </Button>
          </div>
        </div>
        <p>
          {dateLabel(week)} – {dateLabel(dates[6])} ·{" "}
          <strong>
            {planned} min planned / {budget} min available
          </strong>
        </p>
        {budget !== recurringBudget && (
          <p className="field-note">
            Recurring budget: {recurringBudget} min. Date-specific adjustments
            are included above.
          </p>
        )}
        {planned > budget && (
          <p className="field-error">
            Planned duration exceeds this week’s adjusted budget.
          </p>
        )}
        <ol className="planner-week">
          {dates.map((day) => {
            const mission = missions.find((item) => item.day === day);
            const phase = draft.phases.find(
              (item) => item.starts_on <= day && item.ends_on >= day,
            );
            const available = mission?.adjusted_minutes ?? base(day);
            return (
              <li key={day}>
                <div>
                  <strong>{dateLabel(day)}</strong>
                  <p className="field-note">
                    {mission?.adjusted_minutes
                      ? "Adjusted day"
                      : base(day)
                        ? "Training day"
                        : "Rest day"}
                    {phase && ` · ${phase.name}`}
                  </p>
                </div>
                <div>
                  {mission ? (
                    <p>
                      {duration(mission)} / {available} min
                    </p>
                  ) : (
                    <p className="field-note">{available} min available</p>
                  )}
                  {mission && (duration(mission) > available || !available) && (
                    <p className="field-error">Review availability</p>
                  )}
                </div>
                {mission && (
                  <p>
                    {mission.objective ||
                      mission.exercises.map(({ name }) => name).join(", ")}
                  </p>
                )}
                {mission && readonly && (
                  <details>
                    <summary>View exercises</summary>
                    <ol className="planner-today-exercises">
                      {mission.exercises.map((exercise) => (
                        <li key={exercise.id}>
                          <strong>{exercise.name}</strong> · {exercise.minutes}{" "}
                          min
                          {exercise.instructions && (
                            <p>{exercise.instructions}</p>
                          )}
                          {exercise.resource_id && (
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
                    disabled={editing !== undefined || busy}
                    onClick={() => setEditing(day)}
                    aria-label={`${mission ? "Edit" : "Add"} mission on ${day}`}
                  >
                    {mission ? "Edit mission" : "Add mission"}
                  </Button>
                )}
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
      </Card>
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
            setEditing(undefined);
          }}
          onRemove={() => {
            setDraft(replaceMission(draft, editing));
            setEditing(undefined);
          }}
          onClose={() => setEditing(undefined)}
        />
      )}
    </div>
  );
}
