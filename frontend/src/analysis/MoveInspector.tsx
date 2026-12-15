import { Button } from "../ui/components";
import {
  classification,
  evaluation,
  type inspectMove,
  type MoveEvidence,
} from "./viewerData";

export function MoveInspector({
  move,
  played,
  inspection,
  current,
  preview,
  togglePreview,
}: {
  move?: MoveEvidence;
  played?: string;
  inspection: ReturnType<typeof inspectMove>;
  current?: string;
  preview: boolean;
  togglePreview: () => void;
}) {
  if (!played)
    return (
      <p className="viewer-evaluation viewer-note">
        Select a move to inspect it.
      </p>
    );

  const { before, after, best, preliminary } = inspection;
  const assessment = classification(move);
  return (
    <section className="viewer-evaluation" aria-label="Selected move">
      <div className="viewer-row viewer-selected-title">
        <span>Selected move</span>
        <span
          className="viewer-classification"
          data-kind={assessment?.kind}
          data-suspected={assessment?.suspected || undefined}
        >
          {assessment?.label ?? "Classification unavailable"}
        </span>
      </div>
      <div className="viewer-compare">
        <div>
          <small>Played</small>
          <strong
            className="viewer-classification"
            data-kind={assessment?.kind}
            data-suspected={assessment?.suspected || undefined}
          >
            {played}
          </strong>
        </div>
        <div>
          <small>Best engine move</small>
          <strong data-best={!!best}>{best?.san ?? "—"}</strong>
          {preliminary && (
            <small className="viewer-preliminary">Preliminary</small>
          )}
        </div>
      </div>
      <div className="viewer-row viewer-selected-eval">
        <small>Evaluation · White</small>
        <strong>
          {evaluation(before)?.label ?? "—"} →{" "}
          <output>
            {evaluation(after)?.label ?? (move ? undefined : current) ?? "—"}
          </output>
        </strong>
      </div>
      {best && (
        <Button variant="primary" onClick={togglePreview}>
          {preview ? "Return to played position" : "Show best move"}
        </Button>
      )}
    </section>
  );
}
