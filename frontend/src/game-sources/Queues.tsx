import { useEffect, useRef, useState, type ReactNode } from "react";
import { Button } from "../ui/components";
import {
  type Provider,
  type Review,
  type Suppression,
  message,
  providers,
  providerName,
  request,
  RequestError,
  RESTORE_TIMEOUT_MS,
  sourcePath,
  uncertainWrite,
} from "./api";
import {
  Actions,
  candidateFacts,
  fields,
  gameFacts,
  gameTitle,
  Notice,
  SourceDialog,
  utc,
} from "./shared";

const PAGE_SIZE = 8;
const reasons: Record<Review["reason"], string> = {
  ambiguous: "Potential duplicate",
  metadata_conflict: "Metadata conflict",
  identity_conflict: "Identity conflict",
  provider_conflict: "Provider ID conflict",
};

function ProviderPage<T>({
  provider,
  kind,
  update,
  pendingCount,
  render,
}: {
  provider: Provider;
  kind: "reviews" | "suppressed";
  update: number;
  pendingCount?: number;
  render: (row: T) => ReactNode;
}) {
  const [offset, setOffset] = useState(0);
  const [attempt, setAttempt] = useState(0);
  const [page, setPage] = useState<{
    rows: T[];
    offset: number;
  }>();
  const [failure, setFailure] = useState<{
    text: string;
    offset: number;
    update: number;
    attempt: number;
    pendingCount?: number;
  }>();
  useEffect(() => {
    const abort = new AbortController();
    const path = sourcePath(
      provider,
      `/${kind}?offset=${offset}&limit=${PAGE_SIZE + 1}`,
    );
    void request<T[]>(path, { signal: abort.signal }).then(
      (rows) => {
        if (abort.signal.aborted) return;
        if (!rows.length && offset) setOffset(Math.max(0, offset - PAGE_SIZE));
        else setPage({ rows, offset });
        setFailure(undefined);
      },
      (failure) => {
        if (!abort.signal.aborted)
          setFailure({
            text: message(failure),
            offset,
            update,
            attempt,
            pendingCount,
          });
      },
    );
    return () => abort.abort();
  }, [provider, kind, offset, update, attempt, pendingCount]);

  const error =
    failure?.offset === offset &&
    failure.update === update &&
    failure.attempt === attempt &&
    failure.pendingCount === pendingCount
      ? failure.text
      : undefined;
  // Keep the previous rows mounted while refreshing this page so open evidence
  // and selected candidates follow the stable review IDs.
  const rows = page?.offset === offset ? page.rows : undefined;
  const name = providerName[provider];
  return (
    <section className="source-stack">
      <h3>{name}</h3>
      {error && (
        <div>
          <Notice error>{error}</Notice>
          <Button onClick={() => setAttempt((value) => value + 1)}>
            Retry {name}
          </Button>
        </div>
      )}
      {!rows ? (
        !error && <p role="status">Loading {name}…</p>
      ) : rows.length ? (
        rows.slice(0, PAGE_SIZE).map(render)
      ) : (
        <Notice>
          {kind === "reviews" ? "No pending reviews." : "No suppressed games."}
        </Notice>
      )}
      {((rows && rows.length > PAGE_SIZE) || offset > 0) && (
        <nav className="source-row" aria-label={`${name} pages`}>
          <Button
            disabled={!offset}
            onClick={() => setOffset((value) => value - PAGE_SIZE)}
          >
            Previous
          </Button>
          <small>Page {offset / PAGE_SIZE + 1}</small>
          <Button
            disabled={!rows || rows.length <= PAGE_SIZE}
            onClick={() => setOffset((value) => value + PAGE_SIZE)}
          >
            Next
          </Button>
        </nav>
      )}
    </section>
  );
}

function ReviewEvidence({
  provider,
  row,
  busy,
  update,
  onResolve,
  onStale,
}: {
  provider: Provider;
  row: Review;
  busy: boolean;
  update: number;
  onResolve: (
    id: string,
    action: "link" | "keep_separate" | "skip",
    target?: string,
  ) => void;
  onStale: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [detail, setDetail] = useState<Review>();
  const [error, setError] = useState("");
  const [candidate, setCandidate] = useState("");
  useEffect(() => {
    if (!open) return;
    const abort = new AbortController();
    void request<Review>(sourcePath(provider, `/reviews/${row.id}`), {
      signal: abort.signal,
    }).then(
      (value) => {
        if (!abort.signal.aborted) {
          setDetail(value);
          setError("");
        }
      },
      (failure) => {
        if (!abort.signal.aborted) setError(message(failure));
      },
    );
    return () => abort.abort();
  }, [provider, row.id, open, attempt, update]);

  const selected = detail?.candidates.find(
    (entry) => entry.game_id === candidate,
  );
  return (
    <article className="source-queue-item source-stack">
      <div className="source-row source-spread">
        <strong>{gameTitle(row)}</strong>
        <span className="source-pill">{providerName[provider]}</span>
      </div>
      <Notice>
        {gameFacts(row)} · {reasons[row.reason]}
      </Notice>
      <small>Provider game ID {row.external_id}</small>
      {row.note && <Notice>{row.note}</Notice>}
      <details
        onToggle={(event) => {
          setOpen(event.currentTarget.open);
          if (!event.currentTarget.open) {
            setDetail(undefined);
            setCandidate("");
          }
        }}
      >
        <summary>Inspect source evidence</summary>
        {error ? (
          <div>
            <Notice error>{error}</Notice>
            <Button
              onClick={() => {
                setError("");
                setAttempt((n) => n + 1);
              }}
            >
              Retry evidence
            </Button>
            <Button onClick={onStale}>Refresh reviews</Button>
          </div>
        ) : !detail ? (
          <p role="status">Loading evidence…</p>
        ) : (
          <div className="source-stack">
            <div>
              <h4>Original PGN</h4>
              {detail.original_pgn ? (
                <pre>{detail.original_pgn}</pre>
              ) : (
                <Notice>PGN unavailable.</Notice>
              )}
            </div>
            {detail.provider_metadata && (
              <details>
                <summary>Provider metadata</summary>
                <pre>{JSON.stringify(detail.provider_metadata, null, 2)}</pre>
              </details>
            )}
            {detail.candidates.length > 0 && (
              <div>
                <h4>Candidate games</h4>
                <fieldset disabled={busy} className="source-stack">
                  <legend className="sr-only">
                    Select a candidate game for {row.external_id}
                  </legend>
                  {detail.candidates.map((entry, index) => (
                    <div className="source-candidate" key={entry.game_id}>
                      <label className="source-check">
                        <input
                          type="radio"
                          name={`candidate-${provider}-${row.id}`}
                          checked={candidate === entry.game_id}
                          disabled={
                            detail.can_keep_separate !== true || !entry.can_link
                          }
                          onChange={() => setCandidate(entry.game_id)}
                        />
                        <strong>
                          Candidate {index + 1} · {gameTitle(entry)}
                        </strong>
                      </label>
                      <p>
                        {candidateFacts(entry)} ·{" "}
                        {providerName[entry.primary_provider]}
                      </p>
                      <small>Game ID {entry.game_id}</small>
                      {entry.verified_url && <p>Verified provider URL</p>}
                      {entry.blockers.length > 0 && (
                        <p className="source-error">
                          Link blocked by {fields(entry.blockers)}.
                        </p>
                      )}
                      {!entry.can_link && entry.blockers.length === 0 && (
                        <p>Another candidate has the verified provider URL.</p>
                      )}
                      {entry.metadata_conflicts.length > 0 && (
                        <p>
                          Metadata differs in {fields(entry.metadata_conflicts)}
                          . Linking preserves saved values.
                        </p>
                      )}
                    </div>
                  ))}
                </fieldset>
              </div>
            )}
            {detail.can_keep_separate !== true && (
              <Notice>Only Skip is available for this observation.</Notice>
            )}
          </div>
        )}
      </details>
      <div className="source-row">
        <Button
          variant="primary"
          disabled={
            busy || !open || !detail?.can_keep_separate || !selected?.can_link
          }
          onClick={() => onResolve(row.id, "link", candidate)}
        >
          Link to selected game
        </Button>
        <Button
          disabled={busy || !open || !detail?.can_keep_separate}
          onClick={() => onResolve(row.id, "keep_separate")}
        >
          Keep separate
        </Button>
        <Button
          className="source-quiet"
          disabled={busy}
          onClick={() => onResolve(row.id, "skip")}
        >
          Skip
        </Button>
      </div>
    </article>
  );
}

export function ReviewsDialog({
  onClose,
  refresh,
  pendingCounts,
}: {
  onClose: () => void;
  refresh: () => void;
  pendingCounts: Record<Provider, number | undefined>;
}) {
  const [updates, setUpdates] = useState<Record<Provider, number>>({
    "chess-com": 0,
    lichess: 0,
  });
  const [pending, setPending] = useState<Provider>();
  const guard = useRef(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  function reload(provider: Provider) {
    setUpdates((values) => ({ ...values, [provider]: values[provider] + 1 }));
    refresh();
  }
  async function resolve(
    provider: Provider,
    id: string,
    action: "link" | "keep_separate" | "skip",
    target?: string,
  ) {
    if (guard.current) return;
    guard.current = true;
    setPending(provider);
    setError("");
    setNotice("");
    try {
      await request(sourcePath(provider, `/reviews/${id}`), {
        method: "POST",
        body: { action, ...(target ? { target_game_id: target } : {}) },
      });
      setNotice(
        action === "link"
          ? "Source linked."
          : action === "skip"
            ? "Review skipped."
            : "Game saved separately.",
      );
      reload(provider);
    } catch (failure) {
      const uncertain = uncertainWrite(failure);
      setError(
        message(failure) +
          (uncertain ? " Check the refreshed queue before retrying." : ""),
      );
      if (
        uncertain ||
        (failure instanceof RequestError &&
          (failure.status === 404 || failure.status === 409))
      )
        reload(provider);
    } finally {
      guard.current = false;
      setPending(undefined);
    }
  }
  return (
    <SourceDialog title="Import reviews" onClose={onClose} blocked={!!pending}>
      <Notice>
        Review both providers’ source evidence before linking games.
      </Notice>
      {error && <Notice error>{error}</Notice>}
      <p role="status">
        {pending ? `Saving ${providerName[pending]} review…` : notice}
      </p>
      {providers.map((provider) => (
        <ProviderPage<Review>
          key={provider}
          provider={provider}
          kind="reviews"
          update={updates[provider]}
          pendingCount={pendingCounts[provider]}
          render={(row) => (
            <ReviewEvidence
              key={row.id}
              provider={provider}
              row={row}
              busy={!!pending}
              update={updates[provider]}
              onStale={() => reload(provider)}
              onResolve={(id, action, target) =>
                void resolve(provider, id, action, target)
              }
            />
          )}
        />
      ))}
      <Actions>
        <Button onClick={onClose} disabled={!!pending}>
          Done
        </Button>
      </Actions>
    </SourceDialog>
  );
}

const restoreMessages = {
  imported: "Game imported again.",
  linked: "Source linked to an existing game.",
  review: "Pending review. Resolve the review to finish saving the game.",
};

export function DeletedDialog({
  onClose,
  refresh,
}: {
  onClose: () => void;
  refresh: () => void;
}) {
  const [selected, setSelected] = useState<{
    provider: Provider;
    row: Suppression;
  }>();
  const [updates, setUpdates] = useState<Record<Provider, number>>({
    "chess-com": 0,
    lichess: 0,
  });
  const [busy, setBusy] = useState(false);
  const guard = useRef(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [uncertain, setUncertain] = useState(false);

  function reload(provider: Provider) {
    setUpdates((values) => ({ ...values, [provider]: values[provider] + 1 }));
    refresh();
  }

  async function restore() {
    if (!selected || guard.current || uncertain) return;
    const { provider, row } = selected;
    guard.current = true;
    setBusy(true);
    setError("");
    try {
      const result = await request<{ outcome: keyof typeof restoreMessages }>(
        sourcePath(
          provider,
          `/suppressed/${encodeURIComponent(row.external_id)}/restore`,
        ),
        { method: "POST", timeoutMs: RESTORE_TIMEOUT_MS },
      );
      setNotice(restoreMessages[result.outcome]);
      setSelected(undefined);
      reload(provider);
    } catch (failure) {
      const needsCheck = uncertainWrite(failure);
      setUncertain(needsCheck);
      if (needsCheck) reload(provider);
      const retry =
        failure instanceof RequestError && failure.retryAt != null
          ? ` Retry after ${utc(failure.retryAt)}.`
          : needsCheck
            ? " The result is unknown. Check the deleted games list before trying again."
            : " Check the source and try again.";
      setError(message(failure) + retry);
    } finally {
      guard.current = false;
      setBusy(false);
    }
  }

  return (
    <SourceDialog
      title={selected ? "Restore game?" : "Deleted games"}
      onClose={onClose}
      blocked={busy}
    >
      {error && <Notice error>{error}</Notice>}
      <p role="status">{busy ? "Requesting original game…" : notice}</p>
      <div hidden={!!selected}>
        <Notice>
          These provider IDs are suppressed during regular synchronization.
          Restore one explicitly to request it again.
        </Notice>
        {providers.map((provider) => (
          <ProviderPage<Suppression>
            key={provider}
            provider={provider}
            kind="suppressed"
            update={updates[provider]}
            render={(row) => (
              <article
                key={row.external_id}
                className="source-queue-item source-row source-spread"
              >
                <div>
                  <strong>{row.external_id}</strong>
                  <p className="source-muted">
                    {providerName[provider]} · Deleted {utc(row.deleted_at)}
                    {row.username && ` · ${row.username}`}
                    {row.month && ` · Archive ${row.month}`}
                    {row.player_id &&
                      row.player_id !== row.username &&
                      ` · Player ID ${row.player_id}`}
                  </p>
                </div>
                <Button
                  aria-label={`Restore ${row.external_id}`}
                  onClick={() => {
                    setSelected({ provider, row });
                    setNotice("");
                    setError("");
                    setUncertain(false);
                  }}
                >
                  Restore
                </Button>
              </article>
            )}
          />
        ))}
        <Actions>
          <Button onClick={onClose}>Done</Button>
        </Actions>
      </div>
      {selected && (
        <>
          <p>
            Explicitly re-import <strong>{selected.row.external_id}</strong>{" "}
            from {providerName[selected.provider]}?
          </p>
          <Notice>If retrieval fails, suppression remains.</Notice>
          <Actions>
            <Button
              onClick={() => {
                setSelected(undefined);
                setError("");
              }}
              disabled={busy}
            >
              Cancel
            </Button>
            {uncertain ? (
              <Button variant="primary" onClick={() => setSelected(undefined)}>
                Check deleted games
              </Button>
            ) : (
              <Button
                variant="primary"
                onClick={() => void restore()}
                disabled={busy}
              >
                Confirm restore
              </Button>
            )}
          </Actions>
        </>
      )}
    </SourceDialog>
  );
}
