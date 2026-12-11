import { Button, Card } from "../ui/components";
import { degrees, gib, percent, type Hardware } from "./api";
import type { useEngineQuery } from "./queries";
import { Heading, Meter, ReadState } from "./shared";

export function HardwarePanel({
  hardware,
  distribution,
  onRefresh,
}: {
  hardware: ReturnType<typeof useEngineQuery<Hardware>>;
  distribution: string | null | undefined;
  onRefresh: () => void;
}) {
  const data = hardware.data;
  return (
    <Card className="engine-card">
      <div className="engine-row">
        <Heading name="System Hardware" icon="monitor" area="hardware" />
        <Button disabled={hardware.loading} onClick={onRefresh}>
          Refresh
        </Button>
      </div>
      {!data ? (
        <ReadState
          error={hardware.error}
          loading="Reading local hardware…"
          retry={onRefresh}
        />
      ) : (
        <>
          {hardware.error && (
            <p role="status" className="engine-muted">
              Refresh failed. Showing the last measurements.
            </p>
          )}
          <div>
            <h3>{data.cpu_model ?? "CPU model unavailable"}</h3>
            <small>
              {[distribution, data.architecture ?? "Architecture unavailable"]
                .filter(Boolean)
                .join(" · ")}
            </small>
          </div>
          <dl className="engine-metrics">
            {[
              ["Physical cores", data.physical_cores ?? "Unavailable"],
              ["Effective threads", data.effective_threads ?? "Unavailable"],
              ["Host RAM total", gib(data.ram_total_bytes)],
              ["CPU temperature", degrees(data.cpu_temperature_c)],
            ].map(([label, value]) => (
              <div key={label} className="engine-metric">
                <dt>{label}</dt>
                <dd>{value}</dd>
              </div>
            ))}
          </dl>
          <div className="engine-meterline">
            <div className="engine-row">
              <small>Host CPU utilization</small>
              <span>{percent(data.cpu_utilization_percent)}</span>
            </div>
            <Meter
              label="Host CPU utilization"
              value={data.cpu_utilization_percent}
            />
          </div>
          <div className="engine-meterline">
            <div className="engine-row">
              <small>Host memory utilization</small>
              <span>{percent(data.ram_utilization_percent)}</span>
            </div>
            <Meter
              label="Host memory utilization"
              value={data.ram_utilization_percent}
            />
            <small>
              Effective RAM available: {gib(data.effective_ram_available_bytes)}
            </small>
          </div>
          <details>
            <summary>Resource limits and sensors</summary>
            <dl className="engine-kv">
              <dt>Logical threads</dt>
              <dd>{data.logical_threads ?? "Unavailable"}</dd>
              <dt>CPU affinity</dt>
              <dd>{data.affinity_threads ?? "Unavailable"}</dd>
              <dt>Effective CPU capacity</dt>
              <dd>
                {data.cpu_capacity == null
                  ? "Unavailable"
                  : `${data.cpu_capacity} CPU equivalents`}
              </dd>
              <dt>Host RAM available</dt>
              <dd>{gib(data.ram_available_bytes)}</dd>
              <dt>Effective RAM total</dt>
              <dd>{gib(data.effective_ram_total_bytes)}</dd>
              <dt>Temperature reading</dt>
              <dd>{degrees(data.cpu_temperature_c)}</dd>
            </dl>
          </details>
        </>
      )}
    </Card>
  );
}
