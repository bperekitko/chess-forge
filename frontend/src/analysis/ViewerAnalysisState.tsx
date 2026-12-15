import { useEffect, useRef, useState } from "react";
import { Button } from "../ui/components";
import { applyCommand, readAnalysisJob, type Command, type Job } from "./api";
import { estimate, PhaseProgress } from "./JobRow";
import type { viewerRunStatus } from "./viewerData";

const waiting = {
  Queued: {
    symbol: "◷",
    title: "Queued for analysis",
    action: "Cancel request",
    command: "cancel",
  },
  Analyzing: {
    symbol: "↻",
    title: "Analyzing game",
    action: "Pause analysis",
    command: "pause",
  },
  Paused: {
    symbol: "Ⅱ",
    title: "Analysis paused",
    action: "Resume analysis",
    command: "resume",
  },
  Failed: {
    symbol: "!",
    title: "Analysis failed",
    action: "Retry analysis",
    command: "retry",
  },
} as const;

export function ViewerAnalysisState({
  gameId,
  runId,
  status,
  visible,
  onChange,
}: {
  gameId: string;
  runId?: string;
  status: ReturnType<typeof viewerRunStatus> | "Unavailable" | "Loading";
  visible: boolean;
  onChange: (runId: string) => void;
}) {
  const [job, setJob] = useState<Job>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const command = useRef<AbortController | null>(null);
  const state =
    status in waiting ? waiting[status as keyof typeof waiting] : undefined;
  const action: Exclude<Command, { paused: boolean }> | undefined =
    state && runId
      ? { runId, action: state.command }
      : status === "Not analyzed"
        ? { gameId }
        : undefined;

  useEffect(() => () => command.current?.abort(), []);

  useEffect(() => {
    if (!runId || !visible || status !== "Analyzing") return;
    const controller = new AbortController();
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh(id: string) {
      try {
        const response = await readAnalysisJob(id, signal);
        if (!signal.aborted) setJob(response);
      } catch {
        if (!signal.aborted) setJob(undefined);
      } finally {
        if (!signal.aborted) timer = setTimeout(() => void refresh(id), 4000);
      }
    }
    void refresh(runId);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [runId, status, visible]);

  async function submit() {
    if (!action || command.current) return;
    const controller = new AbortController();
    command.current = controller;
    setBusy(true);
    setFailed(false);
    try {
      const updated = await applyCommand(action, controller.signal);
      if (!controller.signal.aborted) onChange(updated.run.id);
    } catch {
      if (!controller.signal.aborted) setFailed(true);
    } finally {
      command.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  const progress =
    status === "Analyzing" && job?.run.id === runId ? job : undefined;
  const activeEta = progress?.eta.active;
  const title =
    state?.title ??
    {
      "Not analyzed": "Not analyzed yet",
      Cancelled: "Analysis cancelled",
      Incomplete: "Analysis incomplete",
      Loading: "Loading analysis…",
      Unavailable: "Analysis unavailable.",
      Complete: "Analysis unavailable.",
      "Partial evidence": "Analysis unavailable.",
    }[status as Exclude<typeof status, keyof typeof waiting>];

  return (
    <div className="viewer-state">
      <span
        className="viewer-state-symbol"
        aria-hidden="true"
        data-failed={status === "Failed" || undefined}
      >
        {state?.symbol ?? "◇"}
      </span>
      <h2>{title}</h2>
      {status === "Queued" && <p>Waiting to start</p>}
      {progress && (
        <div className="viewer-progress">
          <PhaseProgress
            name="Standard analysis"
            compact
            phase={progress.progress.standard}
          />
          {progress.progress.phase === "critical" &&
            progress.progress.critical && (
              <PhaseProgress
                name="Critical review"
                compact
                phase={progress.progress.critical}
              />
            )}
          {activeEta && (
            <div className="viewer-row">
              <small>Active time remaining</small>
              <small>{estimate(activeEta)}</small>
            </div>
          )}
        </div>
      )}
      {action && (
        <Button
          variant={
            status === "Queued" || status === "Analyzing"
              ? "secondary"
              : "primary"
          }
          aria-busy={busy}
          disabled={busy}
          onClick={() => void submit()}
        >
          {state?.action ?? "Analyze game"}
        </Button>
      )}
      {failed && (
        <p role="alert">
          Could not update analysis. Try again or check Engine Settings.
        </p>
      )}
    </div>
  );
}
