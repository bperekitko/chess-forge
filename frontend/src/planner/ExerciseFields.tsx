import type { Resource } from "../library/resources";
import {
  exerciseTypes,
  guidedScenarios,
  type Exercise,
  type GuidedScenario,
} from "./plans";

export function blocked(resource: Resource) {
  return (
    resource.archived ||
    resource.availability === "unavailable" ||
    resource.access_status === "no_access"
  );
}

export function ExerciseFields<T extends Exercise>({
  value,
  onChange,
  resources,
  missionLayout = false,
}: {
  value: T;
  onChange: (exercise: T) => void;
  resources: Resource[];
  missionLayout?: boolean;
}) {
  const update = (patch: Partial<Exercise>) => onChange({ ...value, ...patch });
  const selected = resources.find(({ id }) => id === value.resource_id);
  const textFields = [
    ["category", "Category"],
    ["difficulty", "Difficulty"],
    ["tool", "Tool"],
  ] as const;
  const noteFields = [
    ["completion_criteria", "Completion criteria"],
    ["result_metrics", "Result metric definitions"],
    ["repetition_rules", "Repetition rules"],
  ] as const;

  function textField([key, label]: (typeof textFields)[number]) {
    return (
      <label key={key}>
        {label}
        <input
          maxLength={80}
          value={value[key] ?? ""}
          onChange={(e) => update({ [key]: e.target.value || null })}
        />
      </label>
    );
  }

  function noteField([key, label]: (typeof noteFields)[number]) {
    return (
      <label key={key} className="planner-wide">
        {label}
        <textarea
          rows={2}
          maxLength={4000}
          value={value[key]}
          onChange={(e) => update({ [key]: e.target.value })}
        />
      </label>
    );
  }

  const minutes = (
    <label>
      Planned minutes
      <input
        type="number"
        required
        min={1}
        max={1440}
        value={value.minutes || ""}
        onChange={(e) => update({ minutes: Number(e.target.value) })}
      />
    </label>
  );

  return (
    <div className="planner-fields">
      <label>
        Exercise name
        <input
          required
          maxLength={120}
          value={value.name}
          onChange={(e) => update({ name: e.target.value })}
        />
      </label>
      {minutes}
      <label>
        Exercise type
        <select
          value={value.exercise_type}
          onChange={(e) =>
            update({
              exercise_type: e.target.value as Exercise["exercise_type"],
            })
          }
        >
          {Object.entries(exerciseTypes).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <label>
        Guided scenario
        <select
          value={value.guided_scenario ?? ""}
          onChange={(event) =>
            update({
              guided_scenario: (event.target.value ||
                null) as GuidedScenario | null,
            })
          }
        >
          <option value="">Ordinary exercise</option>
          {Object.entries(guidedScenarios).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </label>
      {missionLayout && textField(textFields[0])}
      <label>
        Training resource
        <select
          value={value.resource_id ?? ""}
          onChange={(e) => update({ resource_id: e.target.value || null })}
        >
          <option value="">No external resource</option>
          {value.resource_id && (!selected || blocked(selected)) && (
            <option value={value.resource_id} disabled>
              {selected?.name ?? "Saved resource"} (unavailable)
            </option>
          )}
          {resources
            .filter((resource) => !blocked(resource))
            .map((resource) => (
              <option key={resource.id} value={resource.id}>
                {resource.name}
                {resource.availability === "unknown"
                  ? " (access unconfirmed)"
                  : ""}
              </option>
            ))}
        </select>
      </label>
      <label className="planner-wide">
        Instructions
        <textarea
          rows={2}
          maxLength={4000}
          value={value.instructions}
          onChange={(e) => update({ instructions: e.target.value })}
        />
      </label>
      {noteField(noteFields[0])}
      <details className="planner-wide">
        <summary>Additional exercise details</summary>
        <div className="planner-fields">
          {(missionLayout ? textFields.slice(1) : textFields).map(textField)}
          <label>
            Competency labels
            <input
              maxLength={1638}
              value={value.competency_labels.join(",")}
              onChange={(e) =>
                update({
                  competency_labels: e.target.value.split(","),
                })
              }
            />
          </label>
          {noteFields.slice(1).map(noteField)}
        </div>
      </details>
    </div>
  );
}
