import { useEffect, useRef, useState, type FormEvent, type Ref } from "react";
import { SlidersHorizontal } from "lucide-react";
import { Button, Card, EmptyState, PageHeader } from "../ui/components";
import { message } from "../game-sources/api";
import { readPerformance, type Report } from "./api";
import { Evidence, ReportDialog, type OpenGame } from "./Evidence";
import { DashboardView, tabs } from "./Panels";
import { cohortName, number, providerName, type Measure } from "./presentation";
import "./performance.css";

const route = "/analysis/performance";

function Filters({
  params,
  report,
  apply,
}: {
  params: URLSearchParams;
  report?: Report;
  apply: (next: URLSearchParams) => void;
}) {
  const panel = useRef<HTMLDetailsElement>(null);
  const control = useRef<HTMLElement>(null);
  const [generation, setGeneration] = useState(0);
  const [error, setError] = useState("");
  const get = (key: string) => params.get(key) ?? "";
  const filterCount = params.size;
  const cohorts = Object.values(report?.cohorts ?? {});
  function close() {
    if (panel.current) panel.current.open = false;
    control.current?.focus();
    setGeneration(generation + 1);
    setError("");
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = new URLSearchParams();
    for (const [key, value] of new FormData(event.currentTarget)) {
      if (typeof value === "string" && value) next.set(key, value);
    }
    const since = next.get("since"),
      until = next.get("until");
    if (since && until && since >= until) {
      setError("Enter an end date after the start date.");
      return;
    }
    if (next.has("compare") && (!since || !until)) {
      setError("Choose both dates to compare periods.");
      return;
    }
    close();
    apply(next);
  }
  return (
    <details
      ref={panel}
      className="performance-filter"
      onKeyDown={(event) => {
        if (event.key === "Escape" && panel.current?.open) {
          event.preventDefault();
          close();
        }
      }}
    >
      <summary ref={control} className="button">
        <SlidersHorizontal size={16} aria-hidden="true" /> Filters
        {filterCount > 0 && ` (${filterCount})`}
      </summary>
      <form
        key={generation}
        className="performance-filter-panel"
        onSubmit={submit}
      >
        <div className="performance-spread">
          <h2>Filters</h2>
          <button
            className="performance-link"
            type="button"
            onClick={() => {
              close();
              apply(new URLSearchParams());
            }}
          >
            Reset
          </button>
        </div>
        <p className="field-note">
          All included games are shown by default. Move quality uses one
          comparable analysis group automatically.
        </p>
        <label>
          Player color
          <select name="color" defaultValue={get("color")}>
            <option value="">Both colors</option>
            <option value="white">White</option>
            <option value="black">Black</option>
          </select>
        </label>
        <label>
          Provider
          <select name="provider" defaultValue={get("provider")}>
            <option value="">All providers</option>
            {["chess_com", "lichess", "pgn"].map((key) => (
              <option value={key} key={key}>
                {providerName(key)}
              </option>
            ))}
          </select>
        </label>
        <details>
          <summary>Dates and game group</summary>
          <label>
            From (inclusive)
            <input type="date" name="since" defaultValue={get("since")} />
          </label>
          <label>
            Until (exclusive)
            <input type="date" name="until" defaultValue={get("until")} />
          </label>
          <label className="performance-check">
            <input
              type="checkbox"
              name="compare"
              value="true"
              defaultChecked={get("compare") === "true"}
            />{" "}
            Compare with previous period
          </label>
          <label>
            Rating status
            <select name="rated" defaultValue={get("rated")}>
              <option value="">Any status</option>
              <option value="true">Rated</option>
              <option value="false">Unrated</option>
            </select>
          </label>
          <label>
            Game group
            <select name="cohort" defaultValue={get("cohort")}>
              <option value="">All matching games</option>
              {get("cohort") && !report?.cohorts[get("cohort")] && (
                <option value={get("cohort")}>Previously selected group</option>
              )}
              {cohorts.map((cohort) => (
                <option key={cohort.id} value={cohort.id}>
                  {cohortName(cohort)}
                </option>
              ))}
            </select>
          </label>
          <label>
            Source time control
            <input
              name="time_control"
              defaultValue={get("time_control")}
              maxLength={100}
              placeholder="e.g. 600 or 600+5"
            />
          </label>
        </details>
        {error && <p role="alert">{error}</p>}
        <div className="performance-spread">
          <Button onClick={close}>Cancel</Button>
          <Button type="submit" variant="primary">
            Apply filters
          </Button>
        </div>
      </form>
    </details>
  );
}

export default function Performance({
  search,
  navigate,
  openGame,
  headingRef,
}: {
  search: string;
  navigate: (href: string, replace?: boolean) => void;
  openGame: OpenGame;
  headingRef: Ref<HTMLHeadingElement>;
}) {
  const params = new URLSearchParams(search);
  const tab = tabs.find((name) => name === params.get("view")) ?? tabs[0];
  params.delete("view");
  params.delete("dashboard");
  const query = params.toString();
  const [load, setLoad] = useState<{ query: string; result: Report | Error }>();
  const [attempt, setAttempt] = useState(0);
  const [detail, setDetail] = useState<
    { query: string; measure: Measure; ratingCohort?: string } | "method"
  >();
  useEffect(() => {
    const controller = new AbortController();
    void readPerformance(query, controller.signal).then(
      (result) => {
        if (!controller.signal.aborted) setLoad({ query, result });
      },
      (result: Error) => {
        if (!controller.signal.aborted) setLoad({ query, result });
      },
    );
    return () => controller.abort();
  }, [query, attempt]);
  const result = load?.query === query ? load.result : undefined;
  const report = result instanceof Error ? undefined : result;
  const current = report?.current;
  const source = report?.source_results?.current;
  const cohort = report?.selected_cohort
    ? report.cohorts[report.selected_cohort]
    : undefined;
  const profile = report?.selected_profile
    ? cohort?.profiles[report.selected_profile]
    : undefined;
  const reload = () => {
    setDetail(undefined);
    setLoad(undefined);
    setAttempt(attempt + 1);
  };
  function address(filters: URLSearchParams, view: string) {
    if (view !== tabs[0]) filters.set("view", view);
    return filters.size ? `${route}?${filters}` : route;
  }
  return (
    <section className="performance" aria-label="Performance dashboard">
      <div className="performance-heading">
        <PageHeader
          title="Performance"
          description="Your game quality and competitive results"
          headingRef={headingRef}
        />
        <Filters
          key={query}
          params={params}
          report={report}
          apply={(next) => {
            setDetail(undefined);
            navigate(address(next, tab));
          }}
        />
      </div>
      <nav className="performance-tabs" aria-label="Performance views">
        {tabs.map((name) => (
          <button
            type="button"
            key={name}
            aria-pressed={tab === name}
            onClick={() =>
              navigate(address(new URLSearchParams(params), name), true)
            }
          >
            {name}
          </button>
        ))}
      </nav>
      {!result && (
        <Card>
          <p role="status">Preparing performance report…</p>
        </Card>
      )}
      {result instanceof Error && (
        <Card>
          <p role="alert">{message(result)}</p>
          <Button onClick={reload}>Retry report</Button>
        </Card>
      )}
      {report && (report.status === "empty" || source?.population === 0) && (
        <Card>
          <EmptyState
            title="No games available"
            description="Import games in the Game Library or adjust the filters."
          />
        </Card>
      )}
      {report && source && source.population > 0 && current && (
        <>
          <div className="performance-scope">
            <strong>
              {query ? "Filtered games" : "All included games"} ·{" "}
              {number(source.population)}
            </strong>
            <span>
              Engine scope · {cohort ? cohortName(cohort) : "Unavailable"}
            </span>
            <span>
              {number(current.analyzed_games)} of {number(current.population)}{" "}
              analyzed in this group
              {profile ? ` · ${profile.identity.slice(0, 2).join(" ")}` : ""}
              {report.selected_depth != null
                ? ` · depth ${report.selected_depth}`
                : ""}
            </span>
          </div>
          <DashboardView
            key={query}
            report={report}
            window={current}
            source={source}
            tab={tab}
            show={(measure, ratingCohort) =>
              setDetail({ query, measure, ratingCohort })
            }
          />
          <div className="performance-footer">
            <button
              type="button"
              className="performance-link"
              onClick={() => setDetail("method")}
            >
              How these metrics work
            </button>
          </div>
          {detail === "method" && (
            <ReportDialog
              title="Scope and methodology"
              close={() => setDetail(undefined)}
            >
              <p>
                Game score and competitive outcomes use all valid results in the
                selected population. Ratings stay within their original
                comparable groups.
              </p>
              <p>
                Engine metrics use the most represented compatible combination
                of game group and completed analysis profile. A time- or
                node-limited profile uses one attained depth. Each decision uses
                evidence from its selected completed run.
              </p>
              <details>
                <summary>Coverage and uncertainty</summary>
                <p>
                  {number(source.population)} games in scope ·{" "}
                  {number(current.population)} in the selected game group ·{" "}
                  {number(current.analyzed_games)} with selected analysis.
                </p>
                <p>
                  Support requires {report.method.game_floor} games, and{" "}
                  {report.method.move_floor} eligible units for move metrics.
                  Supported estimates use {number(report.method.replicates)}{" "}
                  game resamples. Historical direction also checks{" "}
                  {report.method.session_minutes}-minute sessions and changes in
                  coverage and composition.
                </p>
                {report.prior && (
                  <p>
                    Current {report.period.since} to {report.period.until} ·
                    prior {report.period.prior_since} to {report.period.since}.
                    End dates are exclusive.
                  </p>
                )}
              </details>
            </ReportDialog>
          )}
          {detail && detail !== "method" && detail.query === query && (
            <ReportDialog
              title={detail.measure.title}
              close={() => setDetail(undefined)}
            >
              <Evidence
                report={report}
                measure={detail.measure}
                ratingCohort={detail.ratingCohort}
                openGame={openGame}
                reload={reload}
              />
            </ReportDialog>
          )}
        </>
      )}
    </section>
  );
}
