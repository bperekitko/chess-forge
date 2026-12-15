import { Button } from "../ui/components";
import {
  classification,
  evaluation,
  inspectMove,
  type Evidence,
  type MoveEvidence,
  type Observation,
} from "./viewerData";

const reasons: Record<string, string> = {
  candidate_budget: "The run reached its limit for moves to verify.",
  active_search_budget:
    "The run used its search time before verification could finish.",
  incomplete_same_root_evidence:
    "The engine did not finish comparable searches for both moves from the same position.",
  depth_disagreement: "Searches at different depths disagreed about the move.",
  alternative_disagreement:
    "The search for alternative moves disagreed with the reference search.",
  alternative_budget:
    "The run reached its limit for searches of alternative moves.",
  incomplete_alternatives:
    "The engine did not finish the search for alternative moves.",
  ineligible_adjacent_evidence:
    "The positions before and after the move did not both have usable evaluations.",
  move_after_terminal_position:
    "The move follows a position that already ended the game.",
  "Legacy verification lacks comparable evidence under revision 0016.":
    "This older run lacks comparable searches for verification.",
  no_confirmed_critical_signal:
    "Verification did not confirm a significant error or other critical position.",
};

function ObservationDetails({
  label,
  observation,
}: {
  label: string;
  observation: Observation;
}) {
  const line = observation.lines.find(({ rank }) => rank === 1);
  return (
    <li>
      <strong>{label}</strong>
      <div>{observation.id}</div>
      <div>
        Depth {observation.attained_depth ?? "—"} attained /{" "}
        {observation.requested_depth ?? "—"} requested
      </div>
      <div>
        White-centric WDL (‰){" "}
        {line?.wins == null
          ? "—"
          : `${line.wins} / ${line.draws} / ${line.losses}`}
      </div>
      {observation.incomplete_reason && (
        <div>{observation.incomplete_reason}</div>
      )}
    </li>
  );
}

export function MoveInspector({
  evidence,
  move,
  played,
  inspection,
  current,
  preview,
  togglePreview,
}: {
  evidence?: Evidence;
  move?: MoveEvidence;
  played?: string;
  inspection: ReturnType<typeof inspectMove>;
  current: string;
  preview: boolean;
  togglePreview: () => void;
}) {
  const { before, after, reference, forced, best, preliminary, comparable } =
    inspection;
  const reason = move?.unresolved_reason;
  const history =
    evidence?.critical.filter(({ move_ply }) => move_ply === move?.ply) ?? [];
  const status = move?.verification_status;
  const assessment = classification(move);
  return (
    <section className="viewer-evaluation">
      <h2>{played ? "Selected move" : "Evaluation"}</h2>
      {played ? (
        <>
          <p>
            <strong>{played}</strong>{" "}
            {assessment ? (
              <span
                className="viewer-classification"
                data-kind={assessment.kind}
                data-suspected={assessment.suspected || undefined}
              >
                {assessment.label}
              </span>
            ) : (
              "· Classification unavailable"
            )}
          </p>
          <dl className="viewer-inspector-values">
            <dt>Best engine move</dt>
            <dd>
              {best?.san[0] ?? "Unavailable"}
              {preliminary && " (preliminary)"}
            </dd>
            <dt>Before played move</dt>
            <dd>{evaluation(before)?.label ?? "Unavailable"}</dd>
            <dt>After played move</dt>
            <dd>
              <output className="viewer-value">
                {evaluation(after)?.label ?? (move ? "Unavailable" : current)}
              </output>
            </dd>
          </dl>
          <small>White-centric evaluations · pawns for numerical scores</small>
          {best && (
            <p>
              <Button onClick={togglePreview}>
                {preview ? "Return to played position" : "Preview best move"}
              </Button>
            </p>
          )}
        </>
      ) : (
        <output className="viewer-value">{current}</output>
      )}
      {evidence && (
        <details>
          <summary>Evidence details</summary>
          {played && (
            <>
              <p>
                Verification ·{" "}
                {status === "pending"
                  ? "Pending"
                  : status === "verified"
                    ? "Verified"
                    : status === "unresolved"
                      ? "Unresolved"
                      : "Unavailable"}
              </p>
              {reason && (
                <p>
                  {reasons[reason] ??
                    "The saved evidence did not resolve the assessment."}
                </p>
              )}
              {best && (
                <p>
                  Engine line <strong>{best.san.join(" ")}</strong>
                </p>
              )}
              {comparable ? (
                <p>
                  Same-position comparison · Best{" "}
                  {evaluation(reference)?.label ?? "Unavailable"} · Played{" "}
                  {evaluation(forced)?.label ?? "Unavailable"}
                </p>
              ) : (
                forced && (
                  <p>
                    Played-move search (separate observation) ·{" "}
                    {evaluation(forced)?.label ?? "Unavailable"}
                  </p>
                )
              )}
            </>
          )}
          <p>
            {evidence.run.engine_name} {evidence.run.engine_version} · Run{" "}
            {evidence.run.id}
          </p>
          <p>Engine SHA-256 {evidence.run.engine_sha256}</p>
          {(evidence.run.failure || evidence.run.incomplete_reason) && (
            <p>{evidence.run.failure ?? evidence.run.incomplete_reason}</p>
          )}
          {move && (
            <>
              <dl className="viewer-inspector-values">
                <dt>Before ID</dt>
                <dd>{move.before_id ?? "—"}</dd>
                <dt>After ID</dt>
                <dd>{move.after_id ?? "—"}</dd>
                <dt>Verification reference ID</dt>
                <dd>{move.verification_reference_id ?? "—"}</dd>
                <dt>Played-move search ID</dt>
                <dd>{move.verification_id ?? "—"}</dd>
                <dt>Preliminary classification</dt>
                <dd>{move.preliminary_classification ?? "—"}</dd>
                <dt>Raw verification reason</dt>
                <dd>{reason ?? "—"}</dd>
              </dl>
              <ul>
                {before && (
                  <ObservationDetails label="Before" observation={before} />
                )}
                {after && (
                  <ObservationDetails label="After" observation={after} />
                )}
                {reference && (
                  <ObservationDetails
                    label="Verification reference"
                    observation={reference}
                  />
                )}
                {forced && (
                  <ObservationDetails
                    label="Played-move search"
                    observation={forced}
                  />
                )}
              </ul>
              {history.length > 0 && (
                <>
                  <h3>Verification history</h3>
                  <ul>
                    {history.map((flag) => (
                      <li key={flag.id}>
                        {flag.flag} · {flag.verification_status}
                        {flag.reason &&
                          ` · ${reasons[flag.reason] ?? "The saved evidence did not resolve this flag."}`}
                        <div>
                          {flag.id}
                          {flag.supersedes_id &&
                            ` (supersedes ${flag.supersedes_id})`}
                        </div>
                        {flag.reason && <div>Raw reason {flag.reason}</div>}
                      </li>
                    ))}
                  </ul>
                </>
              )}
            </>
          )}
        </details>
      )}
    </section>
  );
}
