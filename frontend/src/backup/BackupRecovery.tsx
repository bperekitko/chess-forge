import { useEffect, useRef, useState } from "react";
import { Button, Card, StatusIndicator } from "../ui/components";
import { Icon } from "../ui/Icon";

const automatic = ["daily", "weekly", "monthly"] as const;
const retention = [
  ["daily_keep", "Daily"],
  ["weekly_keep", "Weekly"],
  ["monthly_keep", "Monthly"],
  ["pre_update_keep", "Pre-Update"],
  ["pre_restore_keep", "Pre-Restore"],
] as const;
const backupTypes: Record<string, string> = {
  daily: "Daily",
  weekly: "Weekly",
  monthly: "Monthly",
  "pre-update": "Pre-Update",
  "pre-restore": "Pre-Restore",
  manual: "Manual",
};

type Policy = Record<(typeof automatic)[number], boolean> &
  Record<(typeof retention)[number][0], number>;
type Manifest = {
  id: string;
  type: string;
  created_at: string;
  application_version: string;
  schema_revision: string;
};
type Status = {
  location: string;
  used_bytes: number | null;
  free_bytes: number | null;
  latest_success: Manifest | null;
  policy: Policy;
  backups: { manifest: Manifest; size_bytes: number }[];
  errors: Record<string, string>;
};
type Preview = { token: string; manifest: Manifest };

async function request(path: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(`/api/backups${path}`, {
    cache: "no-store",
    ...init,
  });
  if (!response.ok) {
    const problem: { detail?: unknown } = await response
      .json()
      .catch(() => ({}));
    throw new Error(
      typeof problem.detail === "string"
        ? problem.detail
        : "The backup operation failed.",
    );
  }
  return response;
}

function json(method: string, data: object): RequestInit {
  return {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
}

function size(bytes: number | null) {
  if (bytes === null) return "Unavailable";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 ** 2) return `${(bytes / 1024).toFixed(1)} KiB`;
  if (bytes < 1024 ** 3) return `${(bytes / 1024 ** 2).toFixed(1)} MiB`;
  return `${(bytes / 1024 ** 3).toFixed(1)} GiB`;
}

function timestamp(value: string) {
  return new Date(value).toLocaleString();
}

function failureMessage(failure: unknown) {
  return failure instanceof Error
    ? failure.message
    : "The backup operation failed.";
}

export function BackupRecovery() {
  const [status, setStatus] = useState<Status>();
  const [location, setLocation] = useState("");
  const [policy, setPolicy] = useState<Policy>();
  const [editingLocation, setEditingLocation] = useState(false);
  const [preview, setPreview] = useState<Preview>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [attempt, setAttempt] = useState(0);
  const fileInput = useRef<HTMLInputElement>(null);
  const confirmation = useRef<HTMLHeadingElement>(null);

  function accept(result: Status) {
    setStatus(result);
    setLocation(result.location);
    setPolicy(result.policy);
  }

  useEffect(() => {
    const controller = new AbortController();
    void request("", { signal: controller.signal })
      .then(async (response) => {
        const result = (await response.json()) as Status;
        if (!controller.signal.aborted) accept(result);
      })
      .catch((failure: unknown) => {
        if (!controller.signal.aborted) setError(failureMessage(failure));
      });
    const timer = window.setInterval(() => {
      void request("", { signal: controller.signal })
        .then(async (response) => {
          const current = (await response.json()) as Status;
          if (!controller.signal.aborted) setStatus(current);
        })
        .catch(() => undefined);
    }, 30_000);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [attempt]);

  useEffect(() => {
    if (preview) confirmation.current?.focus();
  }, [preview]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
    } catch (failure) {
      setError(failureMessage(failure));
    } finally {
      setBusy(false);
    }
  }

  async function showPreview(response: Response) {
    setPreview((await response.json()) as Preview);
  }

  async function savePreferences() {
    await run(async () => {
      accept(
        (await (
          await request("/settings", json("PUT", { location, policy }))
        ).json()) as Status,
      );
      setEditingLocation(false);
      setNotice("Backup settings saved.");
    });
  }

  return (
    <div className="settings-sections backup-sections">
      {error && (
        <p role="alert" className="field-error">
          {error}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
      {!status || !policy ? (
        error ? (
          <Button
            onClick={() => {
              setError("");
              setAttempt((value) => value + 1);
            }}
          >
            Retry loading backups
          </Button>
        ) : (
          <p role="status">Loading backups…</p>
        )
      ) : (
        <>
          <Card>
            <h2 className="configuration-heading">
              <Icon name="perfect" />
              Backup status
            </h2>
            <StatusIndicator
              tone={
                Object.keys(status.errors).length
                  ? "error"
                  : status.latest_success
                    ? "success"
                    : "warning"
              }
            >
              {Object.keys(status.errors).length
                ? "Backup needs attention"
                : status.latest_success
                  ? "Backup created successfully"
                  : "No successful backup recorded"}
            </StatusIndicator>
            {Object.entries(status.errors).map(([kind, message]) => (
              <p className="field-error" key={kind}>
                {backupTypes[kind] ?? kind}: {message}
              </p>
            ))}
            <dl className="backup-summary">
              <div>
                <dt>Latest successful backup</dt>
                <dd>
                  {status.latest_success
                    ? `${timestamp(status.latest_success.created_at)} · ${backupTypes[status.latest_success.type]}`
                    : "None recorded"}
                </dd>
              </div>
              <div>
                <dt>Backup location</dt>
                <dd>{status.location}</dd>
              </div>
              <div>
                <dt>Storage usage</dt>
                <dd>
                  {size(status.used_bytes)} in archives ·{" "}
                  {size(status.free_bytes)} free
                </dd>
              </div>
            </dl>
            <div className="planner-actions">
              <Button
                className="button button-primary"
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    await request("", { method: "POST" });
                    setStatus((await (await request("")).json()) as Status);
                    setNotice("Backup created and verified.");
                  })
                }
              >
                Create Backup
              </Button>
              <Button
                disabled={busy}
                onClick={() => fileInput.current?.click()}
              >
                Restore Backup
              </Button>
              <Button
                disabled={busy}
                onClick={() => setEditingLocation((value) => !value)}
              >
                Change Backup Location
              </Button>
              <Button
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    const url = URL.createObjectURL(
                      await (await request("/export")).blob(),
                    );
                    const link = document.createElement("a");
                    link.href = url;
                    link.download = "chessforge-data-v1.json";
                    link.click();
                    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
                    setNotice("Open-format JSON export downloaded.");
                  })
                }
              >
                Export All Data
              </Button>
            </div>
            <input
              ref={fileInput}
              hidden
              type="file"
              accept=".zip,application/zip"
              aria-label="External backup ZIP"
              onChange={(event) => {
                const file = event.target.files?.[0];
                event.target.value = "";
                if (file)
                  void run(async () => {
                    setPreview(undefined);
                    await showPreview(
                      await request("/preview", { method: "POST", body: file }),
                    );
                  });
              }}
            />
            {editingLocation && (
              <form
                className="backup-location"
                onSubmit={(event) => {
                  event.preventDefault();
                  void savePreferences();
                }}
              >
                <label className="backup-input">
                  Backup folder
                  <input
                    value={location}
                    onChange={(event) => setLocation(event.target.value)}
                    required
                    disabled={busy}
                  />
                </label>
                <p className="field-note">
                  Enter the absolute path to an existing folder. Existing
                  archives stay in their current location.
                </p>
                <Button
                  type="submit"
                  className="button button-primary"
                  disabled={busy}
                >
                  Save Backup Location
                </Button>
              </form>
            )}
            <p className="field-note">
              ZIP archives can be restored. JSON exports contain readable data
              for use elsewhere.
            </p>
          </Card>

          {preview && (
            <Card>
              <h2
                ref={confirmation}
                tabIndex={-1}
                className="configuration-heading"
              >
                Confirm restore
              </h2>
              <p>
                {timestamp(preview.manifest.created_at)} ·{" "}
                {backupTypes[preview.manifest.type]}
              </p>
              <p className="field-note">
                ChessForge {preview.manifest.application_version} · schema{" "}
                {preview.manifest.schema_revision}
              </p>
              <p>
                Restoring replaces the current profile, library, plans and
                training history. ChessForge creates and verifies a Pre-Restore
                backup first.
              </p>
              <div className="planner-actions">
                <Button
                  className="button button-primary"
                  disabled={busy}
                  onClick={() =>
                    void run(async () => {
                      await request(
                        "/restore",
                        json("POST", { token: preview.token }),
                      );
                      window.location.reload();
                    })
                  }
                >
                  Confirm Restore
                </Button>
                <Button disabled={busy} onClick={() => setPreview(undefined)}>
                  Cancel
                </Button>
              </div>
            </Card>
          )}

          <Card>
            <h2 className="configuration-heading">
              <Icon name="clock" />
              Automatic backups and retention
            </h2>
            <form
              className="planner-stack"
              onSubmit={(event) => {
                event.preventDefault();
                void savePreferences();
              }}
            >
              <fieldset disabled={busy} className="backup-policy">
                <legend className="sr-only">
                  Backup frequency and retention
                </legend>
                {retention.map(([key, label], index) => {
                  const frequency = automatic[index];
                  return (
                    <div className="backup-policy-row" key={key}>
                      {frequency ? (
                        <label>
                          <input
                            type="checkbox"
                            checked={policy[frequency]}
                            onChange={(event) =>
                              setPolicy({
                                ...policy,
                                [frequency]: event.target.checked,
                              })
                            }
                          />{" "}
                          {label}
                        </label>
                      ) : (
                        <span>{label}</span>
                      )}
                      <label className="backup-input">
                        <span className="sr-only">{label} retention</span>
                        <input
                          type="number"
                          min={1}
                          max={3650}
                          required
                          value={Number.isNaN(policy[key]) ? "" : policy[key]}
                          onChange={(event) =>
                            setPolicy({
                              ...policy,
                              [key]: event.target.valueAsNumber,
                            })
                          }
                        />
                      </label>
                    </div>
                  );
                })}
                <p className="field-note">
                  Manual backups are kept indefinitely. Retention values are
                  archive counts.
                </p>
              </fieldset>
              <div>
                <Button
                  type="submit"
                  className="button button-primary"
                  disabled={busy}
                >
                  Save Backup Policy
                </Button>
              </div>
            </form>
          </Card>

          <Card>
            <h2 className="configuration-heading">
              <Icon name="library" />
              Available backups
            </h2>
            {status.backups.length ? (
              <ul className="backup-list">
                {status.backups.map(({ manifest, size_bytes }) => (
                  <li key={manifest.id}>
                    <div>
                      <strong>{timestamp(manifest.created_at)}</strong>
                      <p className="field-note">
                        {backupTypes[manifest.type]} · {size(size_bytes)}
                      </p>
                    </div>
                    <Button
                      disabled={busy}
                      aria-label={`Restore ${backupTypes[manifest.type]} backup from ${timestamp(manifest.created_at)}`}
                      onClick={() =>
                        void run(async () => {
                          setPreview(undefined);
                          await showPreview(
                            await request(`/${manifest.id}/preview`, {
                              method: "POST",
                            }),
                          );
                        })
                      }
                    >
                      Restore
                    </Button>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="field-note">
                No backup archives found in this folder.
              </p>
            )}
          </Card>
        </>
      )}
    </div>
  );
}
