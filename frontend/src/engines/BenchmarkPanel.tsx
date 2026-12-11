import { useCallback, useEffect, useId, useRef, useState } from "react";
import { Button, Card, StatusIndicator } from "../ui/components";
import {
  degrees,
  engineRequest,
  gib,
  measuredDate,
  mib,
  percent,
  presets,
  profileLabel,
  words,
  type BenchmarkJob,
  type BenchmarkView,
  type Fault,
  type Measurement,
  type Preset,
  type Profile,
} from "./api";
import { useEngineQuery } from "./queries";
import {
  FaultNotice,
  Heading,
  Notice,
  ReadState,
  type Confirmation,
} from "./shared";

const reasons: Record<string, string> = {
  engine: "Engine changed or awaits validation",
  hardware: "Hardware or effective limits changed",
  methodology: "Benchmark methodology changed",
  recommendation_policy: "Recommendation policy changed",
  resource_budget: "Outside the safe resource budget",
  incomplete_measurements: "Incomplete measurements",
  thermal_limit: "Historical thermal exclusion",
  thermal_warning: "Thermal warning observed",
  thermal_coverage: "Intermittent thermal readings",
  unstable_duration: "Timing varied too much",
};

const sources: Record<string, string> = {
  hwmon_critical: "Linux hardware sensor limit",
  zone_critical: "Linux thermal zone limit",
  fallback: "Conservative application fallback",
};

const elapsed = (seconds: number) => `${(seconds * 1000).toFixed(1)} ms`;
const nps = (value: number | null) =>
  value == null ? "Unavailable" : (value / 1e6).toFixed(2);

function ThermalDetails({ value }: { value: BenchmarkJob["thermal"] }) {
  if (value.level === "unavailable") {
    return (
      <p className="engine-muted">
        CPU temperature unavailable. No thermal readings from the application.
      </p>
    );
  }
  return (
    <Notice
      tone={
        value.level === "critical"
          ? "error"
          : value.level === "warning"
            ? "warning"
            : "info"
      }
    >
      <strong>
        {value.level === "critical"
          ? "Critical temperature"
          : value.level === "warning"
            ? "Thermal warning"
            : "Live temperature"}{" "}
        · {degrees(value.temperature_c)}
      </strong>
      <p>
        {value.sensor ?? "Sensor unavailable"} ·{" "}
        {sources[value.source ?? ""] ?? words(value.source ?? "unknown source")}
      </p>
      <p>
        Warning at {degrees(value.warning_c)} · Stop at {degrees(value.stop_c)}
      </p>
    </Notice>
  );
}

function Progress({
  job,
  cancelling,
  onCancel,
}: {
  job: BenchmarkJob;
  cancelling: boolean;
  onCancel: () => void;
}) {
  return (
    <div className="engine-stack">
      <div className="engine-row">
        <strong role="status">
          {job.cooling_down
            ? "Cooling down"
            : job.profile
              ? `Testing ${profileLabel(job.profile)}`
              : "Preparing benchmark"}
        </strong>
        <span>
          {job.completed_searches} / {job.total_searches}
        </span>
      </div>
      <progress
        className="engine-progress"
        aria-label="Benchmark search progress"
        aria-valuetext={`${job.completed_searches} of ${job.total_searches} searches`}
        value={job.completed_searches}
        max={job.total_searches}
      />
      <div className="engine-row">
        <small>
          {job.cooling_down
            ? "Waiting between profile blocks"
            : "Warm-up and measured searches"}
        </small>
        <Button variant="destructive" disabled={cancelling} onClick={onCancel}>
          {cancelling ? "Cancelling…" : "Cancel benchmark"}
        </Button>
      </div>
      {cancelling && (
        <p role="status">Waiting for Stockfish process cleanup…</p>
      )}
      <ThermalDetails value={job.thermal} />
    </div>
  );
}

function Results({
  view,
  currentProfile,
  engineSha,
  canStage,
  onStage,
}: {
  view: BenchmarkView;
  currentProfile?: Profile;
  engineSha?: string | null;
  canStage: boolean;
  onStage: (profile: Preset) => void;
}) {
  const { result } = view;
  const rows = presets.flatMap((profile) => {
    const value = result.profiles[profile];
    return value ? [{ profile, value }] : [];
  });
  const comparable = rows.every(({ value }) => value.depth === result.depth);
  const maxDuration = Math.max(
    ...rows.map(({ value }) => value.duration_seconds),
    0,
  );
  const fastest = Math.min(...rows.map(({ value }) => value.duration_seconds));
  const verifying = engineSha === undefined;
  const stale =
    view.stale_reasons.length > 0 ||
    (!verifying && engineSha !== result.engine.sha256);
  const staleReasons = view.stale_reasons.length
    ? view.stale_reasons
    : ["engine"];
  const recommendation = stale || verifying ? null : view.recommendation;
  return (
    <div className="engine-stack">
      <div className="engine-row">
        <h3>Benchmark results</h3>
        <small>
          {measuredDate(result.measured_at)} · {result.engine.name} ·
          Methodology v{result.methodology_version}
        </small>
      </div>
      <div className="engine-benchmark-columns">
        <div className="engine-bars">
          <div>
            <h3>Median search duration</h3>
            <small>
              {comparable
                ? `Lower is better · depth ${result.depth}`
                : "Reported search depths differ"}
            </small>
          </div>
          {rows.map(({ profile, value }) => (
            <div
              key={profile}
              className="engine-bar"
              data-fastest={comparable && value.duration_seconds === fastest}
            >
              <div className="engine-row">
                <span>{profileLabel(profile)}</span>
                <strong>{elapsed(value.duration_seconds)}</strong>
              </div>
              <div className="engine-track" aria-hidden="true">
                <span
                  style={{
                    width: `${maxDuration ? (value.duration_seconds / maxDuration) * 100 : 0}%`,
                  }}
                />
              </div>
            </div>
          ))}
        </div>
        <div className="engine-stack">
          {stale ? (
            <Notice>
              <strong>Historical result · stale</strong>
              <p>
                {staleReasons
                  .map((reason) => reasons[reason] ?? words(reason))
                  .join(" · ")}
              </p>
              <p>Run a new benchmark for a current recommendation.</p>
            </Notice>
          ) : verifying ? (
            <Notice tone="info">
              Checking whether this result applies to the current engine.
            </Notice>
          ) : recommendation ? (
            <Notice tone="success">
              <strong>
                Recommended: {profileLabel(recommendation.profile)}
              </strong>
              <p>{recommendation.explanation}</p>
              <p>
                Selected:{" "}
                {currentProfile ? profileLabel(currentProfile) : "Unavailable"}
              </p>
              {recommendation.profile !== currentProfile && (
                <Button
                  className="engine-notice-action"
                  disabled={!canStage}
                  onClick={() => onStage(recommendation.profile)}
                >
                  Use recommended profile
                </Button>
              )}
            </Notice>
          ) : (
            <Notice>
              <strong>No profile recommendation</strong>
              {currentProfile && (
                <p>Selected: {profileLabel(currentProfile)}</p>
              )}
            </Notice>
          )}
          {Object.keys(result.recommendation_exclusions).length > 0 && (
            <ul
              className="engine-exclusions"
              aria-label="Reasons profiles were excluded"
            >
              {presets.flatMap((profile) => {
                const reason = result.recommendation_exclusions[profile];
                return reason
                  ? [
                      <li key={profile}>
                        {profileLabel(profile)} ·{" "}
                        {reasons[reason] ?? words(reason)}
                      </li>,
                    ]
                  : [];
              })}
            </ul>
          )}
          {rows.some(({ value }) => value.cpu_temperature_c == null) && (
            <small>
              Temperature readings are unavailable for one or more profiles.
              Timing results provide no thermal assurance for those profiles.
            </small>
          )}
        </div>
      </div>
      <div
        className="engine-table-wrap"
        tabIndex={0}
        role="region"
        aria-label="Scroll benchmark measurements"
      >
        <table
          className="engine-table"
          aria-label="Benchmark profile comparison"
        >
          <thead>
            <tr>
              {[
                "Profile",
                "Time (ms)",
                "MN/s",
                "Depth",
                "Variation",
                "CPU",
                "Peak RSS",
                "Available RAM",
                "Peak temp.",
              ].map((heading) => (
                <th scope="col" key={heading}>
                  {heading}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map(({ profile, value }) => (
              <MeasurementRow key={profile} profile={profile} value={value} />
            ))}
          </tbody>
        </table>
      </div>
      <details>
        <summary>Methodology and limitations</summary>
        <p>
          {result.positions.length} positions · {result.repetitions} measured
          repetitions per position · requested depth {result.depth} · MultiPV{" "}
          {result.multipv}.
        </p>
        <p>
          Elapsed time is the primary comparison. NPS is supporting evidence.
          Timing can vary between runs and temperature is sampled.
        </p>
        <dl className="engine-kv">
          <dt>Recommendation policy</dt>
          <dd>v{result.recommendation_policy_version}</dd>
          <dt>Engine fingerprint</dt>
          <dd className="engine-code">{result.engine.sha256}</dd>
        </dl>
      </details>
    </div>
  );
}

function MeasurementRow({
  profile,
  value,
}: {
  profile: Preset;
  value: Measurement;
}) {
  return (
    <tr>
      <th scope="row">{profileLabel(profile)}</th>
      <td>{(value.duration_seconds * 1000).toFixed(1)}</td>
      <td>{nps(value.nps)}</td>
      <td>{value.depth ?? "Unavailable"}</td>
      <td>{percent(value.duration_variability_percent)}</td>
      <td>{percent(value.cpu_utilization_percent)}</td>
      <td>{mib(value.peak_engine_memory_bytes)}</td>
      <td>{gib(value.available_memory_bytes)}</td>
      <td>{degrees(value.cpu_temperature_c)}</td>
    </tr>
  );
}

export function BenchmarkPanel({
  job,
  history,
  fault,
  busy,
  allowed,
  cancelling,
  currentProfile,
  engineSha,
  visible,
  confirm,
  start,
  cancel,
  onStage,
}: {
  job: BenchmarkJob | null | undefined;
  history: ReturnType<typeof useEngineQuery<BenchmarkView[]>>;
  fault?: Fault;
  busy: boolean;
  allowed: boolean;
  cancelling: boolean;
  currentProfile?: Profile;
  engineSha?: string | null;
  visible: boolean;
  confirm: (confirmation: Confirmation) => void;
  start: () => Promise<void>;
  cancel: () => void;
  onStage: (profile: Preset) => void;
}) {
  const resultId = useId();
  const resultHeading = useRef<HTMLDivElement>(null);
  const [offset, setOffset] = useState(0);
  const [viewing, setViewing] = useState<string>();
  const newest = history.data?.[0]?.result.id;
  const readOlder = useCallback(
    (signal: AbortSignal) =>
      engineRequest<BenchmarkView[]>(`/benchmarks?limit=20&offset=${offset}`, {
        signal,
      }),
    [offset],
  );
  const older = useEngineQuery(readOlder);
  const { refresh: refreshOlder } = older;
  useEffect(() => {
    if (visible && offset > 0 && history.data) void refreshOlder();
  }, [visible, offset, history.data, refreshOlder]);
  const records = (offset === 0 ? history.data : older.data) ?? [];
  const selectedRecord = records.find(({ result }) => result.id === viewing);
  const viewed = selectedRecord ?? history.data?.[0];
  const running = job?.status === "running";

  function run() {
    confirm({
      area: "benchmark",
      title: "Run hardware benchmark?",
      label: "Start benchmark",
      detail:
        "The benchmark runs all four presets, including Maximum. It can briefly use all available CPU threads and raise CPU temperature. Your selected profile stays unchanged.",
      apply: async () => {
        await start();
        setViewing(undefined);
        setOffset(0);
      },
    });
  }

  return (
    <Card className="engine-card engine-wide">
      <div className="engine-row">
        <Heading name="Hardware Benchmark" icon="rating" area="benchmark" />
        {job && (
          <StatusIndicator
            tone={
              job.status === "completed"
                ? "success"
                : job.status === "failed"
                  ? "error"
                  : "warning"
            }
          >
            {job.status[0].toUpperCase() + job.status.slice(1)}
          </StatusIndicator>
        )}
      </div>
      <p className="engine-muted">
        Compare all four presets at equal search depth. The workload includes
        Maximum and can raise CPU temperature.
      </p>
      {running ? (
        <Progress job={job} cancelling={cancelling} onCancel={cancel} />
      ) : (
        <div className="engine-actions">
          <Button variant="primary" disabled={!allowed || busy} onClick={run}>
            {job?.status === "failed" || job?.status === "cancelled"
              ? "Retry benchmark"
              : "Run benchmark"}
          </Button>
          <small>Up to 5 minutes</small>
        </div>
      )}
      {!allowed && !running && (
        <p className="engine-muted">
          A validated Stockfish installation is required to run the benchmark.
        </p>
      )}
      {job?.status === "cancelled" && (
        <Notice tone="success" live>
          Benchmark cancelled. Stockfish cleanup completed.
        </Notice>
      )}
      {job?.status === "failed" && job.thermal.level === "critical" && (
        <ThermalDetails value={job.thermal} />
      )}
      {job?.error && <FaultNotice fault={job.error} />}
      {fault && <FaultNotice fault={fault} />}
      {history.error && history.data && (
        <div className="engine-actions">
          <FaultNotice fault={history.error} />
          <Button onClick={() => void history.refresh()}>
            Refresh results
          </Button>
        </div>
      )}
      <div
        ref={resultHeading}
        tabIndex={-1}
        id={resultId}
        className="engine-stack"
      >
        {viewed ? (
          <Results
            view={viewed}
            currentProfile={currentProfile}
            engineSha={
              history.error || (offset > 0 && older.loading)
                ? undefined
                : engineSha
            }
            canStage={!busy && !history.error}
            onStage={onStage}
          />
        ) : history.data ? (
          <div className="engine-empty">
            No completed benchmarks yet. Run a benchmark to compare profiles.
          </div>
        ) : (
          <ReadState
            error={history.error}
            retry={history.refresh}
            loading="Loading benchmark history…"
          />
        )}
      </div>
      {history.data && history.data.length > 0 && (
        <details>
          <summary>Benchmark history</summary>
          <div className="engine-stack">
            {offset > 0 && older.loading ? (
              <p role="status">Loading earlier benchmarks…</p>
            ) : offset > 0 && older.error ? (
              <ReadState
                error={older.error}
                retry={older.refresh}
                loading="Loading earlier benchmarks…"
              />
            ) : records.length === 0 ? (
              <p>No earlier benchmarks.</p>
            ) : (
              records.map((entry) => (
                <div
                  className="engine-row engine-installation-row"
                  key={entry.result.id}
                >
                  <div>
                    <strong>{measuredDate(entry.result.measured_at)}</strong>
                    <p className="engine-subline">
                      {entry.result.engine.name} · Methodology v
                      {entry.result.methodology_version}
                      {entry.stale_reasons.length > 0 ? " · Stale" : ""}
                      {newest === entry.result.id ? " · Latest" : ""}
                    </p>
                  </div>
                  <Button
                    aria-controls={resultId}
                    aria-label={`View benchmark from ${measuredDate(entry.result.measured_at)}`}
                    onClick={() => {
                      setViewing(entry.result.id);
                      resultHeading.current?.focus();
                    }}
                  >
                    View
                  </Button>
                </div>
              ))
            )}
            {(offset > 0 || records.length === 20) && (
              <div className="engine-actions">
                <Button
                  disabled={offset === 0}
                  onClick={() => setOffset((value) => value - 20)}
                >
                  Newer benchmarks
                </Button>
                <Button
                  disabled={records.length < 20 || older.loading}
                  onClick={() => setOffset((value) => value + 20)}
                >
                  Earlier benchmarks
                </Button>
              </div>
            )}
          </div>
        </details>
      )}
    </Card>
  );
}
