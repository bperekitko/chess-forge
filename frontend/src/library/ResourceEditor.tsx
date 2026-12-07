import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button, Card } from "../ui/components";
import {
  accessModels,
  accessStatuses,
  availabilityLabels,
  ResourceError,
  resourceTypes,
  saveResource,
  type Resource,
  type ResourceInput,
} from "./resources";

export function options(labels: Readonly<Record<string, string>>) {
  return Object.entries(labels).map(([value, name]) => (
    <option value={value} key={value}>
      {name}
    </option>
  ));
}

const fieldNames: Record<string, string> = {
  name: "Name",
  category: "Training category",
  description: "Description",
  reference: "Text reference",
  url: "External URL",
  competency_labels: "Competency labels",
  recommended_level: "Recommended skill level",
  difficulty: "Resource difficulty",
  resource_type: "Resource type",
  access_model: "Access model",
  availability: "Availability",
  access_status: "Access or ownership",
};

export function ResourceEditor({
  resource,
  onSave,
  onCancel,
}: {
  resource: Resource | null;
  onSave: (resource: Resource) => void;
  onCancel: () => void;
}) {
  const form = useRef<HTMLFormElement>(null);
  const busy = useRef(false);
  const alert = useRef<HTMLParagraphElement>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<{ message: string; field?: string }>();

  useEffect(() => {
    form.current?.querySelector("input")?.focus();
  }, []);

  useEffect(() => {
    if (!error || saving) return;
    const field = error.field && form.current?.elements.namedItem(error.field);
    if (field instanceof HTMLElement) {
      const details = field.closest("details");
      if (details) details.open = true;
      field.focus();
    } else {
      alert.current?.focus();
    }
  }, [error, saving]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy.current) return;
    const values = new FormData(event.currentTarget);
    const value = (name: string) => String(values.get(name) ?? "").trim();
    const optional = (name: string) => value(name) || null;
    const name = value("name");
    const labels = value("competency_labels")
      .split(",")
      .map((label) => label.trim())
      .filter(Boolean);
    if (!name) {
      setError({ field: "name", message: "Enter a resource name." });
      return;
    }
    if (labels.length > 20 || labels.some((label) => label.length > 80)) {
      setError({
        field: "competency_labels",
        message: "Enter up to 20 labels, each at most 80 characters.",
      });
      return;
    }
    busy.current = true;
    setSaving(true);
    setError(undefined);
    try {
      onSave(
        await saveResource(
          {
            name,
            description: optional("description"),
            resource_type: value(
              "resource_type",
            ) as ResourceInput["resource_type"],
            category: optional("category"),
            competency_labels: labels,
            recommended_level: optional("recommended_level"),
            difficulty: optional("difficulty"),
            url: optional("url"),
            reference: optional("reference"),
            access_model: optional(
              "access_model",
            ) as ResourceInput["access_model"],
            availability: value(
              "availability",
            ) as ResourceInput["availability"],
            access_status: value(
              "access_status",
            ) as ResourceInput["access_status"],
          },
          resource?.id,
        ),
      );
    } catch (failure) {
      const field =
        failure instanceof ResourceError ? failure.field : undefined;
      const message =
        field === "url"
          ? "Enter an absolute HTTP or HTTPS URL without embedded credentials."
          : field && fieldNames[field]
            ? `Check the value for ${fieldNames[field]}.`
            : "Unable to save the resource. Your changes are still in this form.";
      setError({ field, message });
    } finally {
      busy.current = false;
      setSaving(false);
    }
  }

  function fieldError(name: string) {
    return error?.field === name
      ? { "aria-invalid": true, "aria-describedby": "resource-form-error" }
      : {};
  }

  function textField(name: string, maximum: number, initial?: string | null) {
    return (
      <label className="library-field">
        {fieldNames[name]}
        <input
          name={name}
          type={name === "url" ? "url" : "text"}
          maxLength={maximum}
          defaultValue={initial ?? ""}
          required={name === "name"}
          {...fieldError(name)}
        />
      </label>
    );
  }

  return (
    <Card className="library-editor">
      <form
        ref={form}
        className="library-editor-form"
        aria-labelledby="library-editor-title"
        onChange={(event) => {
          if (
            error?.field &&
            event.target.getAttribute("name") === error.field
          ) {
            setError(undefined);
          }
        }}
        onSubmit={(event) => void submit(event)}
      >
        <div className="library-toolbar">
          <h2 className="library-editor-title" id="library-editor-title">
            {resource ? "Edit resource" : "Add resource"}
          </h2>
          <div className="library-actions library-editor-actions">
            <Button
              type="submit"
              variant="primary"
              aria-busy={saving}
              disabled={saving}
            >
              {saving ? "Saving…" : "Save resource"}
            </Button>
            <Button onClick={onCancel} disabled={saving}>
              Cancel
            </Button>
          </div>
        </div>
        {error && (
          <p
            id="resource-form-error"
            ref={alert}
            tabIndex={-1}
            role="alert"
            className="library-notice"
            data-tone="error"
          >
            {error.message}
          </p>
        )}
        <fieldset className="library-fields" disabled={saving}>
          <legend className="sr-only">Resource details</legend>
          {textField("name", 120, resource?.name)}
          <label className="library-field">
            Resource type
            <select
              name="resource_type"
              {...fieldError("resource_type")}
              defaultValue={resource?.resource_type ?? ""}
              required
            >
              <option value="" disabled>
                Choose a resource type
              </option>
              {options(resourceTypes)}
            </select>
          </label>
          {textField("category", 80, resource?.category)}
          <label className="library-field">
            Access model
            <select
              name="access_model"
              {...fieldError("access_model")}
              defaultValue={resource?.access_model ?? ""}
            >
              <option value="">Not specified</option>
              {options(accessModels)}
            </select>
          </label>
          <label className="library-field library-field-wide">
            Description
            <textarea
              name="description"
              {...fieldError("description")}
              rows={3}
              maxLength={2000}
              defaultValue={resource?.description ?? ""}
            />
          </label>
          {textField("url", 2048, resource?.url)}
          {textField("reference", 500, resource?.reference)}
          <fieldset className="library-fields library-field-wide library-access-fields">
            <legend>Availability &amp; access</legend>
            <label className="library-field">
              Availability
              <select
                name="availability"
                {...fieldError("availability")}
                defaultValue={resource?.availability ?? "unknown"}
              >
                {options(availabilityLabels)}
              </select>
            </label>
            <label className="library-field">
              Access or ownership
              <select
                name="access_status"
                {...fieldError("access_status")}
                defaultValue={resource?.access_status ?? "unknown"}
              >
                {options(accessStatuses)}
              </select>
            </label>
          </fieldset>
          <details className="library-field-wide library-editor-details">
            <summary>Additional resource details</summary>
            <div className="library-fields">
              {textField("recommended_level", 80, resource?.recommended_level)}
              {textField("difficulty", 80, resource?.difficulty)}
              <div className="library-field library-field-wide">
                {textField(
                  "competency_labels",
                  1638,
                  resource?.competency_labels.join(", "),
                )}
                <p className="field-note">Separate labels with commas.</p>
              </div>
            </div>
          </details>
        </fieldset>
      </form>
    </Card>
  );
}
