import { useState } from "react";
import { Button } from "../ui/components";

export interface Schema {
  $defs?: Record<string, Schema>;
  $ref?: string;
  type?: string;
  title?: string;
  enum?: string[];
  anyOf?: Schema[];
  required?: string[];
  properties?: Record<string, Schema>;
  items?: Schema;
  additionalProperties?: Schema;
  prefixItems?: Schema[];
  format?: string;
  default?: unknown;
}

function Field({
  spec,
  label,
  value,
  change,
  defs,
  required = false,
}: {
  spec: Schema;
  label: string;
  value: unknown;
  change: (next: unknown) => void;
  defs: Record<string, Schema>;
  required?: boolean;
}) {
  const shape = spec.$ref
    ? defs[spec.$ref.split("/").at(-1)!]
    : (spec.anyOf?.find((item) => item.type !== "null") ?? spec);
  if (shape !== spec)
    return <Field {...{ spec: shape, label, value, change, defs, required }} />;
  if (shape.properties) {
    const data = (value ?? {}) as Record<string, unknown>;
    return (
      <fieldset>
        <legend>{label}</legend>
        {Object.entries(shape.properties).map(([name, child]) => (
          <Field
            key={name}
            spec={child}
            label={child.title ?? name}
            value={data[name]}
            defs={defs}
            required={
              (required || value !== undefined) &&
              shape.required?.includes(name)
            }
            change={(next) => change({ ...data, [name]: next })}
          />
        ))}
      </fieldset>
    );
  }
  if (shape.type === "array" && !shape.prefixItems) {
    const rows = (value ?? []) as unknown[];
    const item = shape.items;
    return (
      <fieldset>
        <legend>{label}</legend>
        {rows.map((row, index) => (
          <div key={index}>
            {item && (
              <Field
                spec={item}
                label={`Item ${index + 1}`}
                value={row}
                defs={defs}
                required
                change={(next) =>
                  change(rows.map((entry, i) => (i === index ? next : entry)))
                }
              />
            )}
            <Button
              type="button"
              onClick={() => change(rows.filter((_, i) => i !== index))}
            >
              Remove item {index + 1}
            </Button>
          </div>
        ))}
        <Button type="button" onClick={() => change([...rows, null])}>
          Add {label.toLowerCase()} item
        </Button>
      </fieldset>
    );
  }
  if (shape.type === "object" || shape.prefixItems) {
    return (
      <label>
        {label} (JSON)
        <textarea
          required={required}
          onChange={(event) => {
            try {
              change(
                event.target.value ? JSON.parse(event.target.value) : undefined,
              );
              event.target.setCustomValidity("");
            } catch {
              event.target.setCustomValidity("Enter valid JSON.");
            }
          }}
        />
      </label>
    );
  }
  if (shape.enum)
    return (
      <label>
        {label}
        <select
          required={required}
          value={String(value ?? "")}
          onChange={(event) => change(event.target.value || undefined)}
        >
          <option value="">Select…</option>
          {shape.enum.map((option) => (
            <option key={option}>{option}</option>
          ))}
        </select>
      </label>
    );
  if (shape.type === "boolean")
    return (
      <label className="performance-check">
        <input
          type="checkbox"
          checked={value === true}
          onChange={(event) => change(event.target.checked)}
        />{" "}
        {label}
      </label>
    );
  const numeric = shape.type === "integer" || shape.type === "number";
  return (
    <label>
      {label}
      <input
        required={required && spec.default === undefined && !numeric}
        type={numeric ? "number" : "text"}
        step={shape.type === "integer" ? "1" : "any"}
        value={String(value ?? "")}
        onChange={(event) =>
          change(
            event.target.value === ""
              ? required && numeric
                ? null
                : undefined
              : numeric
                ? Number(event.target.value)
                : event.target.value,
          )
        }
      />
      {shape.format === "uuid" && label === "Id" && (
        <Button type="button" onClick={() => change(crypto.randomUUID())}>
          Generate ID
        </Button>
      )}
    </label>
  );
}

export function ProtocolForm({
  schema,
  label,
  disabled,
  submit,
}: {
  schema: Schema;
  label: string;
  disabled: boolean;
  submit: (value: unknown) => void;
}) {
  const [value, setValue] = useState<unknown>({});
  function complete(spec: Schema, data: unknown, required: boolean): unknown {
    if (spec.$ref)
      return complete(
        schema.$defs![spec.$ref.split("/").at(-1)!],
        data,
        required,
      );
    if (data === undefined && !required) return undefined;
    if (spec.anyOf?.some((item) => item.type === "null") && data === undefined)
      return null;
    if (spec.properties) {
      const fields = (data ?? {}) as Record<string, unknown>;
      return Object.fromEntries(
        Object.entries(spec.properties).map(([name, child]) => [
          name,
          complete(child, fields[name], spec.required?.includes(name) ?? false),
        ]),
      );
    }
    if (spec.items && Array.isArray(data))
      return data.map((item) => complete(spec.items!, item, true));
    return (
      data ??
      (spec.type === "object"
        ? {}
        : spec.type === "array"
          ? []
          : spec.type === "boolean"
            ? false
            : data)
    );
  }
  return (
    <form
      className="weakness-form"
      onSubmit={(event) => {
        event.preventDefault();
        submit(complete(schema, value, true));
      }}
    >
      <Field
        spec={schema}
        label={label}
        value={value}
        change={setValue}
        defs={schema.$defs ?? {}}
        required
      />
      <Button type="submit" variant="primary" disabled={disabled}>
        {label}
      </Button>
    </form>
  );
}
