import { useEffect, useRef, useState } from "react";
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
  active,
  busy,
  preview,
  setPreview,
}: {
  day: string;
  refreshKey: string;
  active: boolean;
  busy: boolean;
  preview: BonusPreview | undefined;
  setPreview: (preview: BonusPreview | undefined) => void;
}) {
  const [options, setOptions] = useState<Options>();
  const [minutes, setMinutes] = useState<string>();
  const [error, setError] = useState("");
  const [generating, setGenerating] = useState(false);
  const [loadFailed, setLoadFailed] = useState(false);
  const generateButton = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (active) return;
    const controller = new AbortController();
    void plannerRequest<Options>(
      "/sessions/bonus",
      undefined,
      controller.signal,
    ).then(
      (result) => {
        if (!controller.signal.aborted) {
          setOptions(result);
          setLoadFailed(false);
        }
      },
      () => {
        if (!controller.signal.aborted) {
          setOptions(undefined);
          setLoadFailed(true);
        }
      },
    );
    return () => controller.abort();
  }, [day, refreshKey, active]);

  const available = !active && options?.day === day && options.available;
  const duration = minutes ?? String(options?.default_minutes ?? "");
  const valid =
    /^\d+$/.test(duration) &&
    Number(duration) >= 1 &&
    Number(duration) <= (options?.default_minutes ?? 0);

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
    <Card
      className={
        available ? "dashboard-bonus bonus-available" : "dashboard-bonus"
      }
    >
      <div className="bonus-layout" data-preview={Boolean(preview)}>
        <h2 className="dashboard-card-title">
          <Icon name="trophy" />
          Bonus Mission
        </h2>
        {!available ? (
          <>
            <p className="field-note">
              {active
                ? "Finish the current session first."
                : loadFailed
                  ? "Unable to check bonus availability."
                  : options?.day !== day
                    ? "Checking bonus availability…"
                    : "Available after completing today’s scheduled mission."}
            </p>
            <span className="bonus-lock">
              <Icon name="lock" />
            </span>
          </>
        ) : (
          <div className="bonus-form">
            <p className="field-note">Optional extra training is available.</p>
            <label className="bonus-duration">
              Duration (minutes)
              <input
                type="number"
                min={1}
                max={options?.default_minutes}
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
                ref={generateButton}
                aria-busy={generating}
                disabled={!valid || busy || generating}
                onClick={() => void generate()}
              >
                {preview
                  ? "Regenerate Bonus Mission"
                  : "Generate Bonus Mission"}
              </Button>
              {preview && (
                <Button
                  disabled={busy || generating}
                  onClick={() => {
                    setPreview(undefined);
                    generateButton.current?.focus();
                  }}
                >
                  Cancel
                </Button>
              )}
            </div>
          </div>
        )}
      </div>
    </Card>
  );
}
