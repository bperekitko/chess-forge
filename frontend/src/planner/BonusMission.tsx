import { useEffect, useState } from "react";
import { Icon } from "../ui/Icon";
import { Button, Card } from "../ui/components";
import { errorText, plannerRequest, type ScheduledExercise } from "./plans";

type Options = { day: string; available: boolean; default_minutes: number };
type Selection = { id: string; revision: number };
type Draft = {
  id: string;
  day: string;
  minutes: number;
  templates: Selection[];
};
export type BonusPreview = Draft & { exercises: ScheduledExercise[] };

export function BonusMission({
  day,
  refreshKey,
  busy,
  preview,
  setPreview,
}: {
  day: string;
  refreshKey: string;
  busy: boolean;
  preview: BonusPreview | undefined;
  setPreview: (preview: BonusPreview | undefined) => void;
}) {
  const [options, setOptions] = useState<Options>();
  const [minutes, setMinutes] = useState<string>();
  const [error, setError] = useState("");
  const [generating, setGenerating] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    void plannerRequest<Options>(
      "/sessions/bonus",
      undefined,
      controller.signal,
    ).then(
      (result) => {
        if (!controller.signal.aborted) setOptions(result);
      },
      () => {
        if (!controller.signal.aborted) setOptions(undefined);
      },
    );
    return () => controller.abort();
  }, [day, refreshKey]);

  if (!options?.available || options.day !== day) return null;
  const duration = minutes ?? String(options.default_minutes);
  const valid =
    /^\d+$/.test(duration) &&
    Number(duration) >= 1 &&
    Number(duration) <= options.default_minutes;

  async function generate() {
    setGenerating(true);
    setError("");
    try {
      setPreview(
        await plannerRequest<BonusPreview>("/sessions/bonus/preview", {
          method: "POST",
          body: { minutes: Number(duration) },
        }),
      );
    } catch (failure) {
      setPreview(undefined);
      setError(errorText(failure));
    } finally {
      setGenerating(false);
    }
  }

  return (
    <Card className="dashboard-bonus">
      <div className="bonus-layout" data-preview={Boolean(preview)}>
        <h2 className="dashboard-card-title">
          <Icon name="star" />
          Bonus Mission
        </h2>
        <label className="bonus-duration">
          Duration (minutes)
          <input
            type="number"
            min={1}
            max={options.default_minutes}
            value={duration}
            disabled={busy || generating}
            onChange={(event) => {
              setMinutes(event.target.value);
              setPreview(undefined);
              setError("");
            }}
          />
        </label>
        {error && <p role="alert">{error}</p>}
        <div className="planner-actions">
          <Button
            className={preview ? "button" : "button button-primary"}
            disabled={!valid || busy || generating}
            onClick={() => void generate()}
          >
            {preview ? "Regenerate Bonus Mission" : "Generate Bonus Mission"}
          </Button>
          {preview && (
            <Button
              disabled={busy || generating}
              onClick={() => setPreview(undefined)}
            >
              Cancel
            </Button>
          )}
        </div>
      </div>
    </Card>
  );
}
