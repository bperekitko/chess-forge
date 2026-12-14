import { useEffect, useState, type FormEvent, type MouseEvent } from "react";
import {
  readEngine,
  useDocumentVisible,
  useEngineQuery,
} from "../engines/queries";
import { message, providerName } from "../game-sources/api";
import { Button, Card } from "../ui/components";
import {
  analyzeGames,
  coverageLabels,
  gameHref,
  readLibrary,
  setDiagnosticInclusion,
  type LibraryGame,
  type LibraryPage,
} from "./api";
import { players } from "./JobRow";
import "./analysis.css";

const LIMIT = 25;

const options = {
  color: { white: "White", black: "Black" },
  result: { "1-0": "1–0", "0-1": "0–1", "1/2-1/2": "½–½", unknown: "Unknown" },
  source: { chess_com: "Chess.com", lichess: "Lichess", pgn: "PGN" },
  coverage: coverageLabels,
  included: { true: "Included", false: "Excluded" },
  sort: {
    newest: "Newest first",
    oldest: "Oldest first",
    rating: "Highest player rating",
  },
};

function FilterSelect({
  name,
  label,
}: {
  name: keyof typeof options;
  label: string;
}) {
  return (
    <label>
      {label}
      <select name={name}>
        {name !== "sort" && <option value="">All</option>}
        {Object.entries(options[name]).map(([value, text]) => (
          <option value={value} key={value}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

function LibraryFilters({
  apply,
  busy,
}: {
  apply: (query: string) => void;
  busy: boolean;
}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const params = new URLSearchParams();
    for (const [key, value] of new FormData(event.currentTarget)) {
      if (typeof value === "string" && value.trim())
        params.set(key, value.trim());
    }
    apply(params.toString());
  }

  return (
    <form
      className="game-library-filters"
      onSubmit={submit}
      onReset={() => apply("")}
    >
      <label>
        Search players
        <input type="search" name="q" maxLength={100} />
      </label>
      <label>
        Time control
        <input name="time_control" maxLength={100} placeholder="e.g. 600+5" />
      </label>
      <FilterSelect name="color" label="Color" />
      <FilterSelect name="result" label="Result" />
      <FilterSelect name="source" label="Source" />
      <FilterSelect name="coverage" label="Analysis coverage" />
      <FilterSelect name="included" label="Diagnostic inclusion" />
      <label>
        Minimum player rating
        <input type="number" name="min_rating" min={0} />
      </label>
      <label>
        Maximum player rating
        <input type="number" name="max_rating" min={0} />
      </label>
      <label>
        From date
        <input type="date" name="since" />
      </label>
      <label>
        Through date
        <input type="date" name="until" />
      </label>
      <FilterSelect name="sort" label="Sort" />
      <div className="analysis-actions">
        <Button type="submit" disabled={busy}>
          Apply filters
        </Button>
        <Button type="reset" disabled={busy}>
          Reset
        </Button>
      </div>
    </form>
  );
}

function GamesTable({
  games,
  selected,
  select,
  busy,
  toggleDiagnostics,
  openGame,
}: {
  games: LibraryGame[];
  selected: string[];
  select: (ids: string[]) => void;
  busy: boolean;
  toggleDiagnostics: (game: LibraryGame) => void;
  openGame: OpenGame;
}) {
  const all = games.every((game) => selected.includes(game.id));
  return (
    <div
      className="analysis-table"
      role="region"
      aria-label="Game library results"
      tabIndex={0}
    >
      <table>
        <thead>
          <tr>
            <th scope="col">
              <input
                type="checkbox"
                aria-label="Select all games on this page"
                checked={all}
                ref={(input) => {
                  if (input) input.indeterminate = !all && selected.length > 0;
                }}
                disabled={busy}
                onChange={(event) =>
                  select(
                    event.target.checked ? games.map((game) => game.id) : [],
                  )
                }
              />
            </th>
            <th scope="col">Players / Date</th>
            <th scope="col">Color</th>
            <th scope="col">Result</th>
            <th scope="col">Control</th>
            <th scope="col">Source</th>
            <th scope="col">Analysis coverage</th>
            <th scope="col">Active job</th>
            <th scope="col">Diagnostics</th>
          </tr>
        </thead>
        <tbody>
          {games.map((game) => {
            const checked = selected.includes(game.id);
            return (
              <tr key={game.id}>
                <td>
                  <input
                    type="checkbox"
                    checked={checked}
                    disabled={busy}
                    aria-label={`Select ${players(game)}, ${game.played_on ?? "date unavailable"}`}
                    onChange={() =>
                      select(
                        checked
                          ? selected.filter((id) => id !== game.id)
                          : [...selected, game.id],
                      )
                    }
                  />
                </td>
                <th scope="row">
                  <a
                    href={gameHref(game.id)}
                    onClick={(event) => openGame(event, gameHref(game.id))}
                  >
                    <strong>
                      {game.white_name ?? "Unknown White"} (
                      {game.white_rating ?? "—"})
                    </strong>
                    <strong>
                      {game.black_name ?? "Unknown Black"} (
                      {game.black_rating ?? "—"})
                    </strong>
                  </a>
                  <small>{game.played_on ?? "Date unavailable"}</small>
                </th>
                <td className="analysis-status">{game.user_color}</td>
                <td>{game.result ?? "Unknown"}</td>
                <td>{game.time_control ?? "Unknown"}</td>
                <td>
                  {providerName[game.provider]}
                  {game.providers
                    .filter((provider) => provider !== game.provider)
                    .map((provider) => (
                      <small key={provider}>{providerName[provider]}</small>
                    ))}
                </td>
                <td>{coverageLabels[game.coverage]}</td>
                <td>
                  {game.active_job ? (
                    <span
                      className="analysis-status"
                      data-status={game.active_job}
                    >
                      {game.active_job}
                    </span>
                  ) : (
                    "—"
                  )}
                </td>
                <td>
                  <small>
                    {game.included_in_diagnostics ? "Included" : "Excluded"}
                  </small>
                  <Button
                    disabled={busy}
                    aria-label={`${game.included_in_diagnostics ? "Exclude" : "Include"} ${players(game)} ${game.included_in_diagnostics ? "from" : "in"} diagnostics`}
                    onClick={() => toggleDiagnostics(game)}
                  >
                    {game.included_in_diagnostics ? "Exclude" : "Include"}
                  </Button>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

type OpenGame = (event: MouseEvent<HTMLAnchorElement>, path: string) => void;

export function GameLibrary({
  active: workspaceActive,
  openEngine,
  openGame,
}: {
  active: boolean;
  openEngine: () => void;
  openGame: OpenGame;
}) {
  const documentVisible = useDocumentVisible();
  const visible = workspaceActive && documentVisible;
  const engine = useEngineQuery(readEngine, visible);
  const [query, setQuery] = useState({ filters: "", page: 1 });
  const [revision, refresh] = useState(0);
  const [snapshot, setSnapshot] = useState<{
    query: typeof query;
    data?: LibraryPage;
    error?: string;
  }>();
  const [selection, select] = useState<string[]>([]);
  const [pending, setPending] = useState(false);
  const [notice, setNotice] = useState<{ text: string; error?: boolean }>();

  useEffect(() => {
    if (!visible || pending) return;
    const controller = new AbortController();
    const params = new URLSearchParams(query.filters);
    params.set("page", String(query.page));
    params.set("limit", String(LIMIT));
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const data = await readLibrary(params.toString(), controller.signal);
        if (!controller.signal.aborted) {
          setSnapshot({ query, data });
          const ids = new Set(data.games.map((game) => game.id));
          select((previous) => previous.filter((id) => ids.has(id)));
        }
      } catch (error) {
        if (!controller.signal.aborted)
          setSnapshot({ query, error: message(error) });
      } finally {
        if (!controller.signal.aborted) timer = setTimeout(load, 12_000);
      }
    }
    void load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [pending, query, revision, visible]);

  const current = snapshot?.query === query ? snapshot : undefined;
  const data = current?.data;
  const games = data?.games ?? [];
  const chosen = games.filter((game) => selection.includes(game.id));
  const selected = chosen.map((game) => game.id);
  const active = chosen.some((game) => game.active_job !== null);
  const fresh = chosen.filter((game) => game.has_completed_run).length;
  const engineAvailable =
    engine.data?.selected?.status === "available" && !engine.error;
  const lastPage = Math.max(1, Math.ceil((snapshot?.data?.total ?? 0) / LIMIT));
  const previousDisabled = !data || query.page <= 1 || pending;
  const nextDisabled = !data || query.page >= lastPage || pending;

  function changePage(page: number, filters = query.filters) {
    setQuery({ filters, page });
    select([]);
    setNotice(undefined);
  }

  async function mutate(
    operation: () => Promise<unknown>,
    success: string,
    clear = false,
  ) {
    setPending(true);
    setNotice(undefined);
    try {
      await operation();
      if (clear) select([]);
      setNotice({ text: success });
    } catch (error) {
      setNotice({ text: message(error), error: true });
    } finally {
      setPending(false);
    }
  }

  function analyze() {
    if (
      fresh &&
      !window.confirm(
        `Start fresh reanalysis for ${fresh} completed ${fresh === 1 ? "game" : "games"}? Existing evidence will be preserved.`,
      )
    )
      return;
    void mutate(
      () => analyzeGames(chosen),
      `Queued ${chosen.length} ${chosen.length === 1 ? "game" : "games"}.`,
      true,
    );
  }

  return (
    <div className="analysis-overview game-library">
      <div className="analysis-actions game-library-toolbar">
        {active && (
          <small>
            Deselect games with active jobs before starting analysis.
          </small>
        )}
        {engine.error && <small role="alert">{engine.error.message}</small>}
        {!engineAvailable && !engine.loading && (
          <Button onClick={openEngine}>Engine Settings</Button>
        )}
        {engine.data && !engineAvailable && (
          <small>Select an available engine to analyze games.</small>
        )}
        <Button
          variant="primary"
          disabled={!selected.length || active || pending || !engineAvailable}
          onClick={analyze}
        >
          {fresh ? "Analyze / reanalyze selected" : "Analyze selected"}
        </Button>
      </div>
      {notice && (
        <p className="analysis-notice" role={notice.error ? "alert" : "status"}>
          {notice.text}
        </p>
      )}
      <Card>
        <LibraryFilters
          busy={pending}
          apply={(filters) => changePage(1, filters)}
        />
        <div className="analysis-row game-library-summary">
          <small role="status">
            {data && `${data.total.toLocaleString()} games · `}
            {selected.length} selected
          </small>
          <small>Selection clears when you change page or apply filters.</small>
          <Button
            disabled={!selected.length || pending}
            onClick={() => select([])}
          >
            Clear selection
          </Button>
        </div>
        {!current && <p role="status">Loading games…</p>}
        {current?.error && (
          <div className="analysis-actions">
            <p role="alert">{current.error}</p>
            <Button
              onClick={() => {
                refresh((value) => value + 1);
                if (engine.error) void engine.refresh();
              }}
            >
              Retry
            </Button>
          </div>
        )}
        {data && games.length === 0 && <p>No matching games.</p>}
        {games.length > 0 && (
          <GamesTable
            openGame={openGame}
            games={games}
            selected={selected}
            select={select}
            busy={pending}
            toggleDiagnostics={(game) =>
              void mutate(
                () => setDiagnosticInclusion(game),
                game.included_in_diagnostics
                  ? "Game excluded from diagnostics."
                  : "Game included in diagnostics.",
              )
            }
          />
        )}
        {(lastPage > 1 || query.page > 1) && (
          <nav
            className="analysis-actions game-library-pagination"
            aria-label="Game pages"
          >
            <Button
              aria-disabled={previousDisabled}
              onClick={() => {
                if (!previousDisabled)
                  changePage(Math.min(query.page - 1, lastPage));
              }}
            >
              Previous
            </Button>
            <small>
              {data
                ? `Page ${query.page} of ${lastPage}`
                : `Page ${query.page}`}
            </small>
            <Button
              aria-disabled={nextDisabled}
              onClick={() => {
                if (!nextDisabled) changePage(query.page + 1);
              }}
            >
              Next
            </Button>
          </nav>
        )}
      </Card>
    </div>
  );
}
