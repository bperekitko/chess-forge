import type { Resource } from "../library/resources";
import { exerciseTypes, type Exercise } from "./plans";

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
}: {
  value: T;
  onChange: (exercise: T) => void;
  resources: Resource[];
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
      <details className="planner-wide">
        <summary>Exercise details</summary>
        <div className="planner-fields">
          {textFields.map(([key, label]) => (
            <label key={key}>
              {label}
              <input
                maxLength={80}
                value={value[key] ?? ""}
                onChange={(e) => update({ [key]: e.target.value || null })}
              />
            </label>
          ))}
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
          {noteFields.map(([key, label]) => (
            <label key={key} className="planner-wide">
              {label}
              <textarea
                rows={2}
                maxLength={4000}
                value={value[key]}
                onChange={(e) => update({ [key]: e.target.value })}
              />
            </label>
          ))}
        </div>
      </details>
    </div>
  );
}
