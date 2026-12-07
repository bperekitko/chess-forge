import { useEffect, useRef, useState } from "react";
import { Button, Card, StatusIndicator } from "../ui/components";
import { Icon } from "../ui/Icon";
import "./backup.css";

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

const localTimestamp = new Intl.DateTimeFormat("en-GB", {
  dateStyle: "medium",
  timeStyle: "short",
});

function timestamp(value: string) {
  return localTimestamp.format(new Date(value));
}

function BackupDate({ value }: { value: string }) {
  return <time dateTime={value}>{timestamp(value)}</time>;
}

function failureMessage(failure: unknown) {
  return failure instanceof Error
    ? failure.message
    : "The backup operation failed.";
}

type FeedbackArea =
  "load" | "status" | "location" | "policy" | "archives" | "restore";
type Feedback = {
  area: FeedbackArea;
  tone: "error" | "success";
  message: string;
};

export function BackupRecovery() {
  const [status, setStatus] = useState<Status>();
  const [location, setLocation] = useState("");
  const [policy, setPolicy] = useState<Policy>();
  const [editingLocation, setEditingLocation] = useState(false);
  const [preview, setPreview] = useState<Preview>();
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState<Feedback>();
  const [attempt, setAttempt] = useState(0);
  const processing = useRef(false);
  const operationVersion = useRef(0);
  const fileInput = useRef<HTMLInputElement>(null);
  const externalRestore = useRef<HTMLButtonElement>(null);
  const restoreTrigger = useRef<HTMLButtonElement>(null);
  const confirmation = useRef<HTMLHeadingElement>(null);
  const locationTrigger = useRef<HTMLButtonElement>(null);
  const locationInput = useRef<HTMLInputElement>(null);
  const feedbackError = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    const controller = new AbortController();
    void request("", { signal: controller.signal })
      .then(async (response) => {
        const result = (await response.json()) as Status;
        if (controller.signal.aborted) return;
        setStatus(result);
        setLocation(result.location);
        setPolicy(result.policy);
      })
      .catch((failure: unknown) => {
        if (!controller.signal.aborted)
          setFeedback({
            area: "load",
            tone: "error",
            message: failureMessage(failure),
          });
      });
    const timer = window.setInterval(() => {
      if (processing.current) return;
      const version = operationVersion.current;
      void request("", { signal: controller.signal })
        .then(async (response) => {
          const current = (await response.json()) as Status;
          if (
            !controller.signal.aborted &&
            version === operationVersion.current
          )
            setStatus(current);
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

  useEffect(() => {
    if (editingLocation) locationInput.current?.focus();
  }, [editingLocation]);

  useEffect(() => {
    if (busy || !feedback) return;
    if (feedback.area === "location" && feedback.tone === "success") {
      locationTrigger.current?.focus();
    } else if (feedback.tone === "error") {
      (feedback.area === "location"
        ? locationInput.current
        : feedbackError.current
      )?.focus();
    }
  }, [busy, feedback]);

  async function run(area: FeedbackArea, action: () => Promise<void>) {
    if (processing.current) return;
    processing.current = true;
    operationVersion.current += 1;
    setBusy(true);
    setFeedback(undefined);
    try {
      await action();
    } catch (failure) {
      setFeedback({ area, tone: "error", message: failureMessage(failure) });
    } finally {
      processing.current = false;
      setBusy(false);
    }
  }

  async function showPreview(
    path: string,
    trigger: HTMLButtonElement | null,
    file?: File,
  ) {
    await run("archives", async () => {
      restoreTrigger.current = trigger;
      setPreview(undefined);
      const response = await request(path, { method: "POST", body: file });
      setPreview((await response.json()) as Preview);
    });
  }

  function cancelRestore() {
    setPreview(undefined);
    if (feedback?.area === "restore") setFeedback(undefined);
    const trigger = restoreTrigger.current;
    (trigger?.isConnected ? trigger : externalRestore.current)?.focus();
  }

  async function savePreferences(area: "location" | "policy") {
    if (!status || !policy) return;
    await run(area, async () => {
      const result = (await (
        await request(
          "/settings",
          json("PUT", {
            location: area === "location" ? location : status.location,
            policy: area === "policy" ? policy : status.policy,
          }),
        )
      ).json()) as Status;
      setStatus(result);
      if (area === "location") {
        setLocation(result.location);
        setEditingLocation(false);
      } else {
        setPolicy(result.policy);
      }
      setFeedback({
        area,
        tone: "success",
        message:
          area === "location"
            ? "Backup location saved."
            : "Backup policy saved.",
      });
    });
  }

  function feedbackFor(area: FeedbackArea) {
    if (feedback?.area !== area) return null;
    return (
      <p
        id={`backup-feedback-${area}`}
        className="backup-feedback"
        data-tone={feedback.tone}
        ref={feedback.tone === "error" ? feedbackError : undefined}
        tabIndex={feedback.tone === "error" ? -1 : undefined}
        role={feedback.tone === "error" ? "alert" : "status"}
      >
        {feedback.message}
      </p>
    );
  }

  if (!status || !policy)
    return (
      <div className="settings-stack">
        {feedback?.area === "load" ? (
          <>
            {feedbackFor("load")}
            <div>
              <Button
                onClick={() => {
                  setFeedback(undefined);
                  setAttempt((value) => value + 1);
                }}
              >
                Retry loading backups
              </Button>
            </div>
          </>
        ) : (
          <p role="status">Loading backups…</p>
        )}
      </div>
    );

  const latest = status.latest_success;
  const statusErrors = Object.entries(status.errors);
  const locationInvalid =
    feedback?.area === "location" && feedback.tone === "error";

  return (
    <div className="settings-stack backup-sections">
      <Card className="settings-card backup-status">
        <div className="settings-toolbar">
          <h2 className="settings-heading">
            <Icon name="lock" /> Backup status
          </h2>
          <StatusIndicator
            tone={
              statusErrors.length ? "error" : latest ? "success" : "warning"
            }
          >
            {statusErrors.length
              ? "Backup needs attention"
              : latest
                ? "Backup created successfully"
                : "No successful backup recorded"}
          </StatusIndicator>
        </div>
        <dl className="backup-summary">
          <div>
            <dt>Latest successful backup</dt>
            <dd>
              <strong>
                {latest ? (
                  <BackupDate value={latest.created_at} />
                ) : (
                  "None recorded"
                )}
              </strong>
              {latest && (
                <span className="field-note">{backupTypes[latest.type]}</span>
              )}
            </dd>
          </div>
          <div>
            <dt>Backup location</dt>
            <dd>{status.location}</dd>
          </div>
          <div>
            <dt>Storage usage</dt>
            <dd>
              <strong>{size(status.used_bytes)}</strong>
              <span className="field-note">
                {status.free_bytes === null
                  ? "Free space unavailable"
                  : `${size(status.free_bytes)} free`}
              </span>
            </dd>
          </div>
        </dl>
        {statusErrors.length > 0 && (
          <ul className="backup-feedback backup-errors" data-tone="error">
            {statusErrors.map(([kind, message]) => (
              <li key={kind}>
                {backupTypes[kind] ?? kind}: {message}
              </li>
            ))}
          </ul>
        )}
        <div className="settings-actions">
          <Button
            variant="primary"
            disabled={busy}
            onClick={() =>
              void run("status", async () => {
                await request("", { method: "POST" });
                setStatus((await (await request("")).json()) as Status);
                setFeedback({
                  area: "status",
                  tone: "success",
                  message: "Backup created and verified.",
                });
              })
            }
          >
            Create Backup
          </Button>
          <Button
            ref={locationTrigger}
            disabled={busy}
            aria-expanded={editingLocation}
            aria-controls="backup-location-editor"
            onClick={() => {
              if (feedback?.area === "location") setFeedback(undefined);
              setEditingLocation((value) => !value);
            }}
          >
            Change Backup Location
          </Button>
          <Button
            disabled={busy}
            onClick={() =>
              void run("status", async () => {
                const url = URL.createObjectURL(
                  await (await request("/export")).blob(),
                );
                const link = document.createElement("a");
                link.href = url;
                link.download = "chessforge-data-v1.json";
                link.click();
                window.setTimeout(() => URL.revokeObjectURL(url), 1000);
                setFeedback({
                  area: "status",
                  tone: "success",
                  message: "Open-format JSON export downloaded.",
                });
              })
            }
          >
            Export All Data
          </Button>
        </div>
        {feedbackFor("status")}
        <form
          className="backup-location"
          id="backup-location-editor"
          hidden={!editingLocation}
          onSubmit={(event) => {
            event.preventDefault();
            void savePreferences("location");
          }}
        >
          <label className="backup-input">
            Backup folder
            <input
              ref={locationInput}
              value={location}
              onChange={(event) => {
                if (locationInvalid) setFeedback(undefined);
                setLocation(event.target.value);
              }}
              aria-invalid={locationInvalid || undefined}
              aria-describedby={
                locationInvalid
                  ? "backup-location-help backup-feedback-location"
                  : "backup-location-help"
              }
              required
              disabled={busy}
            />
          </label>
          <p className="field-note" id="backup-location-help">
            Enter the absolute path to an existing folder. Existing archives
            stay in their current location.
          </p>
          {locationInvalid && feedbackFor("location")}
          <div className="settings-actions">
            <Button type="submit" variant="primary" disabled={busy}>
              Save Backup Location
            </Button>
          </div>
        </form>
        {!editingLocation && feedbackFor("location")}
        <p className="field-note">
          ZIP archives can be restored. JSON exports contain readable data for
          use elsewhere.
        </p>
      </Card>

      {preview && (
        <Card className="settings-card backup-restore">
          <h2 ref={confirmation} tabIndex={-1} className="settings-heading">
            <Icon name="lock" /> Confirm restore
          </h2>
          <dl className="backup-restore-facts">
            <div>
              <dt>Backup date</dt>
              <dd>
                <BackupDate value={preview.manifest.created_at} />
              </dd>
            </div>
            <div>
              <dt>Backup type</dt>
              <dd>{backupTypes[preview.manifest.type]}</dd>
            </div>
            <div>
              <dt>Application version</dt>
              <dd>{preview.manifest.application_version}</dd>
            </div>
            <div>
              <dt>Schema revision</dt>
              <dd>{preview.manifest.schema_revision}</dd>
            </div>
          </dl>
          <p>
            Restoring replaces the current profile, library, plans and training
            history. ChessForge creates and verifies a Pre-Restore backup first.
          </p>
          <p className="field-note">
            Finish any unfinished training session before restoring. A valid
            preview expires after 15 minutes.
          </p>
          {feedbackFor("restore")}
          <div className="settings-actions">
            <Button
              variant="destructive"
              disabled={busy}
              onClick={() =>
                void run("restore", async () => {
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
            <Button disabled={busy} onClick={cancelRestore}>
              Cancel
            </Button>
          </div>
        </Card>
      )}

      <div className="backup-layout">
        <Card className="settings-card">
          <h2 className="settings-heading">
            <Icon name="clock" /> Automatic backups and retention
          </h2>
          <p className="field-note">
            Automatic backups run while ChessForge is open. Retention values are
            archive counts.
          </p>
          <form
            className="backup-policy-form"
            onSubmit={(event) => {
              event.preventDefault();
              void savePreferences("policy");
            }}
          >
            <fieldset disabled={busy} className="backup-policy">
              <legend className="sr-only">
                Backup frequency and retention
              </legend>
              <div className="backup-policy-head" aria-hidden="true">
                <span>Frequency / type</span>
                <span>Keep archives</span>
              </div>
              {retention.map(([key, label], index) => {
                const frequency = automatic[index];
                return (
                  <div className="backup-policy-row" key={key}>
                    {frequency ? (
                      <label className="backup-policy-toggle">
                        <input
                          type="checkbox"
                          checked={policy[frequency]}
                          onChange={(event) =>
                            setPolicy({
                              ...policy,
                              [frequency]: event.target.checked,
                            })
                          }
                        />
                        {label}
                      </label>
                    ) : (
                      <span>
                        {label}{" "}
                        <small className="field-note">· Mandatory</small>
                      </span>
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
            </fieldset>
            <p className="field-note">
              Pre-Update and Pre-Restore are mandatory when applicable. Manual
              backups are kept indefinitely.
            </p>
            {feedbackFor("policy")}
            <div className="settings-actions">
              <Button type="submit" variant="primary" disabled={busy}>
                Save Backup Policy
              </Button>
            </div>
          </form>
        </Card>

        <Card className="settings-card">
          <div className="settings-toolbar">
            <h2 className="settings-heading">
              <Icon name="book" /> Available backups
            </h2>
            <Button
              ref={externalRestore}
              disabled={busy}
              onClick={() => fileInput.current?.click()}
            >
              Restore Backup
            </Button>
          </div>
          <p className="field-note">
            Restore from a verified local archive or select an external ZIP.
          </p>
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
                void showPreview("/preview", externalRestore.current, file);
            }}
          />
          {feedbackFor("archives")}
          {status.backups.length ? (
            <ul
              className="backup-list"
              role="list"
              aria-label="Verified backup archives"
            >
              {status.backups.map(({ manifest, size_bytes }) => (
                <li key={manifest.id}>
                  <div>
                    <strong>
                      <BackupDate value={manifest.created_at} />
                    </strong>
                    <p className="field-note">
                      {backupTypes[manifest.type]} · {size(size_bytes)}
                    </p>
                  </div>
                  <Button
                    disabled={busy}
                    aria-label={`Restore ${backupTypes[manifest.type]} backup from ${timestamp(manifest.created_at)}`}
                    onClick={(event) =>
                      void showPreview(
                        `/${manifest.id}/preview`,
                        event.currentTarget,
                      )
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
      </div>
    </div>
  );
}
