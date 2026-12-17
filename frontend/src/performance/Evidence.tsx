import {
  useEffect,
  useRef,
  useState,
  type MouseEvent,
  type ReactNode,
} from "react";
import { Button } from "../ui/components";
import { RequestError, message } from "../game-sources/api";
import {
  readEvidence,
  type Counts,
  type Game,
  type GameEvidence,
  type Report,
  type WindowReport,
} from "./api";
import { metric, number, readable, type Measure } from "./presentation";

export type OpenGame = (
  event: MouseEvent<HTMLAnchorElement>,
  href: string,
) => void;

export function CountList({ counts }: { counts: Counts }) {
  const entries = Object.entries(counts).filter(([, count]) => count > 0);
  return entries.length ? (
    <dl className="performance-counts">
      {entries.map(([key, count]) => (
        <div key={key}>
          <dt>{readable(key)}</dt>
          <dd>{number(count)}</dd>
        </div>
      ))}
    </dl>
  ) : (
    <p className="field-note">No counts recorded.</p>
  );
}

export function ReportDialog({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    dialog?.showModal();
    return () => dialog?.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className="performance-dialog"
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
    >
      <div className="performance-spread">
        <h2>{title}</h2>
        <Button onClick={close}>Close</Button>
      </div>
      {children}
    </dialog>
  );
}

function relevantGame(game: Game, window: WindowReport, key: string) {
  if (key === "population") return true;
  if (key.startsWith("time:") || key.startsWith("clock_"))
    return Boolean(game.time_coverage);
  if (key === "snapshot_change")
    return Object.values(game.phase_opening.checkpoints).every(
      (point) => point.status === "eligible",
    );
  if (key.startsWith("snapshot_"))
    return game.phase_opening.checkpoints[key.slice(9)]?.status === "eligible";
  if (key.startsWith("first_error_")) {
    const status = game.phase_opening.first_error.status;
    return (
      status === "event" ||
      (key === "first_error_rate" && status === "no_event")
    );
  }
  if (key.startsWith("phase:") || key.startsWith("material:"))
    return Boolean(game.run_id);
  return Boolean(game.contributions[key]?.[1] || game.unknown_outcomes[key]);
}

export function Evidence({
  report,
  window,
  measure,
  prior,
  openGame,
  reload,
}: {
  report: Report;
  window: WindowReport;
  measure: Measure;
  prior: boolean;
  openGame: OpenGame;
  reload: () => void;
}) {
  const [includeExcluded, setIncludeExcluded] = useState(false);
  const [game, setGame] = useState<Game | null>(null);
  const [page, setPage] = useState(0);
  const key = measure.key;
  const ratings = new Map(
    window.rating.observations.map((entry) => [entry.game_id, entry]),
  );
  const games = window.games.filter(
    (game) =>
      includeExcluded ||
      (key === "rating"
        ? ratings.has(game.id)
        : relevantGame(game, window, key)),
  );
  const size = 10;
  return (
    <>
      <p>{measure.description}</p>
      <p className="field-note">
        {prior ? "Prior window" : "Current window"} ·{" "}
        {number(window.population)} games in cohort
      </p>
      <details>
        <summary>Window coverage</summary>
        <CountList counts={window.coverage} />
      </details>
      <label className="performance-check">
        <input
          type="checkbox"
          checked={includeExcluded}
          onChange={(event) => {
            setIncludeExcluded(event.target.checked);
            setPage(0);
            setGame(null);
          }}
        />{" "}
        Include all games in the selected window
      </label>
      {!games.length && <p>No matching evidence in this window.</p>}
      <ul className="performance-evidence-list">
        {games.slice(page * size, (page + 1) * size).map((entry) => (
          <li key={entry.id} className="performance-spread">
            <span>
              {entry.date ?? "Undated"} · {readable(entry.color)} ·{" "}
              {entry.result ?? "Unknown result"} · {entry.id.slice(0, 8)}
              {key === "rating" &&
                ratings.has(entry.id) &&
                ` · rating ${ratings.get(entry.id)?.rating}`}
            </span>
            <Button
              aria-pressed={game?.id === entry.id}
              onClick={() => setGame(entry)}
            >
              Inspect game{" "}
              <span className="sr-only">{entry.id.slice(0, 8)}</span>
            </Button>
          </li>
        ))}
      </ul>
      {games.length > size && (
        <div className="performance-row">
          <Button
            disabled={page === 0}
            onClick={() => {
              setPage(page - 1);
              setGame(null);
            }}
          >
            Previous games
          </Button>
          <span>
            Page {page + 1} of {Math.ceil(games.length / size)}
          </span>
          <Button
            disabled={(page + 1) * size >= games.length}
            onClick={() => {
              setPage(page + 1);
              setGame(null);
            }}
          >
            Next games
          </Button>
        </div>
      )}
      {game && report.manifest_id && (
        <EvidenceGame
          key={game.id}
          game={game}
          manifest={report.manifest_id}
          window={window}
          measure={measure}
          openGame={openGame}
          reload={reload}
        />
      )}
    </>
  );
}

function EvidenceGame({
  game,
  manifest,
  window,
  measure,
  openGame,
  reload,
}: {
  game: Game;
  manifest: string;
  window: WindowReport;
  measure: Measure;
  openGame: OpenGame;
  reload: () => void;
}) {
  const [result, setResult] = useState<GameEvidence | Error | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    void readEvidence(manifest, game.id, controller.signal).then(
      (value) => {
        if (!controller.signal.aborted) setResult(value);
      },
      (error: Error) => {
        if (!controller.signal.aborted) setResult(error);
      },
    );
    return () => controller.abort();
  }, [manifest, game.id, attempt]);

  if (!result) return <p role="status">Loading game evidence…</p>;
  if (result instanceof Error) {
    const expired =
      result instanceof RequestError && [404, 409].includes(result.status);
    return (
      <div>
        <p role="alert">
          {expired
            ? "This evidence reference is unavailable. Reload the report to use current evidence."
            : message(result)}
        </p>
        <Button
          onClick={
            expired
              ? reload
              : () => {
                  setResult(null);
                  setAttempt(attempt + 1);
                }
          }
        >
          {expired ? "Reload report" : "Retry evidence"}
        </Button>
      </div>
    );
  }
  const { evidence } = result;
  const { key } = measure;
  const link = (href: string, label: string) => (
    <a href={href} onClick={(event) => openGame(event, href)}>
      {label}
    </a>
  );
  const at = (ply: number) =>
    `${evidence.viewer_url}${game.run_id ? "&" : "?"}ply=${ply}`;
  const phase = key.startsWith("phase:") ? key.split(":")[1] : null;
  const [, kind, index] = key.split(":");
  const material = key.startsWith("material:")
    ? window.phase_analytics.endgame_material[kind]?.[Number(index)]?.material
    : null;
  const moves = evidence.moves
    .filter((move) => {
      if (phase) return move.phase_strata.includes(phase);
      if (material)
        return move.phase_strata.includes(
          `${kind}/${JSON.stringify(material)}`,
        );
      return (
        move.metrics.includes(key) ||
        move.metrics.includes(`${key}_unknown_outcome`) ||
        (["loss", "concentration", "preliminary_major"].includes(key) &&
          move.standard_exclusion != null)
      );
    })
    .sort((a, b) =>
      key === "concentration" ? (b.loss ?? -1) - (a.loss ?? -1) : a.ply - b.ply,
    );
  const clock =
    evidence.time_analytics?.records.filter((row) => {
      if (key === "clock_coverage" || key === "time:debit_seconds") return true;
      if (key === "clock_contrast")
        return (
          row.debit_ms != null &&
          row.standard_loss != null &&
          ["rapid", "intermediate"].includes(row.band) &&
          window.time_analytics.rapid_vs_intermediate.overall.loss.strata.some(
            (s) =>
              s.phase === row.phase &&
              s.before_state === row.position_state &&
              s.common,
          )
        );
      if (row.debit_ms == null) return false;
      if (key === "time:critical_debit_seconds")
        return row.critical_flags.length > 0;
      if (key.startsWith("time:debit_seconds/"))
        return row.phase === key.split("/")[1];
      if (["time:normal", "time:pressure"].includes(key))
        return ["normal", "pressure"].includes(row.pressure);
      return (
        ["time:rapid", "time:intermediate", "time:prolonged"].includes(key) &&
        ["rapid", "intermediate", "prolonged"].includes(row.band)
      );
    }) ?? [];
  const opening = evidence.phase_opening;
  const points =
    key === "snapshot_change"
      ? Object.entries(opening.checkpoints)
      : Object.entries(opening.checkpoints).filter(
          ([move]) => key === `snapshot_${move}`,
        );
  const episode = key.startsWith("converted")
    ? game.episodes.conversion
    : key.startsWith("recover")
      ? game.episodes.recovery
      : undefined;
  const contribution = game.contributions[key];
  const rating = window.rating.observations.find(
    (entry) => entry.game_id === game.id,
  );
  return (
    <section className="performance-game-evidence">
      <h3>Game evidence</h3>
      <p>{link(evidence.viewer_url, "Open game record")}</p>
      <p>
        Result {game.result ?? "unknown"} · Termination{" "}
        {game.termination ?? "unknown"}
      </p>
      {key === "rating" && rating && (
        <p>
          {rating.date} · Pregame rating {rating.rating}
        </p>
      )}
      {contribution && (
        <p>
          {number(contribution[1])} eligible units ·{" "}
          {key === "concentration"
            ? "Total eligible loss in this game"
            : "Numerator contribution"}{" "}
          {number(contribution[0])} (API units)
        </p>
      )}
      {game.unknown_outcomes[key] > 0 && (
        <p>
          {game.unknown_outcomes[key]} known opportunities with unknown outcomes
        </p>
      )}
      {game.analysis_exclusion && (
        <p>Analysis coverage · {readable(game.analysis_exclusion)}</p>
      )}
      {points.map(([move, point]) => (
        <p key={move}>
          After move {move} · {readable(point.status ?? "unknown")}{" "}
          {game.run_id &&
            point.status === "eligible" &&
            point.position_index != null &&
            link(at(point.position_index), "Review position")}
        </p>
      ))}
      {key.startsWith("first_error_") && (
        <p>
          First opening error ·{" "}
          {readable(opening.first_error.status ?? "unknown")}{" "}
          {opening.first_error.ply != null &&
            link(at(opening.first_error.ply), "Review decision")}
        </p>
      )}
      {episode && (
        <p>
          {readable(episode.outcome ?? episode.eligibility ?? "unknown")}{" "}
          {episode.first_ply != null &&
            link(at(episode.first_ply), "Review opportunity")}{" "}
          {episode.crossing_ply != null &&
            link(
              at(episode.crossing_ply),
              episode.earlier_gap
                ? "Earliest observed recovery"
                : "Review recovery",
            )}
        </p>
      )}
      {moves.length > 0 && (
        <ul className="performance-evidence-list">
          {moves.map((move) => (
            <li key={move.ply}>
              {link(move.viewer_url, `Ply ${move.ply}`)} ·{" "}
              {move.standard_exclusion
                ? readable(move.standard_exclusion)
                : `${number((move.loss ?? 0) / 20)} pp expected loss`}
              {key === "concentration" &&
                move.concentration_top &&
                " · In the highest-loss subset"}
              <details>
                <summary>Decision evidence</summary>
                <pre>{JSON.stringify(move, null, 2)}</pre>
              </details>
            </li>
          ))}
        </ul>
      )}
      {clock.length > 0 && (
        <ul className="performance-evidence-list">
          {clock.map((row) => (
            <li key={row.ply}>
              {link(row.viewer_url, `Ply ${row.ply}`)} ·{" "}
              {row.debit_ms == null
                ? row.exclusions.map(readable).join(", ")
                : `${number(row.debit_ms / 1000)} s · ${readable(row.band)}`}
              <details>
                <summary>Clock and decision evidence</summary>
                <pre>{JSON.stringify(row, null, 2)}</pre>
              </details>
            </li>
          ))}
        </ul>
      )}
      <details>
        <summary>Coverage and provenance</summary>
        <CountList counts={game.coverage} />
        <pre>
          {JSON.stringify(
            {
              game: game.id,
              source: game.source,
              run: game.run_id,
              manifest,
              provider_results: evidence.provider_results,
              provider_winner: evidence.provider_winner,
              opening:
                points.length || key.startsWith("first_error_")
                  ? opening
                  : undefined,
              episode,
              line_ranks: evidence.line_ranks,
              reuse: evidence.reuse,
              metric_denominator: metric(window, key)?.denominator,
            },
            null,
            2,
          )}
        </pre>
      </details>
    </section>
  );
}
