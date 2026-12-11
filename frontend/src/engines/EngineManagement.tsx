import { useEffect, useId, useRef, useState } from "react";
import { Button, Card, StatusIndicator } from "../ui/components";
import {
  engineRequest,
  measuredDate,
  mib,
  words,
  type Candidate,
  type EngineJob,
  type EngineStatus,
  type Fault,
  type Release,
  type Update,
} from "./api";
import { useEngineQuery } from "./queries";
import {
  FaultNotice,
  Heading,
  Notice,
  ReadState,
  type Confirmation,
} from "./shared";

const readDiscovery = (signal: AbortSignal) =>
  engineRequest<Candidate[]>("/discovery", { signal });
const readLatest = (signal: AbortSignal) =>
  engineRequest<Release>("/releases/latest", { signal });
const readUpdate = (signal: AbortSignal) =>
  engineRequest<Update>("/updates", { signal });

const availability: Record<string, string> = {
  available: "Available",
  unvalidated: "Revalidation required",
  changed: "Executable changed",
  missing: "Executable missing",
  incompatible: "Incompatible",
  invalid: "Invalid executable",
  unavailable: "Unavailable",
  unregistered: "Unregistered installation",
};

function archiveLabel(verification: string) {
  switch (verification) {
    case "publisher_sha256":
      return "Publisher archive SHA-256 matched";
    case "not_applicable":
      return "Not applicable for an external executable";
    default:
      return "Publisher archive SHA-256 unavailable";
  }
}

function identityLabel(candidate: Candidate) {
  return candidate.installation?.name ?? candidate.path;
}

function installationSide(candidate: Candidate) {
  const installation = candidate.installation;
  return installation?.origin === "managed"
    ? ["Managed installation", installation.variant].filter(Boolean).join(" · ")
    : "External executable";
}

function JobProgress({ job }: { job: EngineJob }) {
  if (job.status === "failed" || job.status === "interrupted") {
    return (
      <FaultNotice
        fault={{
          code: job.code ?? job.status,
          message: job.error ?? "The engine operation was interrupted.",
        }}
      />
    );
  }
  if (job.status === "completed")
    return (
      <Notice tone="success" live>
        Engine operation completed.
      </Notice>
    );
  return (
    <div className="engine-stack">
      <p role="status">Engine operation in progress · {words(job.phase)}</p>
      {job.phase === "downloading" && (
        <>
          <progress
            aria-label="Engine download progress"
            className="engine-progress"
            max={job.total_bytes ?? undefined}
            value={
              job.total_bytes
                ? Math.min(job.downloaded_bytes, job.total_bytes)
                : undefined
            }
          />
          <small>
            {mib(job.downloaded_bytes)} downloaded
            {job.total_bytes ? ` of ${mib(job.total_bytes)}` : ""}
          </small>
        </>
      )}
    </div>
  );
}

export function EngineManagement({
  engine,
  lifecycle,
  busy,
  fault,
  confirm,
  updateJob,
}: {
  engine: ReturnType<typeof useEngineQuery<EngineStatus>>;
  lifecycle: string | undefined;
  busy: boolean;
  fault?: Fault;
  confirm: (confirmation: Confirmation) => void;
  updateJob: (job: EngineJob) => void;
}) {
  const [managing, setManaging] = useState(false);
  const [path, setPath] = useState("");
  const [lookup, setLookup] = useState<"release" | "update">();
  const managementId = useId();
  const heading = useRef<HTMLHeadingElement>(null);
  const releaseNotice = useRef<HTMLDivElement>(null);
  const discovery = useEngineQuery(readDiscovery);
  const latest = useEngineQuery(readLatest);
  const updates = useEngineQuery(readUpdate);
  const data = engine.data;
  const { refresh: refreshDiscovery } = discovery;
  const lastCompleted = data?.job?.status === "completed" ? data.job.id : null;
  useEffect(() => {
    if (managing) void refreshDiscovery();
  }, [managing, lastCompleted, refreshDiscovery]);
  const selected = data?.selected;
  const installation = selected?.installation;
  const release = lookup === "update" ? updates.data?.release : latest.data;
  const lookupError = lookup === "update" ? updates.error : latest.error;
  const lookupLoading = lookup === "update" ? updates.loading : latest.loading;

  function openManagement() {
    if (managing) {
      setManaging(false);
      return;
    }
    setManaging(true);
    requestAnimationFrame(() => heading.current?.focus());
  }

  function changeEngine(
    endpoint: "selection" | "installations" | "rollback",
    body: { path: string } | { tag: string } | { installation_id: string },
    title: string,
    detail: string,
    label: string,
  ) {
    confirm({
      area: "engine",
      title,
      detail,
      label,
      apply: async () => {
        updateJob(
          await engineRequest<EngineJob>(`/${endpoint}`, {
            method: "POST",
            body: { ...body, confirmed: true },
          }),
        );
      },
    });
  }

  function selectExecutable(executable: string, revalidate = false) {
    changeEngine(
      "selection",
      { path: executable },
      revalidate ? "Revalidate executable?" : "Select trusted executable?",
      `ChessForge will execute ${executable} to validate its Stockfish identity. Continue only if you trust this file.`,
      revalidate ? "Revalidate executable" : "Select executable",
    );
  }

  function selectManaged(candidate: Candidate) {
    const item = candidate.installation;
    if (!item) return;
    const revalidate =
      candidate.status === "unvalidated" && item.id === installation?.id;
    changeEngine(
      "rollback",
      { installation_id: item.id },
      revalidate
        ? "Revalidate managed installation?"
        : "Roll back to managed installation?",
      `ChessForge will check the saved fingerprint and validate ${item.name} before selecting it.`,
      revalidate ? "Revalidate installation" : "Confirm rollback",
    );
  }

  function install(
    tag: string,
    version: string,
    kind: "install" | "update" | "repair",
  ) {
    const label = { install: "Install", update: "Update", repair: "Repair" }[
      kind
    ];
    changeEngine(
      "installations",
      { tag },
      `${label} Stockfish ${version}?`,
      `ChessForge will download the official ${tag} release and select it after validation succeeds.`,
      `Confirm ${kind}`,
    );
  }

  async function lookupRelease(kind: "release" | "update") {
    setLookup(kind);
    await (kind === "release" ? latest.refresh() : updates.refresh());
    requestAnimationFrame(() => releaseNotice.current?.focus());
  }

  const isUpdate =
    lookup === "update" && updates.data?.update_available === true;
  const alreadyInstalled =
    release != null &&
    installation?.release_tag === release.tag &&
    selected?.status === "available";
  const canRepair =
    release != null &&
    installation?.release_tag === release.tag &&
    selected?.status !== "available";
  const candidates =
    discovery.data?.filter(
      (item) =>
        item.origin !== "selected" &&
        item.path !== selected?.path &&
        (!item.installation || item.installation.id !== installation?.id),
    ) ?? [];
  const canRevalidate =
    selected?.status === "unvalidated" && installation != null;
  const needsRepair =
    selected &&
    installation?.origin === "managed" &&
    ["missing", "changed", "invalid"].includes(selected.status) &&
    installation.release_tag;
  return (
    <Card className="engine-card">
      <div className="engine-row">
        <Heading name="Chess Engine" icon="cpu" area="engine" />
        {data && (
          <StatusIndicator
            tone={selected?.status === "available" ? "success" : "warning"}
          >
            {selected
              ? (availability[selected.status] ?? words(selected.status))
              : "Not selected"}
          </StatusIndicator>
        )}
      </div>
      {!data ? (
        <ReadState
          error={engine.error}
          loading="Checking engine availability…"
          retry={engine.refresh}
        />
      ) : (
        <>
          {engine.error && (
            <div className="engine-stack">
              <FaultNotice fault={engine.error} />
              <div>
                <Button onClick={() => void engine.refresh()}>
                  Refresh engine status
                </Button>
              </div>
            </div>
          )}
          <div>
            <p className="engine-name">
              {installation?.name ?? "No engine selected"}
            </p>
            <p className="engine-subline">
              {selected
                ? installationSide(selected)
                : "Select a trusted Stockfish executable or install an official release."}
            </p>
          </div>
          {installation && (
            <div className="engine-subline">
              <StatusIndicator
                tone={
                  installation.archive_verification === "publisher_sha256"
                    ? "success"
                    : "warning"
                }
              >
                {archiveLabel(installation.archive_verification)}
              </StatusIndicator>
            </div>
          )}
          {selected && selected.status !== "available" && (
            <Notice>
              <strong>
                {availability[selected.status] ?? words(selected.status)}
              </strong>
              <p>
                {selected.detail ??
                  "Validate the saved reference before using the engine."}
              </p>
            </Notice>
          )}
          {!data.host.supported && (
            <Notice>Engine validation is supported on Ubuntu x86-64.</Notice>
          )}
          <div className="engine-actions">
            <Button
              variant="primary"
              aria-expanded={managing}
              aria-controls={managementId}
              onClick={openManagement}
            >
              {managing ? "Hide installations" : "Manage installations"}
            </Button>
            <Button
              disabled={busy || lookupLoading}
              onClick={() => lookupRelease("update")}
            >
              Check for updates
            </Button>
            {canRevalidate && (
              <Button
                disabled={busy || !data.host.supported}
                onClick={() =>
                  installation.origin === "managed"
                    ? selectManaged(selected)
                    : selectExecutable(selected.path, true)
                }
              >
                Revalidate
              </Button>
            )}
            {needsRepair && (
              <Button
                disabled={busy || !data.host.supported}
                onClick={() =>
                  install(
                    needsRepair,
                    installation.release_version ?? needsRepair,
                    "repair",
                  )
                }
              >
                Repair installation
              </Button>
            )}
            {selected?.status === "changed" &&
              installation?.origin === "external" && (
                <Button
                  disabled={busy || !data.host.supported}
                  onClick={() => selectExecutable(selected.path)}
                >
                  Review changed executable
                </Button>
              )}
          </div>
          {lookup && (
            <div ref={releaseNotice} tabIndex={-1}>
              {lookupLoading ? (
                <p role="status">Checking official Stockfish releases…</p>
              ) : lookupError ? (
                <FaultNotice fault={lookupError} />
              ) : (
                release && (
                  <Notice>
                    <strong>
                      {isUpdate
                        ? "Update available"
                        : `Official Stockfish ${release.version}`}
                    </strong>
                    {lookup === "update" && (
                      <p>
                        {updates.data?.update_available === false
                          ? "The selected managed engine is up to date."
                          : updates.data?.update_available === null
                            ? "No version comparison is available for this selection."
                            : `Currently selected release: ${updates.data?.selected_release}.`}
                      </p>
                    )}
                    {release.asset ? (
                      <>
                        <p>
                          {release.asset.name} · {mib(release.asset.size)}
                        </p>
                        <p>
                          {release.asset.archive_verification ===
                          "publisher_sha256"
                            ? "Publisher SHA-256 is available for verification during installation."
                            : "The publisher did not provide an archive SHA-256."}
                        </p>
                        {!alreadyInstalled &&
                          (lookup === "release" ||
                            isUpdate ||
                            updates.data?.update_available == null ||
                            canRepair) && (
                            <Button
                              className="engine-notice-action"
                              variant="primary"
                              disabled={busy || !data.host.supported}
                              onClick={() =>
                                install(
                                  release.tag,
                                  release.version,
                                  isUpdate
                                    ? "update"
                                    : canRepair
                                      ? "repair"
                                      : "install",
                                )
                              }
                            >
                              {isUpdate
                                ? "Install update"
                                : canRepair
                                  ? "Repair from official release"
                                  : "Install official release"}
                            </Button>
                          )}
                      </>
                    ) : (
                      <p>
                        No compatible release asset is available for this host.
                      </p>
                    )}
                  </Notice>
                )
              )}
            </div>
          )}
          {data.job && <JobProgress job={data.job} />}
          {fault && <FaultNotice fault={fault} />}
          <section
            id={managementId}
            hidden={!managing}
            className="engine-installations engine-stack"
          >
            <div className="engine-row">
              <h3 ref={heading} tabIndex={-1}>
                Installations
              </h3>
              <Button
                disabled={discovery.loading}
                onClick={() => void discovery.refresh()}
              >
                Refresh discovery
              </Button>
            </div>
            {discovery.loading && (
              <p role="status">Finding local executables…</p>
            )}
            {discovery.error && <FaultNotice fault={discovery.error} />}
            {discovery.data && candidates.length === 0 && (
              <p className="engine-muted">No other installations found.</p>
            )}
            {candidates.map((candidate) => {
              const item = candidate.installation;
              const managed = item?.origin === "managed";
              const usable =
                candidate.status === "available" ||
                candidate.status === "unvalidated";
              return (
                <div
                  key={item?.id ?? candidate.path}
                  className="engine-installation-row"
                >
                  <div className="engine-row">
                    <div>
                      <strong>{identityLabel(candidate)}</strong>
                      <p className="engine-subline">
                        {managed ? "Managed" : "Existing executable"} ·{" "}
                        {availability[candidate.status] ??
                          words(candidate.status)}
                      </p>
                    </div>
                    {usable && (
                      <Button
                        disabled={busy || !data.host.supported}
                        onClick={() =>
                          managed
                            ? selectManaged(candidate)
                            : selectExecutable(candidate.path)
                        }
                      >
                        {managed ? "Rollback" : "Select"}
                      </Button>
                    )}
                    {managed &&
                      item.release_tag &&
                      ["missing", "changed", "invalid"].includes(
                        candidate.status,
                      ) && (
                        <Button
                          disabled={busy || !data.host.supported}
                          onClick={() =>
                            install(
                              item.release_tag!,
                              item.release_version ?? item.release_tag!,
                              "repair",
                            )
                          }
                        >
                          Repair
                        </Button>
                      )}
                  </div>
                  {candidate.detail && (
                    <p className="engine-muted">{candidate.detail}</p>
                  )}
                  {item && (
                    <details>
                      <summary>Installation identity</summary>
                      <dl className="engine-kv">
                        <dt>Executable</dt>
                        <dd className="engine-code">{candidate.path}</dd>
                        <dt>Local fingerprint</dt>
                        <dd className="engine-code">{item.sha256}</dd>
                        <dt>Archive verification</dt>
                        <dd>{archiveLabel(item.archive_verification)}</dd>
                        <dt>Validated</dt>
                        <dd>{measuredDate(item.validated_at)}</dd>
                      </dl>
                    </details>
                  )}
                </div>
              );
            })}
            <div className="engine-row">
              <div>
                <h3>Official stable release</h3>
                <p className="engine-subline">
                  Download from the official Stockfish repository.
                </p>
              </div>
              <Button
                disabled={busy || latest.loading || !data.host.supported}
                onClick={() => lookupRelease("release")}
              >
                Find official release
              </Button>
            </div>
            <form
              className="engine-stack"
              onSubmit={(event) => {
                event.preventDefault();
                if (!busy && path.trim().startsWith("/"))
                  selectExecutable(path.trim());
              }}
            >
              <label className="engine-field">
                Trusted existing executable
                <input
                  value={path}
                  onChange={(event) => setPath(event.target.value)}
                  placeholder="/usr/games/stockfish"
                  required
                  maxLength={4096}
                  pattern="/.*"
                  aria-describedby={`${managementId}-trust`}
                />
              </label>
              <small id={`${managementId}-trust`}>
                Enter an absolute path. Only select executables you trust.
              </small>
              <div>
                <Button
                  type="submit"
                  disabled={
                    busy || !data.host.supported || !path.trim().startsWith("/")
                  }
                >
                  Select executable
                </Button>
              </div>
            </form>
          </section>
          <details>
            <summary>Engine details</summary>
            <dl className="engine-kv">
              <dt>Executable</dt>
              <dd className="engine-code">
                {selected?.path ?? "Not selected"}
              </dd>
              <dt>Reported version</dt>
              <dd>{installation?.reported_version ?? "Unavailable"}</dd>
              <dt>Local executable SHA-256</dt>
              <dd className="engine-code">
                {installation?.sha256 ?? "Unavailable"}
              </dd>
              <dt>Archive verification</dt>
              <dd>
                {installation
                  ? archiveLabel(installation.archive_verification)
                  : "Unavailable"}
              </dd>
              {installation?.asset_sha256 && (
                <>
                  <dt>Publisher archive SHA-256</dt>
                  <dd className="engine-code">{installation.asset_sha256}</dd>
                </>
              )}
              <dt>UCI lifecycle</dt>
              <dd>{lifecycle ?? "Unavailable"}</dd>
            </dl>
          </details>
        </>
      )}
    </Card>
  );
}
