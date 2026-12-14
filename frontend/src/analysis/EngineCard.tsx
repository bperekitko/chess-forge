import {
  activeBenchmark,
  profileLabel,
  words,
  type BenchmarkJob,
  type EngineStatus,
  type ResourceStatus,
} from "../engines/api";
import { readEngine, readResources } from "../engines/queries";
import { Button, Card } from "../ui/components";

export function readEngineOverview(signal: AbortSignal) {
  return Promise.all([
    readEngine(signal),
    readResources(signal),
    activeBenchmark(signal),
  ]);
}

export function EngineCard({
  data,
  error,
  openSettings,
}: {
  data?: [EngineStatus, ResourceStatus, BenchmarkJob | null];
  error?: string;
  openSettings: () => void;
}) {
  const [engine, resources, benchmark] = data ?? [];
  const selected = engine?.selected;
  const installation = selected?.installation;
  const resolved = resources?.resolved;
  const thermal = benchmark?.thermal;
  const availability = selected ? words(selected.status) : "No engine selected";
  return (
    <Card className="analysis-engine">
      <div className="analysis-row">
        <h2>Engine</h2>
        {engine && (
          <span
            className="analysis-status"
            data-status={
              selected?.status === "available" ? "completed" : "paused"
            }
          >
            {availability}
          </span>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      {!data && !error && <p role="status">Loading engine…</p>}
      {data && (
        <>
          {installation && (
            <div className="analysis-engine-name">
              <strong>{installation.name}</strong>
              <p>
                {[
                  installation.reported_version ?? installation.release_version,
                  installation.variant,
                ]
                  .filter(Boolean)
                  .join(" · ") || "Version unavailable"}
              </p>
            </div>
          )}
          {selected?.detail && <p>{selected.detail}</p>}
          {engine?.job?.status === "running" && (
            <p>Engine operation · {words(engine.job.phase)}</p>
          )}
          <dl className="analysis-engine-details">
            <div>
              <dt>Resource profile</dt>
              <dd>
                {resources
                  ? profileLabel(
                      resolved?.profile ?? resources.requested.profile,
                    )
                  : "Unavailable"}
              </dd>
            </div>
            <div>
              <dt>Effective Threads / Hash</dt>
              <dd>
                {resolved
                  ? `${resolved.effective.threads} / ${resolved.effective.hash_mib} MiB`
                  : "Unavailable"}
              </dd>
            </div>
          </dl>
          {resources?.error && <p>{resources.error.message}</p>}
          {thermal &&
            (thermal.level === "warning" ||
              thermal.level === "critical" ||
              benchmark.cooling_down) && (
              <p className="analysis-reason">
                Engine benchmark thermal status ·{" "}
                {benchmark.cooling_down ? "Cooling down" : thermal.level}
              </p>
            )}
        </>
      )}
      <Button onClick={openSettings}>Engine Settings</Button>
      <p className="analysis-notice">
        Estimates are approximate ranges. Queue position and cooling can change
        the elapsed time.
      </p>
    </Card>
  );
}
