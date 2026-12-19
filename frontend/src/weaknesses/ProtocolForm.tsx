import { useState } from "react";
import { Button } from "../ui/components";
import { message, request } from "../game-sources/api";
import { api, GamePicker, type GamePosition } from "./GamePicker";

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
  format?: string;
  default?: unknown;
  minimum?: number;
  maximum?: number;
  exclusiveMinimum?: number;
}

type Fields = Record<string, unknown>;
export type Choice = { id: string | number; label: string };
export type Sample = Fields & {
  id: string;
  arm: string;
  game_id?: string;
  ply?: number;
  provenance?: string;
  label?: string;
};
export interface FormContext {
  counterevidence?: Choice[];
  competing?: Choice[];
  samples?: Sample[];
  kind: "validation" | "intervention";
  review?: boolean;
}

const internal = new Set(["id", "game_id", "game_revision", "ply", "label"]);
const title = (name: string) => name.replaceAll("_", " ");
const sampleName = (sample: Sample, index: number) =>
  sample.label ??
  `${title(sample.arm)} position ${index + 1}${sample.provenance ? ` · ${sample.provenance}` : ""}`;

function Field({
  spec,
  name,
  value,
  change,
  defs,
  context,
  required = false,
}: {
  spec: Schema;
  name: string;
  value: unknown;
  change: (next: unknown) => void;
  defs: Record<string, Schema>;
  context: FormContext;
  required?: boolean;
}) {
  const nullable = spec.anyOf?.some((item) => item.type === "null");
  const shape = spec.$ref
    ? defs[spec.$ref.split("/").at(-1)!]
    : (spec.anyOf?.find((item) => item.type !== "null") ?? spec);
  const caption = title(name);
  if (name === "positions") return null;
  if (
    name === "game_id" ||
    name === "game_revision" ||
    name === "ply" ||
    name === "id"
  )
    return null;

  if (name === "counterevidence" || name === "competing_explanations") {
    const choices =
      name === "counterevidence" ? context.counterevidence : context.competing;
    const answers = (value ?? {}) as Fields;
    return choices?.length ? (
      <fieldset>
        <legend>{caption}</legend>
        {choices.map((item) => (
          <label key={item.id}>
            {item.label}
            <textarea
              required
              value={String(answers[item.id] ?? "")}
              onChange={(event) =>
                change({ ...answers, [item.id]: event.target.value })
              }
            />
          </label>
        ))}
      </fieldset>
    ) : null;
  }

  if (name === "practice_games")
    return (
      <details>
        <summary>Games already used in practice</summary>
        <GamePicker
          gameOnly
          onPick={(game) => {
            const current = (value ?? []) as GamePosition[];
            if (!current.some((item) => item.game_id === game.game_id))
              change([...current, game]);
          }}
        />
        {((value ?? []) as GamePosition[]).map((game) => (
          <p key={game.game_id}>
            {game.label}{" "}
            <Button
              type="button"
              onClick={() =>
                change(
                  (value as GamePosition[]).filter(
                    (item) => item.game_id !== game.game_id,
                  ),
                )
              }
            >
              Remove game
            </Button>
          </p>
        ))}
      </details>
    );

  if (name === "sample_ids")
    return (
      <fieldset>
        <legend>Reviewed test positions</legend>
        {context.samples
          ?.filter((item) => item.arm === "test")
          .map((item, index) => (
            <label className="performance-check" key={item.id}>
              <input
                type="checkbox"
                checked={((value ?? []) as string[]).includes(item.id)}
                onChange={(event) => {
                  const ids = (value ?? []) as string[];
                  change(
                    event.target.checked
                      ? [...ids, item.id]
                      : ids.filter((id) => id !== item.id),
                  );
                }}
              />{" "}
              {sampleName(item, index)}
            </label>
          ))}
      </fieldset>
    );

  if (name === "measurements") {
    const measurements = (value ?? []) as {
      sample_id: string;
      value: number | null;
      evidence: string;
    }[];
    return (
      <fieldset>
        <legend>Record measurements</legend>
        {context.samples?.map((item, index) => {
          const measured = measurements.find(
            (row) => row.sample_id === item.id,
          );
          function update(next: Partial<NonNullable<typeof measured>>) {
            change([
              ...measurements.filter((row) => row.sample_id !== item.id),
              {
                ...(measured ?? {
                  sample_id: item.id,
                  value: null,
                  evidence: "",
                }),
                ...next,
              },
            ]);
          }
          return (
            <fieldset key={item.id}>
              <legend>{sampleName(item, index)}</legend>
              <label>
                Observed value
                <input
                  type="number"
                  step="any"
                  value={measured?.value ?? ""}
                  onChange={(event) =>
                    update({
                      value:
                        event.target.value === ""
                          ? null
                          : Number(event.target.value),
                    })
                  }
                />
              </label>
              <label>
                Measurement evidence (include a reason if unknown)
                <textarea
                  required={!!measured}
                  value={measured?.evidence ?? ""}
                  onChange={(event) => update({ evidence: event.target.value })}
                />
              </label>
            </fieldset>
          );
        })}
      </fieldset>
    );
  }

  if (name === "samples" || name === "follow_up") {
    const rows = (value ?? []) as Sample[];
    const item = shape.items;
    const arms =
      context.kind === "validation"
        ? ["test", "comparison"]
        : name === "follow_up"
          ? ["follow_up", "transfer"]
          : ["baseline", "transfer_baseline"];
    return (
      <fieldset>
        <legend>
          {name === "follow_up"
            ? "Follow-up positions"
            : "Select sample positions"}
        </legend>
        {rows.map((row, index) => (
          <fieldset key={row.id}>
            <legend>{sampleName(row, index)}</legend>
            {item && (
              <Field
                spec={item}
                name="sample"
                value={row}
                defs={defs}
                context={context}
                required
                change={(next) =>
                  change(
                    rows.map((entry) => (entry.id === row.id ? next : entry)),
                  )
                }
              />
            )}
            <Button
              type="button"
              onClick={() =>
                change(rows.filter((entry) => entry.id !== row.id))
              }
            >
              Remove position
            </Button>
          </fieldset>
        ))}
        <details>
          <summary>Choose from local games</summary>
          <GamePicker
            onPick={(position) => {
              if (
                !rows.some(
                  (row) =>
                    row.game_id === position.game_id &&
                    row.ply === position.ply,
                )
              ) {
                change([
                  ...rows,
                  {
                    ...position,
                    id: crypto.randomUUID(),
                    arm: arms[0],
                    provenance: position.label,
                  },
                ]);
              }
            }}
          />
        </details>
        <Button
          type="button"
          onClick={() =>
            change([...rows, { id: crypto.randomUUID(), arm: arms[0] }])
          }
        >
          Add standalone position
        </Button>
      </fieldset>
    );
  }

  if (shape.properties) {
    const data = (value ?? {}) as Fields;
    if (nullable && value === undefined)
      return (
        <Button type="button" onClick={() => change({})}>
          Add {caption}
        </Button>
      );
    return (
      <fieldset>
        <legend>{caption}</legend>
        {Object.entries(shape.properties)
          .filter(
            ([key]) =>
              !internal.has(key) &&
              !(name === "sample" && key === "fen" && data.game_id),
          )
          .map(([key, child]) => (
            <Field
              key={key}
              spec={child}
              name={key}
              value={data[key]}
              defs={defs}
              context={context}
              required={
                shape.required?.includes(key) ||
                (key === "fen" && name === "sample")
              }
              change={(next) => change({ ...data, [key]: next })}
            />
          ))}
        {nullable && (
          <Button type="button" onClick={() => change(undefined)}>
            Remove {caption}
          </Button>
        )}
      </fieldset>
    );
  }
  if (shape.type === "array" && shape.items) {
    const entries = (value ?? []) as string[];
    return (
      <fieldset>
        <legend>{caption}</legend>
        {entries.map((entry, index) => (
          <div key={index}>
            <label>
              Position FEN
              <input
                required
                value={entry}
                onChange={(event) =>
                  change(
                    entries.map((text, i) =>
                      i === index ? event.target.value : text,
                    ),
                  )
                }
              />
            </label>
            <Button
              type="button"
              onClick={() => change(entries.filter((_, i) => i !== index))}
            >
              Remove position
            </Button>
          </div>
        ))}
        <Button type="button" onClick={() => change([...entries, ""])}>
          Add position
        </Button>
      </fieldset>
    );
  }
  if (shape.enum) {
    const choices =
      name === "arm"
        ? shape.enum.filter((arm) =>
            context.kind === "validation"
              ? ["test", "comparison"].includes(arm)
              : context.review
                ? ["follow_up", "transfer"].includes(arm)
                : ["baseline", "transfer_baseline"].includes(arm),
          )
        : shape.enum;
    return (
      <label>
        {caption}
        <select
          required={required}
          value={String(value ?? "")}
          onChange={(event) => change(event.target.value || undefined)}
        >
          <option value="">Select…</option>
          {choices.map((option) => (
            <option key={option} value={option}>
              {title(option)}
            </option>
          ))}
        </select>
      </label>
    );
  }
  if (shape.type === "boolean")
    return (
      <label className="performance-check">
        <input
          type="checkbox"
          checked={value === true}
          onChange={(event) => change(event.target.checked)}
        />{" "}
        {caption}
      </label>
    );
  const numeric = shape.type === "integer" || shape.type === "number";
  return (
    <label>
      {caption}
      <input
        required={required && !nullable}
        type={numeric ? "number" : "text"}
        min={
          shape.minimum ??
          (shape.type === "integer" && shape.exclusiveMinimum !== undefined
            ? shape.exclusiveMinimum + 1
            : undefined)
        }
        max={shape.maximum}
        step={shape.type === "integer" ? "1" : "any"}
        value={String(value ?? "")}
        onChange={(event) =>
          change(
            event.target.value === ""
              ? undefined
              : numeric
                ? Number(event.target.value)
                : event.target.value,
          )
        }
      />
    </label>
  );
}

export interface Assessment {
  outcome: string;
  integrity_issues: string[];
  measurement: {
    finding: string;
    issues: string[];
    cohorts: Record<string, { eligible: number; known: number; games: number }>;
  };
  samples: Sample[];
}
export function AssessmentSummary({ assessment }: { assessment: Assessment }) {
  return (
    <div>
      <p>
        {title(assessment.outcome)} · {title(assessment.measurement.finding)}
      </p>
      {Object.entries(assessment.measurement.cohorts).map(([arm, coverage]) => (
        <p key={arm}>
          {title(arm)} coverage: {coverage.known} of {coverage.eligible}{" "}
          measurements across {coverage.games} games
        </p>
      ))}
      <IssueList
        issues={[
          ...assessment.integrity_issues,
          ...assessment.measurement.issues,
        ]}
        samples={assessment.samples}
      />
    </div>
  );
}
function IssueList({
  issues,
  samples,
}: {
  issues: string[];
  samples: Sample[];
}) {
  return issues.length ? (
    <ul>
      {issues.map((issue) => {
        const [code, reference] = issue.split(":");
        const index = samples.findIndex((item) => item.id === reference);
        return (
          <li key={issue}>
            {title(code)}
            {index >= 0
              ? ` · ${sampleName(samples[index], index)}`
              : reference &&
                  !reference.includes("-") &&
                  !/^[0-9a-f]{32}$/.test(reference)
                ? ` · ${title(reference)}`
                : ""}
          </li>
        );
      })}
    </ul>
  ) : (
    <p>No integrity issues detected in this check.</p>
  );
}

export function ProtocolForm({
  schema,
  label,
  disabled,
  submit,
  context,
  previewPath,
  rosterPath,
}: {
  schema: Schema;
  label: string;
  disabled: boolean;
  submit: (value: unknown, operationId: string) => void;
  context: FormContext;
  previewPath?: string;
  rosterPath?: string;
}) {
  const [value, setValue] = useState<Fields>({});
  const [reviewIds] = useState(() => ({
    user: crypto.randomUUID(),
    approval: crypto.randomUUID(),
  }));
  const [error, setError] = useState("");
  const [checking, setChecking] = useState(false);
  const [previewResult, setPreview] = useState<{
    body: string;
    assessment: Assessment;
  }>();
  const [operationId] = useState(() => crypto.randomUUID());
  const [roster, setRoster] = useState<{
    issues: string[];
    samples: { id: string; arm: string; status: string; verified: boolean }[];
  }>();
  const selectedSamples = (value.samples ?? value.follow_up ?? []) as Sample[];
  const allSamples = [...(context.samples ?? []), ...selectedSamples];
  function complete(
    spec: Schema,
    data: unknown,
    required: boolean,
    name = "",
  ): unknown {
    if (name === "practice_games")
      return ((data ?? []) as GamePosition[]).map((item) => item.game_id);
    if (spec.$ref)
      return complete(
        schema.$defs![spec.$ref.split("/").at(-1)!],
        data,
        required,
        name,
      );
    if (data === undefined && !required) return undefined;
    if (spec.anyOf?.some((item) => item.type === "null") && data === undefined)
      return null;
    const shape = spec.anyOf?.find((item) => item.type !== "null") ?? spec;
    if (shape.properties) {
      const fields = (data ?? {}) as Fields;
      return Object.fromEntries(
        Object.entries(shape.properties).map(([key, child]) => [
          key,
          key === "id" && (name === "user" || name === "approval")
            ? reviewIds[name]
            : complete(
                child,
                fields[key],
                shape.required?.includes(key) ?? false,
                key,
              ),
        ]),
      );
    }
    if (shape.items && Array.isArray(data))
      return data.map((item) => complete(shape.items!, item, true));
    return (
      data ??
      (shape.type === "object"
        ? {}
        : shape.type === "array"
          ? []
          : shape.type === "boolean"
            ? false
            : data)
    );
  }
  const payload = () => {
    const body = complete(schema, value, true) as Fields;
    if (Array.isArray(body.measurements)) {
      body.measurements = body.measurements.filter((row) =>
        allSamples.some((sample) => sample.id === row.sample_id),
      );
    }
    return body;
  };
  const preview =
    previewResult?.body === JSON.stringify(payload())
      ? previewResult.assessment
      : undefined;
  async function check(path: string, previewMode: boolean) {
    setChecking(true);
    setError("");
    try {
      const body = payload();
      if (previewMode) {
        const assessment = await request<Assessment>(api + path, {
          method: "POST",
          body,
        });
        setPreview({ body: JSON.stringify(body), assessment });
      } else
        setRoster(
          await request(api + path, {
            method: "POST",
            body: {
              samples: body.samples ?? body.follow_up ?? [],
              exposure: body.exposure,
            },
          }),
        );
    } catch (reason) {
      setError(message(reason));
    } finally {
      setChecking(false);
    }
  }
  return (
    <form
      className="weakness-form"
      onSubmit={(event) => {
        event.preventDefault();
        if (
          previewPath &&
          (event.nativeEvent as SubmitEvent).submitter?.getAttribute(
            "value",
          ) === "preview"
        ) {
          void check(previewPath, true);
        } else if (!previewPath || preview) submit(payload(), operationId);
      }}
    >
      <Field
        spec={schema}
        name={label}
        value={value}
        change={(next) => {
          setValue(next as Fields);
          setPreview(undefined);
          setRoster(undefined);
        }}
        defs={schema.$defs ?? {}}
        context={{ ...context, samples: allSamples }}
        required
      />
      {rosterPath && (
        <Button
          type="button"
          disabled={checking || !selectedSamples.length}
          onClick={() => void check(rosterPath, false)}
        >
          Check sample independence
        </Button>
      )}
      {roster && (
        <section>
          <h4>Roster integrity and coverage</h4>
          <p>
            {roster.samples.filter((item) => item.verified).length} of{" "}
            {roster.samples.length} positions verified
          </p>
          {roster.samples.map((item, index) => (
            <p key={item.id}>
              {sampleName(selectedSamples[index], index)} · {item.status}
            </p>
          ))}
          <IssueList issues={roster.issues} samples={selectedSamples} />
        </section>
      )}
      {previewPath && (
        <button
          className="button"
          type="submit"
          value="preview"
          disabled={checking || disabled}
        >
          Preview diagnostic outcome
        </button>
      )}
      {preview && (
        <section aria-live="polite">
          <h4>Proposed diagnostic outcome</h4>
          <AssessmentSummary assessment={preview} />
        </section>
      )}
      {error && <p role="alert">{error}</p>}
      <Button
        type="submit"
        variant="primary"
        disabled={disabled || checking || (!!previewPath && !preview)}
      >
        {label}
      </Button>
    </form>
  );
}
