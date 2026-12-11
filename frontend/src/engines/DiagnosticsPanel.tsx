import { useState } from "react";
import { Button, Card } from "../ui/components";
import type { AnalysisResult, Diagnostics, Fault } from "./api";
import type { useEngineQuery } from "./queries";
import { FaultNotice, ReadState } from "./shared";

const startingPosition =
  "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

export const analysisActive = (state: Diagnostics["state"] | undefined) =>
  state === "starting" || state === "analyzing" || state === "stopping";

export function DiagnosticsPanel({
  diagnostics,
  result,
  fault,
  busy,
  allowed,
  submitting,
  cancelling,
  run,
  cancel,
}: {
  diagnostics: ReturnType<typeof useEngineQuery<Diagnostics>>;
  result: AnalysisResult | null;
  fault?: Fault;
  busy: boolean;
  allowed: boolean;
  submitting: boolean;
  cancelling: boolean;
  run: (fen: string) => void;
  cancel: () => void;
}) {
  const [fen, setFen] = useState(startingPosition);
  const data = diagnostics.data;
  const searching = submitting || analysisActive(data?.state);
  const line = result?.lines[0];
  return (
    <Card className="engine-card engine-wide">
      <details className="engine-diagnostics">
        <summary id="engine-diagnostics-heading">Advanced diagnostics</summary>
        <div className="engine-stack">
          <p className="engine-muted">
            Verify UCI readiness and test one standard chess position. Results
            stay in this session.
          </p>
          {!data ? (
            <ReadState
              error={diagnostics.error}
              retry={diagnostics.refresh}
              loading="Loading diagnostics…"
            />
          ) : (
            <>
              {diagnostics.error && (
                <div className="engine-stack">
                  <FaultNotice fault={diagnostics.error} />
                  <div>
                    <Button onClick={() => void diagnostics.refresh()}>
                      Refresh diagnostics
                    </Button>
                  </div>
                </div>
              )}
              <dl className="engine-kv">
                <dt>Engine lifecycle</dt>
                <dd>{data.state}</dd>
                <dt>Loaded engine</dt>
                <dd>{data.engine?.name ?? "No process loaded"}</dd>
                {data.engine && (
                  <>
                    <dt>Local executable SHA-256</dt>
                    <dd className="engine-code">{data.engine.sha256}</dd>
                  </>
                )}
              </dl>
              <details>
                <summary>Advertised UCI options</summary>
                {data.options.length ? (
                  <dl className="engine-kv">
                    {data.options.map((option) => (
                      <div key={option.name} className="engine-kv-pair">
                        <dt>{option.name}</dt>
                        <dd>
                          {option.type}
                          {option.default !== null &&
                            ` · Default: ${option.default === "" ? "(empty)" : String(option.default)}`}
                          {option.min !== null &&
                            option.max !== null &&
                            ` · Range: ${option.min}–${option.max}`}
                          {option.var?.length
                            ? ` · Choices: ${option.var.join(", ")}`
                            : null}
                        </dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <p>No options available. Stockfish starts on demand.</p>
                )}
              </details>
              {data.error && data.error.code !== fault?.code && (
                <FaultNotice fault={data.error} />
              )}
            </>
          )}
          {!allowed && (
            <p className="engine-muted">
              A validated Stockfish installation is required to analyze a
              position.
            </p>
          )}
          <form
            className="engine-stack"
            onSubmit={(event) => {
              event.preventDefault();
              if (!busy && allowed && fen.trim()) run(fen.trim());
            }}
          >
            <label className="engine-field">
              Position FEN
              <input
                maxLength={128}
                value={fen}
                onChange={(event) => setFen(event.target.value)}
                required
                disabled={searching}
              />
            </label>
            <small>
              Complete standard chess FEN · depth 6 · 3-second UCI time limit
            </small>
            <div className="engine-actions">
              <Button type="submit" disabled={busy || !allowed || !fen.trim()}>
                Run test analysis
              </Button>
              {searching && (
                <Button
                  variant="destructive"
                  onClick={cancel}
                  disabled={cancelling || data?.state === "stopping"}
                >
                  {cancelling ? "Cancelling…" : "Cancel test analysis"}
                </Button>
              )}
            </div>
          </form>
          {searching && (
            <p role="status">
              {cancelling
                ? "Waiting for analysis cleanup…"
                : "Test analysis in progress…"}
            </p>
          )}
          {fault && <FaultNotice fault={fault} />}
          {result && line && (
            <div className="engine-stack" role="status">
              <strong>
                {result.engine.name} ·{" "}
                {(result.duration_seconds * 1000).toFixed(1)} ms
              </strong>
              <p>
                Depth {line.depth ?? "unavailable"} ·{" "}
                {line.mate !== null
                  ? `Mate ${line.mate}${line.mate_winner ? ` · ${line.mate_winner} wins` : ""}`
                  : `${line.centipawns} centipawns (White perspective)`}
                {line.score_bound && ` · ${line.score_bound} bound`}
              </p>
              {line.pv?.length ? (
                <p className="engine-code">Variation: {line.pv.join(" ")}</p>
              ) : null}
            </div>
          )}
        </div>
      </details>
    </Card>
  );
}
