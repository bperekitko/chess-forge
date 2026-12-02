import { useState } from "react";
import type { Resource } from "../library/resources";
import { Button, Card } from "../ui/components";
import { ExerciseFields } from "./ExerciseFields";
import {
  emptyExercise,
  errorText,
  exerciseDefinition,
  exerciseTypes,
  plannerRequest,
  type Exercise,
  type Template,
} from "./plans";

export function Templates({
  templates,
  resources,
  onChange,
}: {
  templates: Template[];
  resources: Resource[];
  onChange: (templates: Template[]) => void;
}) {
  const [selected, setSelected] = useState<Template | null>();
  const [draft, setDraft] = useState<Exercise>(emptyExercise);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [archive, setArchive] = useState<Template>();

  function open(template: Template | null) {
    setDraft(template ? exerciseDefinition(template) : emptyExercise);
    setSelected(template);
    setError("");
  }

  async function save() {
    setBusy(true);
    setError("");
    try {
      const result = await plannerRequest<Template>(
        selected ? `/templates/${selected.id}` : "/templates",
        {
          method: selected ? "PUT" : "POST",
          body: {
            ...draft,
            competency_labels: draft.competency_labels
              .map((label) => label.trim())
              .filter(Boolean),
            ...(selected ? { revision: selected.revision } : {}),
          },
        },
      );
      onChange([...templates.filter(({ id }) => id !== result.id), result]);
      setSelected(undefined);
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  async function confirmArchive(template: Template) {
    setBusy(true);
    setError("");
    try {
      await plannerRequest(
        `/templates/${template.id}/archive?revision=${template.revision}`,
        { method: "POST" },
      );
      onChange(
        templates.map((item) =>
          item.id === template.id
            ? { ...item, archived: true, revision: item.revision + 1 }
            : item,
        ),
      );
      setArchive(undefined);
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card>
      <div className="planner-heading">
        <h2 className="configuration-heading">Exercise templates</h2>
        <Button
          className="button button-primary"
          disabled={selected !== undefined || Boolean(archive)}
          onClick={() => open(null)}
        >
          Create exercise template
        </Button>
      </div>
      {selected !== undefined && (
        <form
          className="planner-stack planner-exercise"
          onSubmit={(event) => {
            event.preventDefault();
            void save();
          }}
        >
          <h3>
            {selected ? "Edit exercise template" : "New exercise template"}
          </h3>
          <fieldset disabled={busy}>
            <legend className="sr-only">Template fields</legend>
            <ExerciseFields
              value={draft}
              onChange={setDraft}
              resources={resources}
            />
          </fieldset>
          <div className="planner-actions">
            <Button
              className="button button-primary"
              type="submit"
              disabled={busy}
            >
              Save template
            </Button>
            <Button
              disabled={busy}
              onClick={() => {
                setSelected(undefined);
                setError("");
              }}
            >
              Cancel template edit
            </Button>
          </div>
        </form>
      )}
      {archive && (
        <div className="planner-exercise planner-stack">
          <p>
            Archive {archive.name}? Existing mission exercises will keep their
            saved details.
          </p>
          <div className="planner-actions">
            <Button
              disabled={busy}
              onClick={() => void confirmArchive(archive)}
            >
              Confirm template archive
            </Button>
            <Button
              disabled={busy}
              onClick={() => {
                setArchive(undefined);
                setError("");
              }}
            >
              Cancel archive
            </Button>
          </div>
        </div>
      )}
      {error && (
        <p role="alert" className="field-error">
          {error}
        </p>
      )}
      <ul className="planner-list">
        {[...templates]
          .sort(
            (a, b) =>
              Number(a.archived) - Number(b.archived) ||
              a.name.localeCompare(b.name),
          )
          .map((template) => (
            <li key={template.id}>
              <div>
                <strong>{template.name}</strong>
                <p className="field-note">
                  {exerciseTypes[template.exercise_type]} · {template.minutes}{" "}
                  min{template.built_in && " · Built-in"}
                  {template.archived && " · Archived"}
                </p>
              </div>
              {!template.archived && (
                <div className="planner-actions">
                  <Button
                    disabled={selected !== undefined || Boolean(archive)}
                    onClick={() => open(template)}
                    aria-label={`Edit template ${template.name}`}
                  >
                    Edit
                  </Button>
                  <Button
                    disabled={selected !== undefined || Boolean(archive)}
                    onClick={() => {
                      setArchive(template);
                      setError("");
                    }}
                    aria-label={`Archive template ${template.name}`}
                  >
                    Archive
                  </Button>
                </div>
              )}
            </li>
          ))}
      </ul>
    </Card>
  );
}
