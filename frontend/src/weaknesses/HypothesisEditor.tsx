import { useState } from "react";
import { Button, Card } from "../ui/components";
import { GamePicker, type GamePosition } from "./GamePicker";

const categories = [
  "tactical awareness",
  "calculation",
  "openings",
  "strategy",
  "endgames",
  "time management",
  "conversion",
  "defensive play",
];
type Role = "support" | "counter";
interface EvidenceDraft extends GamePosition {
  role: Role;
  note: string;
}
export interface EditorState {
  category: string;
  statement: string;
  methodology: string;
  rationale: string;
  confidence: string;
  alternatives?: number[];
  evidence?: { id: number; ply: number; role: string; source_status: string }[];
}
export function HypothesisEditor({
  initial,
  alternatives,
  objectiveLabel,
  onSave,
  onCancel,
  busy,
  revision,
}: {
  initial?: EditorState;
  alternatives: { id: number; statement: string }[];
  objectiveLabel?: string;
  onSave: (body: Record<string, unknown>, useCandidate: boolean) => void;
  onCancel: () => void;
  busy: boolean;
  revision?: boolean;
}) {
  const [picked, setPicked] = useState<EvidenceDraft[]>([]);
  const [competing, setCompeting] = useState(initial?.alternatives ?? []);
  const [retained, setRetained] = useState<Record<number, string>>(
    Object.fromEntries(
      initial?.evidence?.map((item) => [item.id, item.role]) ?? [],
    ),
  );
  const [useCandidate, setUseCandidate] = useState(!!objectiveLabel);
  return (
    <Card>
      <h2>{revision ? "Revise hypothesis" : "Create hypothesis"}</h2>
      <p>
        {revision
          ? "Save a new revision. Previous evidence and decisions remain in history."
          : "Describe a testable explanation and link positions that support or challenge it."}
      </p>
      <form
        className="weakness-form"
        onSubmit={(event) => {
          event.preventDefault();
          const fields = Object.fromEntries(new FormData(event.currentTarget));
          onSave(
            {
              ...fields,
              retained: Object.fromEntries(
                Object.entries(retained).filter(([, role]) => role),
              ),
              evidence: picked.map(
                ({ game_id, game_revision, ply, role, note }) => ({
                  game_id,
                  game_revision,
                  ply,
                  role,
                  note,
                }),
              ),
              competing,
            },
            useCandidate,
          );
        }}
      >
        <label>
          Category
          <select
            name="category"
            defaultValue={initial?.category ?? ""}
            required
          >
            <option value="">Select a category</option>
            {Array.from(
              new Set([
                ...categories,
                ...(initial?.category ? [initial.category] : []),
              ]),
            ).map((category) => (
              <option key={category}>{category}</option>
            ))}
          </select>
        </label>
        <label>
          Hypothesis statement
          <textarea
            name="statement"
            defaultValue={initial?.statement}
            required
          />
        </label>
        <label>
          Review method
          <input
            name="methodology"
            defaultValue={initial?.methodology || "Manual position review"}
            required
          />
        </label>
        <label>
          Rationale and limitations
          <textarea
            name="rationale"
            defaultValue={initial?.rationale}
            required
          />
        </label>
        <label>
          Diagnostic confidence
          <select
            name="confidence"
            defaultValue={
              initial?.confidence === "confirmed"
                ? "suspected"
                : (initial?.confidence ?? "insufficient_evidence")
            }
          >
            <option value="insufficient_evidence">Insufficient evidence</option>
            <option value="suspected">Suspected</option>
            <option value="probable">Probable</option>
          </select>
        </label>
        <fieldset>
          <legend>Supporting evidence and counterevidence</legend>
          {objectiveLabel && (
            <label className="performance-check">
              <input
                type="checkbox"
                checked={useCandidate}
                disabled={!revision}
                onChange={(event) => setUseCandidate(event.target.checked)}
              />{" "}
              {objectiveLabel}
            </label>
          )}
          {initial?.evidence?.map((item, index) => (
            <label key={item.id}>
              {item.ply
                ? `Position ${index + 1} · ply ${item.ply}`
                : `Game evidence ${index + 1}`}{" "}
              · {item.source_status}
              <select
                value={retained[item.id] ?? ""}
                onChange={(event) =>
                  setRetained({ ...retained, [item.id]: event.target.value })
                }
              >
                <option value="support">Supporting evidence</option>
                <option value="counter">Counterevidence</option>
                <option value="">Omit from new revision</option>
              </select>
            </label>
          ))}
          <details>
            <summary>Add evidence from a game</summary>
            <GamePicker
              onPick={(position) => {
                if (
                  !picked.some(
                    (item) =>
                      item.game_id === position.game_id &&
                      item.ply === position.ply,
                  )
                )
                  setPicked([
                    ...picked,
                    { ...position, role: "support", note: "" },
                  ]);
              }}
            />
          </details>
          {picked.map((item, index) => (
            <fieldset key={`${item.game_id}:${item.ply}`}>
              <legend>{item.label}</legend>
              <label>
                Evidence role
                <select
                  value={item.role}
                  onChange={(event) =>
                    setPicked(
                      picked.map((row, i) =>
                        i === index
                          ? { ...row, role: event.target.value as Role }
                          : row,
                      ),
                    )
                  }
                >
                  <option value="support">Supporting evidence</option>
                  <option value="counter">Counterevidence</option>
                </select>
              </label>
              <label>
                Evidence note
                <textarea
                  value={item.note}
                  required
                  onChange={(event) =>
                    setPicked(
                      picked.map((row, i) =>
                        i === index
                          ? { ...row, note: event.target.value }
                          : row,
                      ),
                    )
                  }
                />
              </label>
              <Button
                type="button"
                onClick={() => setPicked(picked.filter((_, i) => i !== index))}
              >
                Remove evidence
              </Button>
            </fieldset>
          ))}
        </fieldset>
        <fieldset>
          <legend>Competing explanations</legend>
          {alternatives.length ? (
            alternatives.map((item) => (
              <label className="performance-check" key={item.id}>
                <input
                  type="checkbox"
                  checked={competing.includes(item.id)}
                  onChange={(event) =>
                    setCompeting(
                      event.target.checked
                        ? [...competing, item.id]
                        : competing.filter((id) => id !== item.id),
                    )
                  }
                />{" "}
                {item.statement}
              </label>
            ))
          ) : (
            <p>
              Save a separate hypothesis to link it as a competing explanation.
            </p>
          )}
        </fieldset>
        <div>
          <Button onClick={onCancel} type="button">
            Cancel
          </Button>{" "}
          <Button type="submit" variant="primary" disabled={busy}>
            {revision ? "Save new revision" : "Save hypothesis"}
          </Button>
        </div>
      </form>
    </Card>
  );
}
