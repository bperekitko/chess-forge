import { Button } from "../ui/components";
import type {
  Action,
  Command,
  GameIdentity,
  Job,
  Progress,
  TimeRange,
} from "./api";

export const statusLabel = {
  queued: "Queued",
  running: "Running",
  paused: "Paused",
  completed: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
} as const;

const reasons: Record<string, string> = {
  user: "Paused by user.",
  queue_paused: "Waiting for the queue to resume.",
  thermal_critical: "Paused because the engine reached its thermal limit.",
};

export function players(game: GameIdentity) {
  return `${game.white_name ?? "Unknown White"} vs ${game.black_name ?? "Unknown Black"}`;
}

export function estimate(range: TimeRange | null) {
  if (!range) return "Unavailable";
  if (range.high_ms === 0) return "None remaining";
  const minutes = [
    Math.floor(range.low_ms / 60_000),
    Math.ceil(range.high_ms / 60_000),
  ];
  const [low, high] = minutes;
  if (low === 0 && high === 1) return "Under 1 min";
  return low === high ? `About ${high} min` : `${low}–${high} min`;
}

function recordedActiveTime(job: Job) {
  const elapsed = [job.performance.standard, job.performance.critical].reduce(
    (total, phase) =>
      total +
      [phase, phase.interrupted].reduce(
        (sum, time) =>
          sum +
          time.search_ms +
          time.reuse_ms +
          time.database_ms +
          time.processing_ms,
        0,
      ),
    0,
  );
  return elapsed >= 60_000
    ? `About ${Math.round(elapsed / 60_000)} min`
    : elapsed > 0
      ? "Under 1 min"
      : "Unavailable";
}

export function PhaseProgress({
  name,
  phase,
  compact = false,
}: {
  name: string;
  phase: Progress;
  compact?: boolean;
}) {
  const count =
    phase.total === null
      ? `${phase.completed} processed, total unknown`
      : `${phase.completed} / ${phase.total}`;
  return (
    <div className="analysis-progress">
      {compact ? (
        <div className="viewer-row">
          <small>{name}</small>
          <strong>{count}</strong>
        </div>
      ) : (
        <small>
          {name} · {count}
        </small>
      )}
      {phase.total !== null && phase.total > 0 && (
        <progress aria-label={name} value={phase.completed} max={phase.total} />
      )}
    </div>
  );
}

export function JobRow({
  job,
  disabled,
  change,
}: {
  job: Job;
  disabled: boolean;
  change: (command: Command) => void;
}) {
  const active =
    job.status === "running" ||
    job.status === "queued" ||
    job.status === "paused";
  const command = (action: Action, priority?: number) =>
    change({ runId: job.run.id, action, priority });
  const title = players(job.game);
  const reason = job.reason ?? job.run.failure ?? job.run.incomplete_reason;
  return (
    <li className="analysis-job">
      <div className="analysis-row">
        <strong>{title}</strong>
        <span className="analysis-status" data-status={job.status}>
          {statusLabel[job.status]}
        </span>
      </div>
      {job.game.played_on && <small>{job.game.played_on}</small>}
      {reason && <p className="analysis-reason">{reasons[reason] ?? reason}</p>}
      <PhaseProgress name="Standard positions" phase={job.progress.standard} />
      {job.progress.critical && (
        <PhaseProgress
          name="Critical candidates"
          phase={job.progress.critical}
        />
      )}
      {active && (
        <div className="analysis-estimate">
          <small>Recorded active processing · {recordedActiveTime(job)}</small>
          <small>Active time remaining · {estimate(job.eta.active)}</small>
          <small>Queue-relative ETA · {estimate(job.eta.elapsed)}</small>
        </div>
      )}
      <div
        className="analysis-actions"
        role="group"
        aria-label={`Controls for ${title}, job ${job.sequence}`}
      >
        {active ? (
          <>
            <form
              key={job.priority}
              onSubmit={(event) => {
                event.preventDefault();
                const value = new FormData(event.currentTarget).get("priority");
                if (
                  value !== null &&
                  value !== "" &&
                  Number(value) !== job.priority
                ) {
                  command("priority", Number(value));
                }
              }}
            >
              <label>
                Priority{" "}
                <input
                  name="priority"
                  type="number"
                  defaultValue={job.priority}
                  min={-100}
                  max={100}
                  required
                  disabled={disabled}
                />
              </label>
              <button type="submit" className="button" disabled={disabled}>
                Set priority
              </button>
            </form>
            {job.status === "paused" ? (
              <Button disabled={disabled} onClick={() => command("resume")}>
                Resume
              </Button>
            ) : (
              <Button disabled={disabled} onClick={() => command("pause")}>
                Pause
              </Button>
            )}
            <Button disabled={disabled} onClick={() => command("cancel")}>
              Cancel
            </Button>
          </>
        ) : (
          <>
            <small>Priority {job.priority}</small>
            {job.status === "failed" && (
              <Button disabled={disabled} onClick={() => command("retry")}>
                Retry
              </Button>
            )}
            <Button disabled={disabled} onClick={() => command("reanalyze")}>
              Reanalyze
            </Button>
          </>
        )}
      </div>
    </li>
  );
}
