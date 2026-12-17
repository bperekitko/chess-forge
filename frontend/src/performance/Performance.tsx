import { useEffect, useState, type FormEvent } from "react";
import { Button, Card, EmptyState } from "../ui/components";
import { message } from "../game-sources/api";
import { readPerformance, type Report } from "./api";
import { CountList, Evidence, ReportDialog, type OpenGame } from "./Evidence";
import {
  clockCards,
  cohortName,
  competitive,
  number,
  overview,
  phaseCards,
  providerName,
  type Measure,
} from "./presentation";
import { Summary, type ShowEvidence } from "./Metric";
import {
  CompetitivePanels,
  OverviewPanels,
  PhasePanels,
  TimePanels,
} from "./Panels";
import "./performance.css";

const tabs = [
  "Overview",
  "Phase quality",
  "Time management",
  "Competitive results",
] as const;
const route = "/analysis/performance";
type Tab = (typeof tabs)[number];

function Filters({
  params,
  report,
  apply,
}: {
  params: URLSearchParams;
  report: Report | undefined;
  apply: (next: URLSearchParams) => void;
}) {
  const [error, setError] = useState("");
  const get = (key: string) => params.get(key) ?? "";
  const cohorts = Object.values(report?.cohorts ?? {});
  const profiles = Object.entries(
    cohorts.length === 1 ? cohorts[0].profiles : {},
  );
  const depths = profiles.find(([id]) => id === report?.selected_profile)?.[1]
    .attained_depths;
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const next = new URLSearchParams();
    for (const [key, value] of new FormData(event.currentTarget)) {
      if (typeof value === "string" && value.trim())
        next.set(key, value.trim());
    }
    const since = next.get("since"),
      until = next.get("until");
    if (
      (since && until && since >= until) ||
      (next.has("compare") && (!since || !until))
    ) {
      setError(
        "Enter both dates for a comparison, with the start before the end.",
      );
      return;
    }
    if (
      [
        "provider",
        "rated",
        "color",
        "time_control",
        "since",
        "until",
        "compare",
      ].some((key) => (next.get(key) ?? "") !== get(key))
    ) {
      for (const key of ["cohort", "analysis_profile", "attained_depth"])
        next.delete(key);
    } else if ((next.get("cohort") ?? "") !== get("cohort")) {
      next.delete("analysis_profile");
      next.delete("attained_depth");
    } else if (
      (next.get("analysis_profile") ?? "") !== get("analysis_profile")
    ) {
      next.delete("attained_depth");
    }
    setError("");
    apply(next);
  }
  return (
    <form className="performance-filters" onSubmit={submit}>
      <div className="performance-row">
        <label>
          From (inclusive)
          <input type="date" name="since" defaultValue={get("since")} />
        </label>
        <label>
          Until (exclusive)
          <input type="date" name="until" defaultValue={get("until")} />
        </label>
        <label>
          Player color
          <select name="color" defaultValue={get("color")}>
            <option value="">Both colors</option>
            <option value="white">White</option>
            <option value="black">Black</option>
          </select>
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
      </div>
      <div className="performance-row">
        <label>
          Provider
          <select name="provider" defaultValue={get("provider")}>
            <option value="">All providers</option>
            {["chess_com", "lichess", "pgn"].map((key) => (
              <option key={key} value={key}>
                {providerName(key)}
              </option>
            ))}
          </select>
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
          Source time control
          <input
            name="time_control"
            defaultValue={get("time_control")}
            maxLength={100}
            placeholder="e.g. 600 or 600+5"
          />
        </label>
        {cohorts.length > 1 || get("cohort") ? (
          <label>
            Cohort
            <select name="cohort" defaultValue={get("cohort")}>
              <option value="">All matching cohorts</option>
              {get("cohort") && !report?.cohorts[get("cohort")] && (
                <option value={get("cohort")}>
                  Previously selected cohort
                </option>
              )}
              {cohorts.map((cohort) => (
                <option key={cohort.id} value={cohort.id}>
                  {cohortName(cohort)} · {number(cohort.population)} games
                </option>
              ))}
            </select>
          </label>
        ) : null}
        {(profiles.length > 1 || get("analysis_profile")) && (
          <label>
            Analysis profile
            <select
              name="analysis_profile"
              defaultValue={get("analysis_profile")}
            >
              <option value="">Automatic if only one matches</option>
              {get("analysis_profile") &&
                !profiles.some(([id]) => id === get("analysis_profile")) && (
                  <option value={get("analysis_profile")}>
                    Previously selected profile
                  </option>
                )}
              {profiles.map(([id, profile]) => (
                <option key={id} value={id}>
                  {profile.identity.slice(0, 2).join(" ")} ·{" "}
                  {number(profile.games)} games · {id.slice(0, 8)}
                </option>
              ))}
            </select>
          </label>
        )}
        {(depths || get("attained_depth")) && (
          <label>
            Attained depth
            <select name="attained_depth" defaultValue={get("attained_depth")}>
              <option value="">Select depth</option>
              {get("attained_depth") &&
                !depths?.includes(Number(get("attained_depth"))) && (
                  <option value={get("attained_depth")}>
                    {get("attained_depth")} (unavailable)
                  </option>
                )}
              {depths?.map((depth) => (
                <option key={depth}>{depth}</option>
              ))}
            </select>
          </label>
        )}
      </div>
      <div className="performance-row">
        <Button type="submit" variant="primary">
          Apply filters
        </Button>
        {params.size > 0 && (
          <Button onClick={() => apply(new URLSearchParams())}>
            Reset filters
          </Button>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
    </form>
  );
}

const selections: Record<string, string> = {
  select_cohort: "Select one comparable cohort using the filters above.",
  select_profile:
    "Select one analysis profile to see compatible engine evidence.",
  unavailable_profile:
    "The selected analysis profile is unavailable in this cohort.",
  select_depth: "Select one attained depth to compare compatible searches.",
  unavailable_depth:
    "The selected attained depth is unavailable for this profile.",
};

export default function Performance({
  search,
  navigate,
  openGame,
}: {
  search: string;
  navigate: (href: string, replace?: boolean) => void;
  openGame: OpenGame;
}) {
  const params = new URLSearchParams(search);
  const tab = tabs.find((name) => name === params.get("view")) ?? "Overview";
  params.delete("view");
  const query = params.toString();
  const [load, setLoad] = useState<{ query: string; result: Report | Error }>();
  const [attempt, setAttempt] = useState(0);
  const [detail, setDetail] = useState<
    { measure: Measure; prior: boolean } | "coverage"
  >();
  useEffect(() => {
    const controller = new AbortController();
    void readPerformance(query ? `?${query}` : "", controller.signal).then(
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
  const cohort = Object.values(report?.cohorts ?? {})[0];
  const cards = {
    Overview: overview,
    "Phase quality": phaseCards,
    "Time management": clockCards,
    "Competitive results": competitive,
  }[tab];
  const show: ShowEvidence = (measure, prior = false) =>
    setDetail({ measure, prior });
  const reload = () => {
    setDetail(undefined);
    setLoad(undefined);
    setAttempt(attempt + 1);
  };
  function address(next: URLSearchParams, active: Tab) {
    if (active !== "Overview") next.set("view", active);
    return next.size ? `${route}?${next}` : route;
  }

  return (
    <section className="performance" aria-label="Performance dashboard">
      <Filters
        key={query}
        params={params}
        report={report}
        apply={(next) => {
          setDetail(undefined);
          navigate(address(next, tab));
        }}
      />
      <nav
        className="performance-row performance-tabs"
        aria-label="Performance views"
      >
        {tabs.map((name) => (
          <Button
            key={name}
            aria-pressed={tab === name}
            onClick={() => {
              navigate(address(new URLSearchParams(params), name), true);
            }}
          >
            {name}
          </Button>
        ))}
      </nav>
      <ul className="performance-legend">
        <li className="tone-favorable">Favorable observation</li>
        <li className="tone-adverse">Observed errors / losses</li>
        <li className="tone-review">Review priority / uncertainty</li>
        <li className="tone-neutral">Neutral / unavailable</li>
      </ul>
      {!result && (
        <Card>
          <p role="status">Preparing performance report…</p>
          <p className="field-note">
            Reading stored games and analysis evidence.
          </p>
        </Card>
      )}
      {result instanceof Error && (
        <Card>
          <p role="alert">{message(result)}</p>
          <Button onClick={reload}>Retry report</Button>
        </Card>
      )}
      {report?.status === "empty" && (
        <Card>
          <EmptyState
            title="No games available"
            description="No eligible games match this selection. Adjust filters or import games in the Game Library."
          />
        </Card>
      )}
      {report && selections[report.status] && (
        <Card>
          <p role="status">{selections[report.status]}</p>
          {current && (
            <p className="field-note">
              Source results remain available under Competitive results.
            </p>
          )}
        </Card>
      )}
      {report && current && (
        <>
          <div className="performance-spread performance-coverage">
            <p>
              {number(current.analyzed_games)} of {number(current.population)}{" "}
              games analyzed · {cohortName(cohort)}
            </p>
            <Button onClick={() => setDetail("coverage")}>
              Coverage &amp; methodology
            </Button>
          </div>
          {current.population === 0 && (
            <Card>
              <p role="status">No games in the current window.</p>
            </Card>
          )}
          {tab === "Time management" &&
            current.time_analytics.status === "no_supported_archive_games" && (
              <Card>
                <p role="status">
                  Clock analytics require eligible archived, rated Chess.com
                  Rapid 10+0 games with standard starts.
                </p>
              </Card>
            )}
          <div className="performance-grid">
            {cards.map((measure) => (
              <Summary
                key={measure.key}
                measure={measure}
                current={current}
                prior={report.prior}
                show={show}
              />
            ))}
          </div>
          <div className="performance-panels">
            {tab === "Overview" && (
              <OverviewPanels window={current} show={show} />
            )}
            {tab === "Phase quality" && (
              <PhasePanels window={current} prior={report.prior} show={show} />
            )}
            {tab === "Time management" && (
              <TimePanels window={current} show={show} />
            )}
            {tab === "Competitive results" && (
              <CompetitivePanels window={current} report={report} show={show} />
            )}
          </div>
          {detail === "coverage" && (
            <ReportDialog
              title="Coverage and methodology"
              close={() => setDetail(undefined)}
            >
              <p>{cohortName(cohort)}</p>
              <p>
                Profile ·{" "}
                {report.selected_profile ?? "No selected compatible profile"}
              </p>
              <p>
                Methodology {report.version} ·{" "}
                {number(report.method.replicates)} game resamples ·{" "}
                {report.method.session_minutes}-minute historical session
                sensitivity.
              </p>
              <p>
                Support requires {report.method.game_floor} contributing games
                per estimate and {report.method.move_floor} eligible units for
                move metrics. Intervals describe sampling uncertainty.
              </p>
              <p>
                Current {report.period.since ?? "unbounded"} to{" "}
                {report.period.until ?? "unbounded"} · end date exclusive
              </p>
              <details open>
                <summary>Current analysis and outcome coverage</summary>
                <CountList counts={current.coverage} />
              </details>
              {report.prior && (
                <details>
                  <summary>
                    Prior coverage since {report.period.prior_since}
                  </summary>
                  <CountList counts={report.prior.coverage} />
                </details>
              )}
              <details>
                <summary>Filter exclusions</summary>
                <CountList counts={report.coverage} />
              </details>
              <details>
                <summary>Clock coverage and exclusions</summary>
                <CountList counts={current.time_analytics.coverage} />
                <CountList counts={current.time_analytics.first_exclusions} />
              </details>
            </ReportDialog>
          )}
          {detail && detail !== "coverage" && (
            <ReportDialog
              title={detail.measure.title}
              close={() => setDetail(undefined)}
            >
              <Evidence
                report={report}
                window={detail.prior ? (report.prior ?? current) : current}
                measure={detail.measure}
                prior={detail.prior}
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
