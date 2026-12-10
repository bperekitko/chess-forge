import { Database, ListChecks, RotateCcw } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button, Card } from "../ui/components";
import {
  type Provider,
  type SourceStatus,
  type Summary,
  message,
  providers,
  providerName,
  request,
  sourcePath,
  summaryPath,
} from "./api";
import { PGNImport } from "./PGNImport";
import { ProviderCard } from "./ProviderCard";
import { DeletedDialog, ReviewsDialog } from "./Queues";
import { Notice } from "./shared";
import "./game-sources.css";

type Resource<T> = { data?: T; error?: string };
type Snapshot = {
  summary: Resource<Summary>;
  sources: Record<Provider, Resource<SourceStatus>>;
};
const empty: Snapshot = {
  summary: {},
  sources: { "chess-com": {}, lichess: {} },
};

function reading<T>(
  result: PromiseSettledResult<T>,
  previous: Resource<T>,
): Resource<T> {
  return result.status === "fulfilled"
    ? { data: result.value }
    : { data: previous.data, error: message(result.reason) };
}

function SourcesContent({
  snapshot,
  refresh,
}: {
  snapshot: Snapshot;
  refresh: () => void;
}) {
  const [dialog, setDialog] = useState<"reviews" | "suppressed">();
  const [notice, setNotice] = useState("");
  const summary = snapshot.summary.error ? undefined : snapshot.summary.data;
  const statuses = providers.map((provider) => snapshot.sources[provider]);
  const counts = statuses.every(({ data, error }) => data && !error)
    ? statuses.map(({ data }) => data!)
    : undefined;
  return (
    <div className="game-sources source-stack">
      <header>
        <h2>Game Sources</h2>
        <Notice>Import your games and manage synchronization.</Notice>
      </header>
      <Card className="source-card">
        <div className="source-row source-spread">
          <div>
            <h3>
              <Database aria-hidden="true" /> Local game database
            </h3>
            <Notice>Unique games stored on this device</Notice>
          </div>
          <strong className="source-total" aria-label="Unique games">
            {summary?.total.toLocaleString("en") ?? "—"}
          </strong>
        </div>
        <dl className="source-stats source-separated">
          {(["chess_com", "lichess", "pgn"] as const).map((provider) => (
            <div key={provider}>
              <dt>{providerName[provider]}</dt>
              <dd>
                {summary?.providers[provider].toLocaleString("en") ?? "—"}
              </dd>
            </div>
          ))}
        </dl>
        <small>
          Source counts can overlap when a game has multiple sources.
        </small>
        {snapshot.summary.error ? (
          <div>
            <Notice error>{snapshot.summary.error}</Notice>
            <Button onClick={refresh}>Retry database summary</Button>
          </div>
        ) : (
          !summary && <p role="status">Loading game database…</p>
        )}
      </Card>
      <div className="source-provider-grid">
        {providers.map((provider) => (
          <ProviderCard
            key={provider}
            provider={provider}
            status={snapshot.sources[provider].data}
            error={snapshot.sources[provider].error}
            refresh={refresh}
            announce={setNotice}
          />
        ))}
      </div>
      <PGNImport
        limits={snapshot.summary.data?.pgn_limits}
        onImported={refresh}
      />
      <Card className="source-card">
        <div className="source-row source-spread">
          <div className="source-grow">
            <h3>
              <ListChecks aria-hidden="true" /> Import reviews
            </h3>
            <Notice>
              Resolve potential duplicates and conflicting source data.
            </Notice>
          </div>
          {counts && (
            <span className="source-pill">
              {counts.reduce((sum, source) => sum + source.pending_reviews, 0)}{" "}
              pending
            </span>
          )}
          <Button onClick={() => setDialog("reviews")}>Review games</Button>
        </div>
        <div className="source-row source-spread source-separated">
          <div className="source-grow">
            <h3>
              <RotateCcw aria-hidden="true" /> Deleted games
            </h3>
            <Notice>Manage games excluded from online synchronization.</Notice>
          </div>
          {counts && (
            <span className="source-pill">
              {counts.reduce((sum, source) => sum + source.suppressed_games, 0)}{" "}
              suppressed
            </span>
          )}
          <Button onClick={() => setDialog("suppressed")}>
            View deleted games
          </Button>
        </div>
      </Card>
      <p className={notice ? "source-feedback" : "sr-only"} role="status">
        {notice}
      </p>
      {dialog === "reviews" && (
        <ReviewsDialog
          pendingCounts={{
            "chess-com": snapshot.sources["chess-com"].data?.pending_reviews,
            lichess: snapshot.sources.lichess.data?.pending_reviews,
          }}
          onClose={() => setDialog(undefined)}
          refresh={refresh}
        />
      )}
      {dialog === "suppressed" && (
        <DeletedDialog onClose={() => setDialog(undefined)} refresh={refresh} />
      )}
    </div>
  );
}

export function GameSources() {
  const [snapshot, setSnapshot] = useState(empty);
  const [update, setUpdate] = useState(0);
  const revision = useRef<string>(undefined);
  useEffect(() => {
    const abort = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      const [summary, chess, lichess] = await Promise.allSettled([
        request<Summary>(summaryPath, { signal: abort.signal }),
        request<SourceStatus>(sourcePath("chess-com"), {
          signal: abort.signal,
        }),
        request<SourceStatus>(sourcePath("lichess"), { signal: abort.signal }),
      ]);
      if (abort.signal.aborted) return;
      if (summary.status === "fulfilled") {
        const recovered =
          revision.current !== undefined &&
          revision.current !== summary.value.revision;
        revision.current = summary.value.revision;
        if (recovered) {
          // Responses read alongside the new revision may predate the restore.
          setSnapshot({ ...empty, summary: { data: summary.value } });
          timer = setTimeout(() => void load(), 0);
          return;
        }
      }
      setSnapshot((previous) => {
        return {
          summary: reading(summary, previous.summary),
          sources: {
            "chess-com": reading(chess, previous.sources["chess-com"]),
            lichess: reading(lichess, previous.sources.lichess),
          },
        };
      });
      const active = [chess, lichess].some(
        (item) =>
          item.status === "fulfilled" &&
          ["running", "retry", "interrupted"].includes(
            item.value.account?.state.status ?? "",
          ),
      );
      timer = setTimeout(() => void load(), active ? 1500 : 4000);
    }
    void load();
    return () => {
      abort.abort();
      clearTimeout(timer);
    };
  }, [update]);

  return (
    <SourcesContent
      key={snapshot.summary.data?.revision ?? "loading"}
      snapshot={snapshot}
      refresh={() => setUpdate((value) => value + 1)}
    />
  );
}
