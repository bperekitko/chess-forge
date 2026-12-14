import { useEffect, useRef, useState, type MouseEventHandler } from "react";
import { useDocumentVisible } from "../engines/queries";
import { providerName, RequestError } from "../game-sources/api";
import { Button, Card } from "../ui/components";
import {
  applyCommand,
  PAGE_SIZE,
  readOverview,
  type Command,
  coverageLabels,
  gameHref,
  type RecentGame,
} from "./api";
import { EngineCard, readEngineOverview } from "./EngineCard";
import { estimate, JobRow, players } from "./JobRow";
import "./analysis.css";

const number = (value: number | undefined) => value?.toLocaleString() ?? "—";
const failure = (error: unknown) =>
  error instanceof RequestError && error.status === 503
    ? `Temporarily unavailable. ${error.message}`
    : error instanceof Error
      ? error.message
      : "The request failed.";

function RecentGames({
  games,
  canAnalyze,
  change,
  openSources,
  openGames,
  openGame,
}: {
  games: RecentGame[];
  canAnalyze: boolean;
  change: (command: Command) => void;
  openSources: () => void;
  openGames: MouseEventHandler<HTMLAnchorElement>;
  openGame: (
    event: Parameters<MouseEventHandler<HTMLAnchorElement>>[0],
    path: string,
  ) => void;
}) {
  return (
    <Card className="analysis-recent">
      <div className="analysis-row">
        <h2>Recent games</h2>
        <div className="analysis-actions">
          <Button onClick={openSources}>Game Sources</Button>
          <a className="button" href="/analysis/games" onClick={openGames}>
            View all games
          </a>
        </div>
      </div>
      {games.length === 0 ? (
        <p>
          No imported games. Import games from Game Sources to start analysis.
        </p>
      ) : (
        <div
          className="analysis-table"
          role="region"
          aria-label="Recent imported games"
          tabIndex={0}
        >
          <table>
            <thead>
              <tr>
                <th scope="col">Players / Date</th>
                <th scope="col">Rating</th>
                <th scope="col">Color</th>
                <th scope="col">Result</th>
                <th scope="col">Control</th>
                <th scope="col">Source</th>
                <th scope="col">Analysis</th>
                <th scope="col">Action</th>
              </tr>
            </thead>
            <tbody>
              {games.map((game) => (
                <tr key={game.id}>
                  <th scope="row">
                    <a
                      href={gameHref(game.id)}
                      onClick={(event) => openGame(event, gameHref(game.id))}
                    >
                      <strong>{players(game)}</strong>
                    </a>
                    <small>{game.played_on ?? "Date unavailable"}</small>
                  </th>
                  <td>
                    {number(
                      game.user_color === "white"
                        ? (game.white_rating ?? undefined)
                        : (game.black_rating ?? undefined),
                    )}
                  </td>
                  <td className="analysis-status">{game.user_color}</td>
                  <td>{game.result ?? "—"}</td>
                  <td>{game.time_control ?? "—"}</td>
                  <td>{providerName[game.provider]}</td>
                  <td>{coverageLabels[game.coverage]}</td>
                  <td>
                    {!game.has_job && game.coverage !== "eligible" && (
                      <Button
                        disabled={!canAnalyze}
                        aria-label={`Analyze ${players(game)}`}
                        onClick={() => change({ gameId: game.id })}
                      >
                        Analyze
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export function AnalysisOverview({
  openSettings,
  openGames,
  openGame,
}: {
  openGames: MouseEventHandler<HTMLAnchorElement>;
  openGame: (
    event: Parameters<MouseEventHandler<HTMLAnchorElement>>[0],
    path: string,
  ) => void;
  openSettings: (section: "engine" | "game-sources") => void;
}) {
  const visible = useDocumentVisible();
  const [pages, setPages] = useState([0]);
  const [activeOnly, setActiveOnly] = useState(false);
  const after = pages[pages.length - 1];
  const [snapshot, setSnapshot] = useState<{
    after: number;
    activeOnly: boolean;
    revision: number;
    data: Awaited<ReturnType<typeof readOverview>>;
  }>();
  const [engine, setEngine] =
    useState<Awaited<ReturnType<typeof readEngineOverview>>>();
  const [readError, setReadError] = useState<string>();
  const [engineError, setEngineError] = useState<string>();
  const [commandError, setCommandError] = useState<string>();
  const [confirmation, setConfirmation] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState(0);
  const mutation = useRef<AbortController | null>(null);
  const polling = useRef<AbortController | null>(null);

  useEffect(() => () => mutation.current?.abort(), []);
  useEffect(() => {
    if (!visible || busy) return;
    const controller = new AbortController();
    polling.current = controller;
    const { signal } = controller;
    let timer: ReturnType<typeof setTimeout>;
    let nextEngineRead = 0;
    async function refresh() {
      const checkEngine = Date.now() >= nextEngineRead;
      const [overview, engineOverview] = await Promise.allSettled([
        readOverview(after, activeOnly, signal),
        checkEngine ? readEngineOverview(signal) : undefined,
      ]);
      if (signal.aborted) return;
      if (overview.status === "fulfilled") {
        setSnapshot({ after, activeOnly, revision, data: overview.value });
        setReadError(undefined);
      } else {
        setReadError(failure(overview.reason));
      }
      if (engineOverview.status === "rejected") {
        setEngineError(failure(engineOverview.reason));
      } else if (engineOverview.value) {
        setEngine(engineOverview.value);
        setEngineError(undefined);
        nextEngineRead = Date.now() + 30_000;
      }
      const running =
        overview.status === "fulfilled" &&
        (overview.value[1].counts.running > 0 ||
          (!overview.value[1].paused && overview.value[1].counts.queued > 0));
      timer = setTimeout(() => void refresh(), running ? 4_000 : 12_000);
    }
    void refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [after, activeOnly, visible, busy, revision]);

  async function change(command: Command) {
    if (mutation.current) return;
    polling.current?.abort();
    const controller = new AbortController();
    mutation.current = controller;
    setBusy(true);
    setCommandError(undefined);
    setConfirmation(undefined);
    try {
      await applyCommand(command, controller.signal);
      if (!controller.signal.aborted) {
        setConfirmation("Queue updated.");
        if (
          "gameId" in command ||
          ("action" in command &&
            ["retry", "reanalyze"].includes(command.action))
        ) {
          setActiveOnly(true);
          setPages([0]);
        }
      }
    } catch (error) {
      if (!controller.signal.aborted) setCommandError(failure(error));
    } finally {
      if (!controller.signal.aborted) {
        mutation.current = null;
        setBusy(false);
        setRevision((value) => value + 1);
      }
    }
  }

  const [corpus, queue, jobs] = snapshot?.data ?? [];
  const pageReady =
    snapshot?.after === after && snapshot.activeOnly === activeOnly;
  const disabled =
    busy || snapshot?.revision !== revision || Boolean(readError);
  const active =
    queue && queue.counts.queued + queue.counts.running + queue.counts.paused;

  return (
    <div className="analysis-overview">
      {readError && (
        <div className="analysis-notice">
          <p role="alert">{readError}</p>
          <Button
            disabled={busy}
            onClick={() => setRevision((value) => value + 1)}
          >
            Retry loading analysis
          </Button>
        </div>
      )}
      {commandError && (
        <p className="analysis-notice" role="alert">
          {commandError}
        </p>
      )}
      <div role="status">{busy ? "Updating queue…" : confirmation}</div>
      {!snapshot && !readError && (
        <p role="status">Loading analysis overview…</p>
      )}
      <Card className="analysis-stats">
        <div>
          <h2>Imported games</h2>
          <strong>{number(corpus?.total)}</strong>
          {corpus && (
            <small>
              {Object.entries(corpus.providers)
                .map(
                  ([provider, count]) =>
                    `${providerName[provider as keyof typeof corpus.providers]} ${number(count)}`,
                )
                .join(" · ")}
            </small>
          )}
        </div>
        <div>
          <h2>Analyzed games</h2>
          <strong>{number(corpus?.eligible)}</strong>
          {corpus && (
            <small>
              {number(corpus.partial)} partial ·{" "}
              {number(corpus.without_analysis)} without analysis
            </small>
          )}
        </div>
        <div>
          <h2>Active queue</h2>
          <strong>{number(active)}</strong>
          {queue && (
            <small>
              {queue.paused
                ? "Queue paused"
                : `${queue.counts.running} running · ${queue.counts.queued} queued`}{" "}
              · {queue.counts.paused} individually paused
            </small>
          )}
        </div>
        <div>
          <h2>Excluded</h2>
          <strong>{number(corpus?.excluded)}</strong>
          <small>Excluded from diagnostics</small>
        </div>
      </Card>
      <div className="analysis-columns">
        <Card className="analysis-queue">
          <div className="analysis-row">
            <h2>Analysis queue</h2>
            {queue && (
              <Button
                disabled={disabled}
                onClick={() => void change({ paused: !queue.paused })}
              >
                {queue.paused ? "Resume queue" : "Pause queue"}
              </Button>
            )}
          </div>
          {queue && (
            <>
              <div className="analysis-estimate">
                <small>
                  Active time remaining · {estimate(queue.eta.active)}
                </small>
                <small>
                  Queue-relative ETA ·{" "}
                  {queue.paused
                    ? "Unavailable while paused"
                    : estimate(queue.eta.elapsed)}
                </small>
              </div>
              <div className="analysis-row analysis-filters">
                <label>
                  Show{" "}
                  <select
                    value={activeOnly ? "active" : "all"}
                    onChange={(event) => {
                      polling.current?.abort();
                      setPages([0]);
                      setActiveOnly(event.target.value === "active");
                    }}
                  >
                    <option value="all">All jobs</option>
                    <option value="active">Active jobs</option>
                  </select>
                </label>
                <small>{queue.counts.failed} failed</small>
              </div>
              {!pageReady && !readError && (
                <p role="status">Loading queue page…</p>
              )}
              {pageReady &&
                jobs &&
                (jobs.length > 0 ? (
                  <ul className="analysis-jobs">
                    {jobs.slice(0, PAGE_SIZE).map((job) => (
                      <JobRow
                        key={job.run.id}
                        job={job}
                        disabled={disabled}
                        change={(command) => void change(command)}
                      />
                    ))}
                  </ul>
                ) : (
                  <p>
                    {after > 0
                      ? "No jobs on this page."
                      : activeOnly
                        ? "No active jobs."
                        : "Queue is empty."}
                  </p>
                ))}
              {(pages.length > 1 ||
                (pageReady && jobs && jobs.length > PAGE_SIZE)) && (
                <nav className="analysis-actions" aria-label="Queue pages">
                  <Button
                    disabled={pages.length === 1 || busy}
                    onClick={() => {
                      polling.current?.abort();
                      setPages((current) => current.slice(0, -1));
                    }}
                  >
                    Previous
                  </Button>
                  <span>Page {pages.length}</span>
                  <Button
                    disabled={
                      disabled ||
                      !pageReady ||
                      !jobs ||
                      jobs.length <= PAGE_SIZE
                    }
                    onClick={() => {
                      polling.current?.abort();
                      if (jobs)
                        setPages([...pages, jobs[PAGE_SIZE - 1].sequence]);
                    }}
                  >
                    Next
                  </Button>
                </nav>
              )}
            </>
          )}
        </Card>
        <EngineCard
          data={engine}
          error={engineError}
          openSettings={() => openSettings("engine")}
        />
      </div>
      {corpus && (
        <RecentGames
          games={corpus.recent}
          canAnalyze={
            !disabled &&
            !engineError &&
            engine?.[0].selected?.status === "available"
          }
          change={(command) => void change(command)}
          openGames={openGames}
          openGame={openGame}
          openSources={() => openSettings("game-sources")}
        />
      )}
    </div>
  );
}
