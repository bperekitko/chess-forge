import { useEffect, useState } from "react";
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
type Preview = Draft & { exercises: ScheduledExercise[] };

export function BonusMission({
  day,
  refreshKey,
  busy,
  start,
}: {
  day: string;
  refreshKey: string;
  busy: boolean;
  start: (draft: Draft) => void;
}) {
  const [options, setOptions] = useState<Options>();
  const [minutes, setMinutes] = useState<string>();
  const [preview, setPreview] = useState<Preview>();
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
        await plannerRequest<Preview>("/sessions/bonus/preview", {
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
    <Card>
      <div className="planner-stack">
        <h2 className="dashboard-eyebrow">Bonus Mission</h2>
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
        {preview && (
          <ol className="planner-today-exercises">
            {preview.exercises.map((exercise) => (
              <li key={exercise.id}>
                <strong>{exercise.name}</strong> · {exercise.minutes} min
                {exercise.instructions && <p>{exercise.instructions}</p>}
              </li>
            ))}
          </ol>
        )}
        {error && <p role="alert">{error}</p>}
        <div className="planner-actions">
          {preview && (
            <Button
              className="button button-primary"
              disabled={busy || generating}
              onClick={() =>
                start({
                  id: preview.id,
                  day: preview.day,
                  minutes: preview.minutes,
                  templates: preview.templates,
                })
              }
            >
              Start Bonus Mission
            </Button>
          )}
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
