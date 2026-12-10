import { Globe2 } from "lucide-react";
import { useRef, useState, type FormEvent } from "react";
import { Button, Card } from "../ui/components";
import {
  type Account,
  type Filters,
  type Provider,
  type SourceStatus,
  message,
  providerName,
  request,
  RequestError,
  sourcePath,
  uncertainWrite,
} from "./api";
import { Actions, Notice, SourceDialog, utc } from "./shared";

const states = {
  idle: "Ready",
  running: "Synchronizing",
  completed: "Up to date",
  interrupted: "Interrupted",
  retry: "Waiting to retry",
  failed: "Sync failed",
  reconfirmation_required: "Confirmation required",
};
const times: Record<string, string> = {
  bullet: "Bullet",
  blitz: "Blitz",
  rapid: "Rapid",
  daily: "Daily",
  ultraBullet: "UltraBullet",
  classical: "Classical",
  correspondence: "Correspondence",
};
const ratings = { rated: "Rated only", unrated: "Unrated only", any: "Any" };

function Details({ state }: { state: Account["state"] }) {
  const progress = state.progress;
  const counts = [
    ["Imported", progress.imported],
    ["Linked", progress.linked],
    ["Duplicates", progress.duplicate],
    ["Pending review", progress.review],
    ["Suppressed", progress.suppressed],
    ["Malformed", progress.malformed],
    ["Unsupported", progress.unsupported],
    ["Warnings", progress.warnings],
    ["Archives checked", progress.archives_checked],
    ["Records scanned", progress.scanned],
  ] as const;
  return (
    <details className="source-details">
      <summary>Synchronization details</summary>
      <dl className="source-pairs">
        <div>
          <dt>Started</dt>
          <dd>{utc(state.started_at)}</dd>
        </div>
        <div>
          <dt>Finished</dt>
          <dd>{utc(state.finished_at)}</dd>
        </div>
        {state.current_month && (
          <div>
            <dt>Current archive</dt>
            <dd>{state.current_month}</dd>
          </div>
        )}
        {state.cursor_ms != null && (
          <div>
            <dt>Recent checkpoint</dt>
            <dd>{utc(state.cursor_ms / 1000)}</dd>
          </div>
        )}
        {state.history_cursor_ms != null && (
          <div>
            <dt>Historical checkpoint</dt>
            <dd>{utc(state.history_cursor_ms / 1000)}</dd>
          </div>
        )}
        {state.failure_count > 0 && (
          <div>
            <dt>Failed attempts</dt>
            <dd>{state.failure_count}</dd>
          </div>
        )}
        {counts.map(
          ([label, count]) =>
            count !== undefined && (
              <div key={label}>
                <dt>{label}</dt>
                <dd>{count}</dd>
              </div>
            ),
        )}
      </dl>
      {(["errors", "record_warnings"] as const).map(
        (field) =>
          progress[field].length > 0 && (
            <div key={field}>
              <h4>
                {field === "errors" ? "Record errors" : "Record warnings"}
              </h4>
              <ul>
                {progress[field].map((record, index) => (
                  <li key={index}>
                    {record.month && `${record.month} · `}Record {record.record}
                    {record.external_id && ` · ${record.external_id}`}.{" "}
                    {record.reason}
                  </li>
                ))}
              </ul>
            </div>
          ),
      )}
    </details>
  );
}

function ProviderDialog({
  provider,
  kind,
  status,
  onClose,
  onSaved,
  refresh,
}: {
  provider: Provider;
  kind: "account" | "filters";
  status: SourceStatus;
  onClose: () => void;
  onSaved: (text: string) => void;
  refresh: () => void;
}) {
  const account = status.account;
  const name = providerName[provider];
  const [username, setUsername] = useState(
    account?.username ?? status.suggested_username ?? "",
  );
  const [filters, setFilters] = useState(account?.filters);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);
  function edit(update: Partial<Filters>) {
    setFilters((value) => value && { ...value, ...update });
  }
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (pending.current) return;
    if (
      kind === "account" &&
      !/^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$/.test(username.trim())
    ) {
      setError(
        "Enter a valid public username using letters, numbers, underscores, or hyphens.",
      );
      return;
    }
    if (
      kind === "filters" &&
      filters?.since &&
      filters.until &&
      filters.since > filters.until
    ) {
      setError("Start date must be on or before the end date.");
      return;
    }
    pending.current = true;
    setBusy(true);
    setError("");
    try {
      await request<Account>(sourcePath(provider, `/${kind}`), {
        method: "PUT",
        body:
          kind === "account"
            ? {
                username: username.trim(),
                confirmed: true,
                ...(filters ? { filters } : {}),
              }
            : filters,
      });
      onSaved(
        kind === "account"
          ? `${name} account confirmed.`
          : `${name} filters saved.`,
      );
    } catch (failure) {
      const retry =
        failure instanceof RequestError && failure.retryAt != null
          ? ` Retry after ${utc(failure.retryAt)}.`
          : uncertainWrite(failure)
            ? " The change may already have been saved. Check the provider card before retrying."
            : "";
      setError(message(failure) + retry);
      if (uncertainWrite(failure)) refresh();
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }
  const speeds =
    provider === "chess-com"
      ? ["bullet", "blitz", "rapid", "daily"]
      : [
          "ultraBullet",
          "bullet",
          "blitz",
          "rapid",
          "classical",
          "correspondence",
        ];
  return (
    <SourceDialog
      title={kind === "account" ? `${name} account` : `${name} import filters`}
      onClose={onClose}
      blocked={busy}
      compact
    >
      <form className="source-form" onSubmit={(event) => void submit(event)}>
        <fieldset disabled={busy}>
          {kind === "account" ? (
            <>
              <Notice>
                Confirm your public username. Previously imported games will
                remain on this device.
              </Notice>
              <label>
                Username
                <input
                  value={username}
                  required
                  maxLength={64}
                  autoComplete="off"
                  spellCheck={false}
                  onChange={(event) => setUsername(event.target.value)}
                />
              </label>
              {!account && status.suggested_username && (
                <Notice>Suggested from your ChessForge profile.</Notice>
              )}
            </>
          ) : (
            filters && (
              <>
                <div className="source-form-grid">
                  <label>
                    Initial game count
                    <input
                      type="number"
                      min={1}
                      max={5000}
                      required
                      value={filters.count || ""}
                      onChange={(event) =>
                        edit({ count: Number(event.target.value) })
                      }
                    />
                  </label>
                  <label>
                    Time control
                    <select
                      value={filters.time_class ?? ""}
                      onChange={(event) =>
                        edit({ time_class: event.target.value || null })
                      }
                    >
                      <option value="">Any</option>
                      {speeds.map((speed) => (
                        <option value={speed} key={speed}>
                          {times[speed]}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Rating filter
                    <select
                      value={filters.rating}
                      onChange={(event) =>
                        edit({
                          rating: event.target.value as Filters["rating"],
                        })
                      }
                    >
                      {Object.entries(ratings).map(([key, value]) => (
                        <option value={key} key={key}>
                          {value}
                        </option>
                      ))}
                    </select>
                  </label>
                  <div className="source-muted source-date-hint">
                    Date range includes both UTC dates.
                  </div>
                  <label>
                    From (UTC)
                    <input
                      type="date"
                      value={filters.since ?? ""}
                      onChange={(event) =>
                        edit({ since: event.target.value || null })
                      }
                    />
                  </label>
                  <label>
                    To (UTC)
                    <input
                      type="date"
                      value={filters.until ?? ""}
                      onChange={(event) =>
                        edit({ until: event.target.value || null })
                      }
                    />
                  </label>
                </div>
                <label className="source-check">
                  <input
                    type="checkbox"
                    checked={filters.startup}
                    onChange={(event) =>
                      edit({ startup: event.target.checked })
                    }
                  />{" "}
                  Synchronize on startup
                </label>
                <Notice>
                  Changing the historical selection starts a new selection.
                  Existing games stay on this device.
                </Notice>
              </>
            )
          )}
        </fieldset>
        {error && <Notice error>{error}</Notice>}
        <Actions>
          <Button disabled={busy} onClick={onClose}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" disabled={busy}>
            {busy
              ? "Saving…"
              : kind === "account"
                ? "Confirm account"
                : "Save filters"}
          </Button>
        </Actions>
      </form>
    </SourceDialog>
  );
}

export function ProviderCard({
  provider,
  status,
  error,
  refresh,
  announce,
}: {
  provider: Provider;
  status?: SourceStatus;
  error?: string;
  refresh: () => void;
  announce: (text: string) => void;
}) {
  const [dialog, setDialog] = useState<"account" | "filters">();
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const pending = useRef(false);
  const name = providerName[provider];
  const account = status?.account;
  const state = account?.state;

  async function sync() {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setActionError("");
    try {
      await request(sourcePath(provider, "/sync"), { method: "POST" });
      announce(`${name} synchronization started in the background.`);
    } catch (error) {
      setActionError(
        message(error) +
          (uncertainWrite(error)
            ? " Check whether synchronization started before retrying."
            : ""),
      );
    } finally {
      refresh();
      pending.current = false;
      setBusy(false);
    }
  }

  return (
    <Card className="source-card source-provider">
      <div className="source-row source-spread">
        <h3>
          <Globe2 aria-hidden="true" />
          {name}
        </h3>
        <span
          className="source-status"
          role="status"
          aria-label={`${name} synchronization status`}
          data-state={state?.status}
        >
          {error
            ? "Unavailable"
            : state
              ? states[state.status]
              : status
                ? "Not configured"
                : "Loading…"}
        </span>
      </div>
      {error ? (
        <div>
          <Notice error>{error}</Notice>
          <Button onClick={refresh}>Retry loading</Button>
        </div>
      ) : account && state ? (
        <>
          <div className="source-row source-spread">
            <strong>{account.username}</strong>
            <Button
              className="source-quiet"
              onClick={() => setDialog("account")}
            >
              Change account
            </Button>
          </div>
          <dl className="source-pairs source-separated">
            <div>
              <dt>Initial game count</dt>
              <dd>{account.filters.count}</dd>
            </div>
            <div>
              <dt>Time control</dt>
              <dd>
                {account.filters.time_class
                  ? times[account.filters.time_class]
                  : "Any"}
              </dd>
            </div>
            <div>
              <dt>Rating filter</dt>
              <dd>{ratings[account.filters.rating]}</dd>
            </div>
            <div>
              <dt>Date range (UTC)</dt>
              <dd>
                {account.filters.since || account.filters.until
                  ? `${account.filters.since ?? "Any"} – ${account.filters.until ?? "Any"}`
                  : "All time"}
              </dd>
            </div>
          </dl>
          <div className="source-row source-spread">
            <small>
              {account.filters.startup
                ? "Synchronize on startup"
                : "Startup synchronization is off"}
            </small>
            <Button
              className="source-quiet"
              onClick={() => setDialog("filters")}
            >
              Edit filters
            </Button>
          </div>
          <div className="source-separated source-stack">
            {(state.status === "running" || busy) && (
              <progress aria-label={`${name} synchronizing`} />
            )}
            {state.error && (
              <Notice error={state.status === "failed"}>{state.error}</Notice>
            )}
            {state.status === "retry" && (
              <Notice>Automatic retry after {utc(state.retry_at)}.</Notice>
            )}
            {state.status === "interrupted" && (
              <Notice>
                Resume synchronization to continue from saved progress.
              </Notice>
            )}
            {state.status === "reconfirmation_required" && (
              <Notice>
                Confirm your account again to resume synchronization.
              </Notice>
            )}
            <div className="source-row source-spread">
              <div>
                <small>Last successful sync</small>
                <p>{utc(state.succeeded_at, "Never")}</p>
              </div>
              <Button
                variant="primary"
                disabled={
                  busy || state.status === "running" || state.status === "retry"
                }
                onClick={() =>
                  state.status === "reconfirmation_required"
                    ? setDialog("account")
                    : void sync()
                }
              >
                {state.status === "reconfirmation_required"
                  ? "Confirm account"
                  : state.status === "failed"
                    ? "Retry sync"
                    : state.status === "interrupted"
                      ? "Resume sync"
                      : "Sync now"}
              </Button>
            </div>
            {actionError && <Notice error>{actionError}</Notice>}
            <Details state={state} />
          </div>
        </>
      ) : (
        status && (
          <>
            <Notice>
              Connect your public account to import games. No password or API
              token required.
            </Notice>
            <div>
              <Button variant="primary" onClick={() => setDialog("account")}>
                Connect account
              </Button>
            </div>
          </>
        )
      )}
      {dialog && status && (
        <ProviderDialog
          provider={provider}
          kind={dialog}
          status={status}
          refresh={refresh}
          onClose={() => setDialog(undefined)}
          onSaved={(text) => {
            setDialog(undefined);
            announce(text);
            refresh();
          }}
        />
      )}
    </Card>
  );
}
