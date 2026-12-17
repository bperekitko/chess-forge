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
  type Game,
  type GameEvidence,
  type GameRecord,
  type Report,
} from "./api";
import {
  comparisonStatus,
  metric,
  number,
  readable,
  sampleText,
  shownValue,
  valueText,
  type Measure,
} from "./presentation";

export type OpenGame = (
  event: MouseEvent<HTMLAnchorElement>,
  href: string,
) => void;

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

function gameTitle(game: GameRecord) {
  return `${game.white_name ?? "White"} vs ${game.black_name ?? "Black"}`;
}

function included(game: Game, key: string) {
  if (key === "concentration") return game.top_loss_rank != null;
  if (key === "analyzed") return game.run_id != null;
  if (key === "clock_coverage")
    return Boolean(game.time_coverage?.coverage.decisions);
  if (key === "clock_contrast") return Boolean(game.clock_contrast_decisions);
  return Boolean(game.contributions[key]?.[1]);
}

export function Evidence({
  report,
  measure,
  ratingCohort,
  openGame,
  reload,
}: {
  report: Report;
  measure: Measure;
  ratingCohort?: string;
  openGame: OpenGame;
  reload: () => void;
}) {
  const [prior, setPrior] = useState(false);
  const [page, setPage] = useState(0);
  const [game, setGame] = useState<Game | null>(null);
  const window = prior ? report.prior : report.current;
  const source = prior
    ? report.source_results?.prior
    : report.source_results?.current;
  if (!window || !source) return null;
  const key = measure.key;
  const rating = ratingCohort ? source.ratings[ratingCohort] : undefined;
  const ratingGames = new Map(
    rating?.observations.map((entry) => [entry.game_id, entry]),
  );
  const sourceGames = source.games.filter((game) =>
    ratingCohort
      ? ratingGames.has(game.id)
      : Boolean(game.contributions[key]?.[1]) &&
        (!measure.count || (game.contributions[key]?.[0] ?? 0) > 0),
  );
  const games = window.games.filter((game) => included(game, key));
  if (key === "concentration")
    games.sort(
      (a, b) => (a.top_loss_rank ?? Infinity) - (b.top_loss_rank ?? Infinity),
    );
  const rows = measure.source || ratingCohort ? sourceGames : games;
  const result = metric(window, source, measure);
  const current =
    report.current &&
    report.source_results?.current &&
    metric(report.current, report.source_results.current, measure);
  const baseline =
    report.prior &&
    report.source_results?.prior &&
    metric(report.prior, report.source_results.prior, measure);
  const comparison = current?.comparison;
  const unit = measure.unit === "%" ? "pp" : measure.unit;
  const size = 8;
  const link = (href: string, label: string) => (
    <a href={href} onClick={(event) => openGame(event, href)}>
      {label}
    </a>
  );

  return (
    <>
      <p>{measure.detail ?? measure.caption}</p>
      {!ratingCohort && (
        <p>
          <strong>{shownValue(measure, result)}</strong> ·{" "}
          {sampleText(measure, result)}
          {result && !result.supported && " · Insufficient evidence"}
        </p>
      )}
      {result?.unknown_outcomes ? (
        <p>
          {number(result.unknown_outcomes)} known opportunities with unknown
          outcomes.
        </p>
      ) : null}
      {result && (result.uncertainty || result.no_observed_variation) && (
        <p>
          {result.no_observed_variation || result.uncertainty?.degenerate
            ? "No observed variation"
            : `95% game interval · ${interval(result.uncertainty?.interval, measure.count ? "%" : measure.unit)}`}
        </p>
      )}
      {comparison && (
        <details>
          <summary>Adjacent-period comparison</summary>
          <p>
            Prior · {shownValue(measure, baseline ?? undefined)} ·{" "}
            {number(baseline?.denominator ?? 0)} eligible units
          </p>
          <p>
            Current minus prior · {valueText(comparison.delta, unit, true)} ·{" "}
            {comparisonStatus[comparison.status]}
            {comparison.direction ? ` · ${comparison.direction}` : ""}
          </p>
          <p>
            95% game interval ·{" "}
            {interval(comparison.game_uncertainty?.interval, unit)}
            <br />
            95% session interval ·{" "}
            {interval(comparison.session_uncertainty?.interval, unit)}
          </p>
          <Button
            onClick={() => {
              setPrior(!prior);
              setPage(0);
              setGame(null);
            }}
          >
            {prior ? "Show current evidence" : "Show prior evidence"}
          </Button>
        </details>
      )}
      {measure.source && !comparison && report.source_results?.prior && (
        <details>
          <summary>Prior source records</summary>
          <p>
            Source results across several game groups are descriptive. Compare
            trends within one game group.
          </p>
          <Button
            onClick={() => {
              setPrior(!prior);
              setPage(0);
            }}
          >
            {prior ? "Show current evidence" : "Show prior evidence"}
          </Button>
        </details>
      )}
      <h3>{prior ? "Prior games" : "Supporting games"}</h3>
      {measure.source && measure.count && result?.denominator ? (
        <p>
          {number(result.denominator)} eligible games · listing observed events.
        </p>
      ) : null}
      {!rows.length && <p>No eligible games for this result.</p>}
      <ul className="performance-games">
        {rows.slice(page * size, (page + 1) * size).map((row) => {
          const rating = ratingGames.get(row.id);
          return (
            <li key={row.id} className="performance-spread">
              <div>
                <strong>{gameTitle(row)}</strong>
                <small>
                  {row.date ?? "Date unavailable"} ·{" "}
                  {row.result ?? "Result unavailable"}
                  {rating && ` · Rating ${rating.rating}`}
                </small>
              </div>
              {"viewer_url" in row ? (
                link(row.viewer_url, "Open game")
              ) : (
                <Button
                  aria-pressed={game?.id === row.id}
                  onClick={() => setGame(row)}
                >
                  Inspect game<span className="sr-only"> {gameTitle(row)}</span>
                </Button>
              )}
            </li>
          );
        })}
      </ul>
      {rows.length > size && (
        <div className="performance-spread">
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
            {page + 1} of {Math.ceil(rows.length / size)}
          </span>
          <Button
            disabled={(page + 1) * size >= rows.length}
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
        <Decisions
          key={game.id}
          game={game}
          report={report}
          prior={prior}
          measure={measure}
          openGame={openGame}
          reload={reload}
        />
      )}
    </>
  );
}

function interval(bounds: [number, number] | null | undefined, unit?: string) {
  return bounds
    ? bounds.map((value) => valueText(value, unit)).join(" to ")
    : "Unavailable";
}

function Decisions({
  game,
  report,
  prior,
  measure,
  openGame,
  reload,
}: {
  game: Game;
  report: Report;
  prior: boolean;
  measure: Measure;
  openGame: OpenGame;
  reload: () => void;
}) {
  const [result, setResult] = useState<GameEvidence | Error | null>(null);
  const [attempt, setAttempt] = useState(0);
  const manifest = report.manifest_id;
  useEffect(() => {
    if (!manifest) return;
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
      <>
        <p role="alert">
          {expired
            ? "This evidence has expired. Reload the report to see current evidence."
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
      </>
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
  const notation = (ply: number) =>
    evidence.moves.find((move) => move.ply === ply)?.notation ??
    `Decision ${ply}`;
  const moves = evidence.moves
    .filter((move) => {
      if (key === "concentration") return move.concentration_top;
      if (key === "phase:endgame:loss")
        return move.loss != null && move.phase_strata.includes("endgame");
      return move.metrics.includes(key);
    })
    .sort((a, b) =>
      key === "concentration" ? (b.loss ?? 0) - (a.loss ?? 0) : a.ply - b.ply,
    );
  const common = (prior ? report.prior : report.current)?.time_analytics
    .rapid_vs_intermediate.overall.loss.strata;
  const clock =
    evidence.time_analytics?.records.filter((row) => {
      if (key === "clock_coverage") return true;
      if (key === "time:debit_seconds") return row.debit_ms != null;
      return (
        key === "clock_contrast" &&
        row.debit_ms != null &&
        row.standard_loss != null &&
        (row.band === "rapid" || row.band === "intermediate") &&
        common?.some(
          (stratum) =>
            stratum.common &&
            stratum.phase === row.phase &&
            stratum.before_state === row.position_state,
        )
      );
    }) ?? [];
  const first = key.startsWith("first_error_")
    ? evidence.phase_opening.first_error
    : undefined;
  const episode =
    key === "converted"
      ? game.episodes.conversion
      : key === "recovered"
        ? game.episodes.recovery
        : undefined;
  const expectation = (units: number) =>
    valueText((units * 100) / report.method.points_per_expectation, "%");

  return (
    <section className="performance-decision-evidence">
      <div className="performance-spread">
        <h3>{gameTitle(game)}</h3>
        {link(evidence.viewer_url, "Open game")}
      </div>
      {key === "snapshot_change" &&
        [10, 15].map((move) => {
          const point = evidence.phase_opening.checkpoints[move];
          return point?.status === "eligible" &&
            point.position_index != null ? (
            <p key={move}>
              {link(at(point.position_index), `Position after move ${move}`)}
            </p>
          ) : null;
        })}
      {first && (
        <p>
          {first.status === "event" && first.ply != null
            ? link(at(first.ply), notation(first.ply))
            : "No significant opening error in the eligible opening segment."}
        </p>
      )}
      {episode && (
        <p>
          {episode.first_ply != null &&
            link(
              at(episode.first_ply - 1),
              `Before ${notation(episode.first_ply)}`,
            )}
          {episode.outcome && ` · ${readable(episode.outcome)}`}
          {episode.crossing_ply != null && (
            <>
              {" "}
              ·{" "}
              {link(
                at(episode.crossing_ply),
                episode.earlier_gap
                  ? "Earliest observed recovery"
                  : "Recovery position",
              )}
            </>
          )}
        </p>
      )}
      <ul className="performance-games">
        {moves.map((move) => (
          <li key={move.ply}>
            {link(move.viewer_url, move.notation ?? `Decision ${move.ply}`)}
            {move.loss != null && (
              <>
                {" "}
                ·{" "}
                {valueText(
                  (move.loss * 100) / report.method.points_per_expectation,
                  "pp",
                )}{" "}
                expected loss
              </>
            )}
            {move.label && <> · Preliminary {readable(move.label)}</>}
            {move.verified_label && move.status === "verified" && (
              <> · Verified {readable(move.verified_label)}</>
            )}
            {move.before && move.after && (
              <small>
                Position expectation {expectation(move.before[0])} →{" "}
                {expectation(move.after[0])}
              </small>
            )}
          </li>
        ))}
        {clock.map((row) => (
          <li key={row.ply}>
            {link(row.viewer_url, row.notation ?? `Decision ${row.ply}`)}
            {row.debit_ms == null
              ? " · Reading excluded"
              : ` · ${valueText(row.debit_ms / 1000, "s")} clock debit`}
            {row.previous_canonical_ms != null && row.canonical_ms != null && (
              <small>
                Clock remaining{" "}
                {valueText(row.previous_canonical_ms / 1000, "s")} →{" "}
                {valueText(row.canonical_ms / 1000, "s")}
              </small>
            )}
            {row.exclusions.length > 0 && (
              <small>{row.exclusions.map(readable).join(" · ")}</small>
            )}
            {key === "clock_contrast" && row.standard_loss != null && (
              <small>
                {readable(row.band)} ·{" "}
                {valueText(
                  (row.standard_loss * 100) /
                    report.method.points_per_expectation,
                  "pp",
                )}{" "}
                expected loss
              </small>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
