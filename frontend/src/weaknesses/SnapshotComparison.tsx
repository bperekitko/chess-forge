import { useState } from "react";
import { Button, Card } from "../ui/components";
import { message, request } from "../game-sources/api";
import { api } from "./GamePicker";
import type { OpenGame } from "../performance/Evidence";

interface Finding {
  game_id: string;
  viewer?: string;
  ply: number;
  error: boolean;
}
interface Comparison {
  changes: Record<
    string,
    { status: string; before: Finding | null; after: Finding | null }[]
  >;
  sources: { game_id: string; status: string; snapshot: number }[];
  metrics: Record<string, { errors: number; known: number; unknown: number }>[];
}
export function SnapshotComparison({
  snapshots,
  openGame,
}: {
  snapshots: { id: number; created_at: string }[];
  openGame: OpenGame;
}) {
  const [baseline, setBaseline] = useState(snapshots.at(-2)?.id);
  const [target, setTarget] = useState(snapshots.at(-1)?.id);
  const [data, setData] = useState<Comparison>();
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  if (snapshots.length < 2)
    return (
      <p>Snapshot comparison becomes available after evidence has changed.</p>
    );
  return (
    <Card>
      <details>
        <summary>Compare historical snapshots</summary>
        <form
          className="weakness-form"
          onSubmit={(event) => {
            event.preventDefault();
            setLoading(true);
            setError("");
            setData(undefined);
            void request<Comparison>(`${api}/snapshots/${baseline}/${target}`)
              .then(setData, (reason) => setError(message(reason)))
              .finally(() => setLoading(false));
          }}
        >
          <label>
            Earlier snapshot
            <select
              value={baseline}
              onChange={(event) => {
                setBaseline(Number(event.target.value));
                setData(undefined);
              }}
            >
              {snapshots.slice(0, -1).map((item) => (
                <option key={item.id} value={item.id}>
                  {item.created_at}
                </option>
              ))}
            </select>
          </label>
          <label>
            Later snapshot
            <select
              value={target}
              onChange={(event) => {
                setTarget(Number(event.target.value));
                setData(undefined);
              }}
            >
              {snapshots.slice(1).map((item) => (
                <option key={item.id} value={item.id}>
                  {item.created_at}
                </option>
              ))}
            </select>
          </label>
          <Button
            type="submit"
            disabled={loading || !baseline || !target || baseline >= target}
          >
            Compare evidence
          </Button>
        </form>
        {loading && <p role="status">Comparing evidence…</p>}
        {error && <p role="alert">{error}</p>}
        {data && (
          <div>
            {Object.entries(data.changes).map(([rule, rows]) => (
              <section key={rule}>
                <h3>{rule.replaceAll("_", " ")}</h3>
                <p>
                  Observed errors:{" "}
                  {data.metrics[0][rule]?.errors ?? "Unavailable"} →{" "}
                  {data.metrics[1][rule]?.errors ?? "Unavailable"}
                </p>
                {!rows.length && <p>No changes for this observation.</p>}
                {rows.map(({ status, before, after }) => {
                  const position = after ?? before;
                  const sourceCurrent = !data.sources.some(
                    (item) =>
                      item.game_id.replaceAll("-", "") ===
                        position?.game_id.replaceAll("-", "") &&
                      item.snapshot === (after ? target : baseline),
                  );
                  return (
                    <p key={`${position?.game_id}:${position?.ply}`}>
                      <strong>{status.replaceAll("_", " ")}</strong> ·{" "}
                      {before
                        ? before.error
                          ? "Error"
                          : "Counterexample"
                        : "Absent"}{" "}
                      →{" "}
                      {after
                        ? after.error
                          ? "Error"
                          : "Counterexample"
                        : "Absent"}
                      {position?.viewer && sourceCurrent && (
                        <>
                          {" "}
                          ·{" "}
                          <a
                            href={position.viewer}
                            onClick={(event) =>
                              openGame(event, position.viewer!)
                            }
                          >
                            Inspect position
                          </a>
                        </>
                      )}
                    </p>
                  );
                })}
              </section>
            ))}
            <h3>Current source freshness</h3>
            {(["stale", "unavailable"] as const).map((status) => (
              <p key={status}>
                {status}:{" "}
                {
                  new Set(
                    data.sources
                      .filter((item) => item.status === status)
                      .map((item) => item.game_id),
                  ).size
                }{" "}
                source games
              </p>
            ))}
          </div>
        )}
      </details>
    </Card>
  );
}
