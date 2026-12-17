import { useEffect, useRef, useState } from "react";
import { effectiveAvailability, type Resource } from "../library/resources";
import { Icon } from "../ui/Icon";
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
import "./templates.css";

export function Templates({
  templates,
  exerciseId,
  resources,
  onChange,
}: {
  templates: Template[];
  exerciseId?: string | null;
  resources: Resource[];
  onChange: (templates: Template[]) => void;
}) {
  const [selected, setSelected] = useState<Template | null>();
  const [draft, setDraft] = useState<Exercise>(emptyExercise);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [archive, setArchive] = useState<Template>();
  const [notice, setNotice] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const archiveHeading = useRef<HTMLHeadingElement>(null);
  const errorMessage = useRef<HTMLParagraphElement>(null);
  const returnTarget = useRef<string>(null);
  const locked = selected !== undefined || Boolean(archive);

  useEffect(() => {
    if (selected !== undefined) form.current?.querySelector("input")?.focus();
    else if (archive) archiveHeading.current?.focus();
    else if (returnTarget.current) {
      (
        document.getElementById(returnTarget.current) ?? heading.current
      )?.focus();
      returnTarget.current = null;
    }
  }, [selected, archive]);

  useEffect(() => {
    if (error) errorMessage.current?.focus();
  }, [error]);

  const targetHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (exerciseId) (targetHeading.current ?? heading.current)?.focus();
  }, [exerciseId]);

  function open(template: Template | null) {
    returnTarget.current = template
      ? `edit-template-${template.id}`
      : "create-template";
    setNotice("");
    setDraft(template ? exerciseDefinition(template) : emptyExercise);
    setSelected(template);
    setError("");
  }

  async function save() {
    if (busy) return;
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
      returnTarget.current = `template-${result.id}`;
      setNotice(`${result.name} saved.`);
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
      returnTarget.current = `template-${template.id}`;
      setNotice(`${template.name} archived.`);
      setArchive(undefined);
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  const errorNotice = error && (
    <p
      ref={errorMessage}
      tabIndex={-1}
      role="alert"
      className="training-notice"
      data-tone="error"
    >
      {error}
    </p>
  );

  return (
    <Card className="training-card templates">
      <div className="training-toolbar">
        <h2 className="training-heading" ref={heading} tabIndex={-1}>
          <Icon name="library" /> Exercise templates
        </h2>
        <Button
          id="create-template"
          variant="primary"
          disabled={locked}
          onClick={() => open(null)}
        >
          <span aria-hidden="true">+</span> Create exercise template
        </Button>
      </div>
      <p className="field-note">
        Reusable exercise definitions for your daily training missions.
      </p>
      {selected !== undefined && (
        <Card className="training-card template-editor">
          <form
            ref={form}
            className="training-stack"
            aria-labelledby="template-editor-title"
            onSubmit={(event) => {
              event.preventDefault();
              void save();
            }}
          >
            <div className="training-toolbar">
              <h3 className="training-heading" id="template-editor-title">
                {selected ? "Edit exercise template" : "New exercise template"}
              </h3>
              <div className="planner-actions template-editor-actions">
                <Button variant="primary" type="submit" disabled={busy}>
                  {busy ? "Saving…" : "Save template"}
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
            </div>
            {errorNotice}
            <fieldset disabled={busy}>
              <legend className="sr-only">Template fields</legend>
              <ExerciseFields
                value={draft}
                onChange={setDraft}
                resources={resources}
              />
            </fieldset>
          </form>
        </Card>
      )}
      {archive && (
        <Card className="training-card template-archive">
          <h3 className="training-heading" ref={archiveHeading} tabIndex={-1}>
            Archive {archive.name}?
          </h3>
          <p className="field-note">
            Existing mission exercises will keep their saved details.
          </p>
          <div className="planner-actions">
            <Button
              variant="destructive"
              disabled={busy}
              onClick={() => void confirmArchive(archive)}
            >
              {busy ? "Archiving…" : "Confirm template archive"}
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
          {errorNotice}
        </Card>
      )}
      {exerciseId && !templates.some((item) => item.id === exerciseId) && (
        <p role="status">This exercise template is unavailable.</p>
      )}
      {notice && (
        <p className="training-notice" data-tone="success" role="status">
          {notice}
        </p>
      )}
      <ul
        className="training-stack"
        role="list"
        aria-label="Exercise templates"
      >
        {[...templates]
          .sort(
            (a, b) =>
              Number(a.archived) - Number(b.archived) ||
              a.name.localeCompare(b.name),
          )
          .map((template) => {
            const resource = resources.find(
              ({ id }) => id === template.resource_id,
            );
            const targeted = template.id === exerciseId;
            return (
              <li
                key={template.id}
                className="template-row"
                data-archived={template.archived}
              >
                <div className="template-description">
                  <div className="template-title">
                    <h3
                      id={`template-${template.id}`}
                      tabIndex={-1}
                      ref={targeted ? targetHeading : undefined}
                    >
                      {template.name}
                    </h3>
                    <div className="template-status">
                      {template.built_in && (
                        <span className="training-status">Built-in</span>
                      )}
                      {template.archived && (
                        <span className="training-status">Archived</span>
                      )}
                    </div>
                  </div>
                  <div className="training-meta">
                    <span>
                      <Icon name="target" />{" "}
                      {exerciseTypes[template.exercise_type]}
                    </span>
                    <span>
                      <Icon name="clock" /> {template.minutes} min
                    </span>
                    {template.resource_id && (
                      <span>
                        <Icon name="book" />{" "}
                        {resource?.name ?? "Saved resource"}
                        {resource?.archived && " (archived)"}
                      </span>
                    )}
                  </div>
                  {targeted && (
                    <div className="training-stack">
                      {template.instructions && <p>{template.instructions}</p>}
                      {template.completion_criteria && (
                        <p>{template.completion_criteria}</p>
                      )}
                      {resource?.url &&
                        !template.archived &&
                        !resource.archived &&
                        effectiveAvailability(resource) !== "unavailable" &&
                        /^https?:\/\//i.test(resource.url) && (
                          <p>
                            <a
                              href={resource.url}
                              className="button"
                              target="_blank"
                              rel="noopener noreferrer"
                            >
                              Open {resource.name}
                            </a>
                          </p>
                        )}
                    </div>
                  )}
                </div>
                {!template.archived && (
                  <div className="planner-actions">
                    <Button
                      id={`edit-template-${template.id}`}
                      disabled={locked}
                      onClick={() => open(template)}
                      aria-label={`Edit template ${template.name}`}
                    >
                      Edit
                    </Button>
                    <Button
                      id={`archive-template-${template.id}`}
                      className="training-subtle"
                      disabled={locked}
                      onClick={() => {
                        returnTarget.current = `archive-template-${template.id}`;
                        setNotice("");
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
            );
          })}
      </ul>
    </Card>
  );
}
