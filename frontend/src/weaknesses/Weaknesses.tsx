import { useEffect, useState, type FormEvent, type Ref } from "react";
import { Button, Card, PageHeader } from "../ui/components";
import { message, request } from "../game-sources/api";
import { Filters } from "../performance/Performance";
import { readPerformance, type Report } from "../performance/api";
import { cohortName } from "../performance/presentation";
import { ReportDialog, type OpenGame } from "../performance/Evidence";
import {
  AssessmentSummary,
  ProtocolForm,
  type Assessment,
  type Sample,
  type Schema,
} from "./ProtocolForm";
import { HypothesisEditor } from "./HypothesisEditor";
import { AdaptiveWeaknesses } from "./AdaptiveWeaknesses";
import { useDocumentVisible } from "../engines/queries";
import { SnapshotComparison } from "./SnapshotComparison";
import "./weaknesses.css";

const route = "/analysis/weaknesses";
const api = "/api/analysis/weaknesses";
const views = [
  "Overview",
  "Insights",
  "Adaptive Card",
  "Hypotheses",
  "Skill Profile",
  "Priorities",
  "Effectiveness",
] as const;
export type View = (typeof views)[number];
type Json = Record<string, unknown>;
export interface Finding {
  game_id: string;
  ply: number;
  viewer?: string;
  error?: boolean;
  position?: string;
}
export interface Metric {
  errors?: number;
  known?: number;
  unknown?: number;
  unit?: string;
  supported?: boolean;
}
export interface Candidate {
  rule: string;
  statement: string;
  training_action?: string;
  fresh: boolean;
  review_needed: boolean;
  hypothesis_id: number | null;
  hypothesis_proposal: string | null;
  suggested_confidence: string;
  limitations: string[];
  findings: Finding[];
  metric: Metric;
}
interface Evidence extends Finding {
  id: number;
  role: string;
  source_status: string;
  basis_current: boolean;
  snapshot: Json & {
    finding?: Finding;
    provenance?: { run?: string | null };
  };
}
interface Revision {
  number: number;
  created_at: string;
  proposal: {
    statement: string;
    rationale: string;
    methodology: string;
    confidence: string;
    archived: boolean;
  };
  confirmation_current: boolean;
  evidence: Evidence[];
  alternatives: number[];
}
export interface Hypothesis extends Revision {
  id: number;
  category: string;
  in_scope?: boolean;
  workflow?: {
    pending_validation: string | null;
    supported_validation: string | null;
    rejected_validation: string | null;
    intervention: { id: string; outcome: string; mode: string } | null;
    can_start_intervention: boolean;
  };
}
export interface Dashboard {
  snapshot: null | {
    id: number;
    created_at: string;
    sources: Json;
    metrics: Record<string, Metric>;
    coverage: Json;
    context: Json;
    changes?: unknown;
  };
  snapshots: { id: number; created_at: string }[];
  candidates: Candidate[];
  active: { hypothesis_id: number; level: string; slot: number }[];
  hypotheses: Hypothesis[];
}
interface ReviewRecord {
  id: string;
  outcome: string;
  definition: Json & {
    protocol?: {
      objective?: string;
      method?: string;
      resource?: string;
      dose?: string;
      review_conditions?: string;
      criterion?: { behavior?: string; opportunity?: string; unit?: string };
    };
    samples?: Sample[];
    competing?: [number, number][];
  };
  created_at: string;
  sources_current: boolean;
  hypothesis_current: boolean;
  assessment: (Json & { practice?: Json; real_game_transfer?: Json }) | null;
}
interface Detail {
  history: Revision[];
  reconciled: unknown;
  priorities: {
    id: string;
    status: string;
    content: Json;
    review: Json | null;
  }[];
  reviews: Record<
    number,
    {
      diagnostic_validation: ReviewRecord[];
      training_intervention: ReviewRecord[];
    }
  >;
}

function label(value: string) {
  return value.replaceAll("_", " ");
}
function Provenance({ title, data }: { title: string; data: unknown }) {
  return (
    <details>
      <summary>{title}</summary>
      <pre>{JSON.stringify(data, null, 2)}</pre>
    </details>
  );
}
function EvidenceLink({
  finding,
  openGame,
  href,
}: {
  finding: Finding;
  openGame: OpenGame;
  href?: string;
}) {
  const target =
    href ??
    finding.viewer ??
    `/analysis/games/${finding.game_id}${finding.ply ? `?ply=${finding.ply}` : ""}`;
  return (
    <a href={target} onClick={(event) => openGame(event, target)}>
      {finding.ply ? `Open position at ply ${finding.ply}` : "Open game"}
    </a>
  );
}

export default function Weaknesses({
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
  const view = views.find((item) => item === params.get("view")) ?? "Overview";
  const identity = Number(params.get("hypothesis")) || undefined;
  const candidateRule = params.get("candidate");
  const validation = params.get("review") === "validation";
  const editing = params.get("edit") === "true";
  const reviewRecord = params.get("record");
  const insight = params.get("insight");
  const automatic = params.get("automatic") === "true" || !params.has("cohort");
  for (const key of [
    "view",
    "hypothesis",
    "candidate",
    "review",
    "edit",
    "record",
    "automatic",
    "insight",
  ])
    params.delete(key);
  const filterQuery = params.toString();
  const filterValues = new URLSearchParams(params);
  if (automatic) {
    for (const key of ["cohort", "analysis_profile", "attained_depth"])
      filterValues.delete(key);
  }
  const [report, setReport] = useState<{ query: string; data: Report }>();
  const [data, setData] = useState<{ query: string; data: Dashboard }>();
  const [detail, setDetail] = useState<{ id: number; data: Detail }>();
  const [schemas, setSchemas] = useState<Record<string, Schema>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [preparingQuery, setPreparingQuery] = useState<string>();
  const [scopeError, setScopeError] = useState("");
  const [dashboardError, setDashboardError] = useState("");
  const visible = useDocumentVisible();
  const performance = report?.query === filterQuery ? report?.data : undefined;
  const scope = new URLSearchParams(params);
  const group = params.get("cohort") ?? performance?.selected_cohort;
  const cohort = group ? performance?.cohorts[group] : undefined;
  if (group) scope.set("cohort", group);
  if (
    !scope.has("analysis_profile") &&
    performance?.selected_profile &&
    cohort &&
    Object.keys(cohort.profiles).length > 1
  )
    scope.set("analysis_profile", performance.selected_profile);
  if (!scope.has("attained_depth") && performance?.selected_depth != null)
    scope.set("attained_depth", String(performance.selected_depth));
  const query = scope.toString();
  const dashboard = data?.query === query ? data?.data : undefined;
  const waitingForScope =
    (view === "Overview" || view === "Insights") &&
    !params.has("cohort") &&
    !performance &&
    !scopeError;
  const selected = detail?.id === identity ? detail?.data : undefined;
  const hypothesis = dashboard?.hypotheses.find((item) => item.id === identity);
  const candidate = dashboard?.candidates.find(
    (item) => item.rule === candidateRule,
  );
  const snapshot = dashboard?.snapshot;
  const sourceGameCount = snapshot && Object.keys(snapshot.sources).length;
  const showRevisionEditor =
    editing && !validation && view === "Hypotheses" && hypothesis && selected;
  const adaptive =
    view === "Overview" || view === "Insights" || view === "Adaptive Card";
  const showRevisionDetails =
    !adaptive &&
    identity &&
    hypothesis &&
    selected &&
    (!editing || validation || view === "Effectiveness");

  useEffect(() => {
    const controller = new AbortController();
    let pending = false;
    const update = () => {
      if (pending) return;
      pending = true;
      void readPerformance(filterQuery, controller.signal)
        .then(
          (result) => {
            if (!controller.signal.aborted) {
              setReport({ query: filterQuery, data: result });
              setScopeError("");
            }
          },
          (reason: unknown) => {
            if (!controller.signal.aborted) setScopeError(message(reason));
          },
        )
        .finally(() => {
          pending = false;
        });
    };
    update();
    const interval =
      visible && adaptive && !filterQuery
        ? window.setInterval(update, 30_000)
        : undefined;
    window.addEventListener("focus", update);
    return () => {
      controller.abort();
      window.clearInterval(interval);
      window.removeEventListener("focus", update);
    };
  }, [filterQuery, attempt, visible, adaptive]);

  useEffect(() => {
    if (waitingForScope) return;
    const controller = new AbortController();
    const signal = controller.signal;
    let pending = false;
    let prepared = false;
    async function update() {
      if (pending) return;
      pending = true;
      try {
        let result = await request<Dashboard>(`${api}?${query}`, { signal });
        if (group && !result.snapshot && !prepared && !signal.aborted) {
          setPreparingQuery(query);
          try {
            await request(`${api}/refresh`, {
              method: "POST",
              body: Object.fromEntries(new URLSearchParams(query)),
              signal,
              timeoutMs: 120_000,
            });
            prepared = true;
            result = await request<Dashboard>(`${api}?${query}`, { signal });
          } finally {
            if (!signal.aborted) setPreparingQuery(undefined);
          }
        }
        if (!signal.aborted) {
          setData({ query, data: result });
          setDashboardError("");
        }
      } catch (reason) {
        if (!signal.aborted) setDashboardError(message(reason));
      } finally {
        pending = false;
      }
    }
    void update();
    const interval =
      visible && adaptive ? window.setInterval(update, 15_000) : undefined;
    if (adaptive) window.addEventListener("focus", update);
    return () => {
      controller.abort();
      window.clearInterval(interval);
      window.removeEventListener("focus", update);
    };
  }, [query, group, attempt, visible, adaptive, waitingForScope]);

  useEffect(() => {
    if (!identity || adaptive) return;
    const controller = new AbortController();
    const signal = controller.signal;
    const failed = (reason: unknown) => {
      if (!signal.aborted) setError(message(reason));
    };
    void request<Detail>(`${api}/hypotheses/${identity}`, { signal }).then(
      (result) => setDetail({ id: identity, data: result }),
      failed,
    );
    void request<Record<string, Schema>>(`${api}/forms`, { signal }).then(
      setSchemas,
      failed,
    );
    return () => controller.abort();
  }, [identity, attempt, adaptive]);

  useEffect(() => {
    if (!reviewRecord || !selected || adaptive) return;
    document
      .getElementById(`review-${reviewRecord}`)
      ?.scrollIntoView({ block: "start" });
  }, [reviewRecord, selected, adaptive]);

  function address(
    target: View,
    fields: Record<string, string> = {},
    filters = scope,
  ) {
    const next = new URLSearchParams(filters);
    if (filters === scope && automatic && group) next.set("automatic", "true");
    if (target !== "Overview") next.set("view", target);
    for (const [key, value] of Object.entries(fields)) next.set(key, value);
    return next.size ? `${route}?${next}` : route;
  }
  function show(target: View, fields?: Record<string, string>) {
    setError("");
    navigate(address(target, fields));
  }
  async function save(
    path: string,
    body: unknown,
    after?: (result: [number, number]) => void,
  ) {
    setBusy(true);
    setError("");
    try {
      const result = await request<[number, number]>(api + path, {
        method: "POST",
        body,
        timeoutMs: 120_000,
      });
      after?.(result);
      setAttempt((value) => value + 1);
    } catch (reason) {
      setError(message(reason));
    } finally {
      setBusy(false);
    }
  }
  const linkHypothesis = (item: Hypothesis, target: View = "Hypotheses") => (
    <Button onClick={() => show(target, { hypothesis: String(item.id) })}>
      {item.proposal.statement}
    </Button>
  );
  const scopedHypotheses = dashboard?.hypotheses.filter(
    (item) =>
      item.in_scope ||
      dashboard.candidates.some((entry) => entry.hypothesis_id === item.id),
  );
  const hypothesisList = params.has("cohort")
    ? scopedHypotheses
    : dashboard?.hypotheses;
  const active = dashboard?.active ?? [];
  const records =
    selected && hypothesis ? selected.reviews[hypothesis.number] : undefined;
  const revisionPath = hypothesis
    ? `/hypotheses/${hypothesis.id}/${hypothesis.number}`
    : "";

  const isEvidenceDialog = view === "Hypotheses" && !validation;
  function backToFocus() {
    show(
      "Adaptive Card",
      identity
        ? { hypothesis: String(identity) }
        : candidateRule
          ? { candidate: candidateRule }
          : {},
    );
  }
  const closeDetails = backToFocus;
  const DetailsPanel = isEvidenceDialog ? ReportDialog : Card;
  const alternatives =
    dashboard?.hypotheses
      .filter((item) => item.id !== identity)
      .map((item) => ({ id: item.id, statement: item.proposal.statement })) ??
    [];
  const objective =
    candidate ??
    dashboard?.candidates.find((item) => item.hypothesis_id === identity);
  function saveHypothesis(
    body: Record<string, unknown>,
    useCandidate: boolean,
  ) {
    void save(
      identity ? revisionPath : "/hypotheses",
      {
        ...body,
        filters: Object.fromEntries(scope),
        ...(useCandidate && snapshot && objective
          ? { candidate_snapshot: snapshot.id, candidate_rule: objective.rule }
          : {}),
      },
      ([id]) => show("Hypotheses", { hypothesis: String(id) }),
    );
  }

  function reviewForm(
    event: FormEvent<HTMLFormElement>,
    path: string,
    decision: string,
  ) {
    event.preventDefault();
    const fields = new FormData(event.currentTarget);
    void save(path, {
      id: crypto.randomUUID(),
      reviewer: fields.get("reviewer"),
      rationale: fields.get("rationale"),
      decision,
    });
  }

  return (
    <section
      className={`performance weaknesses${adaptive ? " weakness-adaptive" : ""}`}
      aria-label="Weaknesses dashboard"
    >
      {view !== "Overview" && (
        <button
          className="performance-link weakness-link"
          onClick={() => {
            if (view === "Insights") show("Overview");
            else if (adaptive || (!identity && !candidateRule))
              show("Insights");
            else backToFocus();
          }}
        >
          {view === "Insights"
            ? "← Weaknesses"
            : adaptive || (!identity && !candidateRule)
              ? "← Back to insights"
              : "← Back to training focus"}
        </button>
      )}
      <div className="performance-heading">
        <PageHeader
          title={
            view === "Overview"
              ? "Weaknesses"
              : view === "Insights"
                ? "What your games reveal"
                : view === "Adaptive Card"
                  ? (hypothesis?.category.replace(/^./, (letter) =>
                      letter.toUpperCase(),
                    ) ?? "Tactical awareness")
                  : view
          }
          description={
            view === "Insights"
              ? "Understand the patterns behind your decisions."
              : view === "Adaptive Card"
                ? (hypothesis?.proposal.statement ?? candidate?.statement ?? "")
                : ""
          }
          headingRef={headingRef}
        />
        {(view === "Overview" || view === "Insights") && (
          <Filters
            params={filterValues}
            report={performance}
            apply={(filters) => {
              setError("");
              navigate(address(view, {}, filters));
            }}
          />
        )}
      </div>
      {(view === "Overview" || view === "Insights") && (
        <p className="weakness-scope" role="status">
          {automatic ? "Automatic scope" : "Selected scope"}
          {cohort && ` · ${cohortName(cohort)}`}
          {sourceGameCount !== undefined &&
            ` · ${sourceGameCount} source ${sourceGameCount === 1 ? "game" : "games"}`}
          {preparingQuery === query && !snapshot
            ? " · Preparing evidence…"
            : dashboard?.candidates.some((entry) => !entry.fresh)
              ? " · Evidence changed. Updating findings…"
              : snapshot &&
                  Object.values(
                    (snapshot.changes as Record<
                      string,
                      { status: string }[]
                    >) ?? {},
                  )
                    .flat()
                    .some((entry) => entry.status === "contradictory")
                ? " · New evidence conflicts with earlier findings. Review evidence history."
                : ""}
        </p>
      )}
      {(error || dashboardError || scopeError) && (
        <Card>
          <p role="alert">{error || dashboardError || scopeError}</p>
          <Button
            onClick={() => {
              setError("");
              setDashboardError("");
              setScopeError("");
              setAttempt((value) => value + 1);
            }}
          >
            Reload data
          </Button>
        </Card>
      )}
      {!dashboard && !error && !dashboardError && (
        <p role="status">Loading Weaknesses…</p>
      )}
      {dashboard && !waitingForScope && (
        <>
          {view === "Priorities" && (
            <Card>
              <h2>
                Active training priorities <small>{active.length} / 3</small>
              </h2>
              {!active.length && <p>No approved priorities.</p>}
              {active.map((slot) => {
                const item = dashboard.hypotheses.find(
                  (entry) => entry.id === slot.hypothesis_id,
                );
                return (
                  item && (
                    <p key={slot.slot}>
                      {linkHypothesis(item, "Priorities")} · {slot.level}
                    </p>
                  )
                );
              })}
            </Card>
          )}
          {adaptive && (
            <AdaptiveWeaknesses
              view={view}
              dashboard={dashboard}
              hypothesis={hypothesis}
              candidate={candidate}
              show={show}
              preparing={preparingQuery === query}
              insight={insight}
              positionLink={(finding) => (
                <EvidenceLink finding={finding} openGame={openGame} />
              )}
              history={
                (snapshot || hypothesis) && (
                  <details className="weakness-disclosure">
                    <summary>History and methodology</summary>
                    {hypothesis && (
                      <button
                        className="performance-link"
                        onClick={() =>
                          show("Hypotheses", {
                            hypothesis: String(hypothesis.id),
                          })
                        }
                      >
                        Open hypothesis history and evidence →
                      </button>
                    )}
                    {snapshot && (
                      <>
                        <p>Evidence snapshot recorded {snapshot.created_at}.</p>
                        <Provenance
                          title="Scope, analysis settings and coverage"
                          data={{
                            context: snapshot.context,
                            coverage: snapshot.coverage,
                          }}
                        />
                        <SnapshotComparison
                          key={`${query}:${snapshot.id}`}
                          snapshots={dashboard.snapshots}
                          openGame={openGame}
                        />
                      </>
                    )}
                  </details>
                )
              }
            />
          )}
          {view === "Skill Profile" && (
            <Card>
              <h2>Evidence coverage</h2>
              <p>
                Coverage describes the available observations. Calculation and
                strategy require qualitative review.
              </p>
              {snapshot && (
                <Provenance
                  title="Coverage by observation"
                  data={snapshot.coverage}
                />
              )}
            </Card>
          )}
          {view === "Hypotheses" && !identity && !candidateRule && editing && (
            <HypothesisEditor
              alternatives={alternatives}
              busy={busy}
              onSave={saveHypothesis}
              onCancel={() => show("Hypotheses")}
            />
          )}
          {view === "Hypotheses" && !identity && !candidateRule && !editing && (
            <>
              <Card>
                <div className="performance-spread">
                  <h2>Review candidates</h2>
                  <Button onClick={() => show("Hypotheses", { edit: "true" })}>
                    Create hypothesis
                  </Button>
                </div>
                {dashboard.candidates
                  .filter((item) => item.review_needed)
                  .map((item) => (
                    <p key={item.rule}>
                      <Button
                        onClick={() =>
                          show("Hypotheses", { candidate: item.rule })
                        }
                      >
                        {item.statement}
                      </Button>
                      {" · "}
                      {item.metric.errors} observed errors ·{" "}
                      {label(item.suggested_confidence)}
                    </p>
                  ))}
                {hypothesisList
                  ?.filter(
                    (item) =>
                      !item.confirmation_current && !item.proposal.archived,
                  )
                  .map((item) => (
                    <p key={item.id}>{linkHypothesis(item)}</p>
                  ))}
                {!dashboard.candidates.some((item) => item.review_needed) &&
                  !hypothesisList?.some(
                    (item) =>
                      !item.confirmation_current && !item.proposal.archived,
                  ) && <p>No review candidates in this scope.</p>}
              </Card>
              <Card>
                <h2>Confirmed training needs</h2>
                {hypothesisList
                  ?.filter((item) => item.confirmation_current)
                  .map((item) => (
                    <p key={item.id}>{linkHypothesis(item)}</p>
                  ))}
                {!hypothesisList?.some((item) => item.confirmation_current) && (
                  <p>No currently confirmed training needs in this scope.</p>
                )}
              </Card>
            </>
          )}
          {!adaptive && candidateRule && (
            <Card>
              {candidate ? (
                <>
                  <h2>{candidate.statement}</h2>
                  <p>
                    {label(candidate.suggested_confidence)}
                    {!candidate.fresh && " · Stale"}
                  </p>
                  <h3>Evidence and limitations</h3>
                  {candidate.limitations.map((item) => (
                    <p key={item}>{item}</p>
                  ))}
                  <Provenance
                    title="Observation metrics"
                    data={candidate.metric}
                  />
                  {candidate.findings.map((item) => (
                    <div key={`${item.game_id}:${item.ply}`}>
                      <p>
                        {item.error
                          ? "Supporting observation"
                          : "Counterexample"}{" "}
                        ·{" "}
                        {candidate.fresh ? (
                          <EvidenceLink finding={item} openGame={openGame} />
                        ) : (
                          "Historical position"
                        )}
                      </p>
                      <Provenance title="Position provenance" data={item} />
                    </div>
                  ))}
                  {candidate.hypothesis_id && (
                    <Button
                      onClick={() =>
                        show("Hypotheses", {
                          hypothesis: String(candidate.hypothesis_id),
                        })
                      }
                    >
                      Open persisted hypothesis
                    </Button>
                  )}
                  {candidate.hypothesis_proposal === "create" &&
                    snapshot &&
                    !editing && (
                      <Button
                        onClick={() =>
                          show("Hypotheses", {
                            candidate: candidate.rule,
                            edit: "true",
                          })
                        }
                      >
                        Review and save candidate
                      </Button>
                    )}
                  {candidate.hypothesis_id &&
                    candidate.fresh &&
                    candidate.hypothesis_proposal && (
                      <Button
                        onClick={() =>
                          show("Hypotheses", {
                            hypothesis: String(candidate.hypothesis_id),
                            edit: "true",
                          })
                        }
                      >
                        Review candidate revision
                      </Button>
                    )}
                </>
              ) : (
                <p>Candidate unavailable in this scope.</p>
              )}
            </Card>
          )}
          {editing &&
            candidate &&
            candidate.hypothesis_proposal === "create" &&
            snapshot && (
              <HypothesisEditor
                key={`${snapshot.id}:${candidate.rule}`}
                initial={{
                  category: "tactical awareness",
                  statement: candidate.statement,
                  methodology: label(candidate.rule),
                  rationale: candidate.training_action ?? "",
                  confidence: candidate.suggested_confidence,
                }}
                objectiveLabel="Include the observed errors and counterexamples in this snapshot"
                alternatives={alternatives}
                busy={busy}
                onSave={saveHypothesis}
                onCancel={() =>
                  show("Hypotheses", { candidate: candidate.rule })
                }
              />
            )}
          {showRevisionEditor && (
            <HypothesisEditor
              key={`${identity}:${hypothesis.number}`}
              revision
              initial={{
                category: hypothesis.category,
                ...hypothesis.proposal,
                alternatives: hypothesis.alternatives,
                evidence: hypothesis.evidence,
              }}
              objectiveLabel={
                objective?.fresh && objective.hypothesis_proposal
                  ? "Apply the current objective evidence to this revision"
                  : undefined
              }
              alternatives={alternatives}
              busy={busy}
              onSave={saveHypothesis}
              onCancel={() =>
                show("Hypotheses", { hypothesis: String(identity) })
              }
            />
          )}
          {!adaptive && identity && !selected && !error && (
            <p role="status">Loading hypothesis…</p>
          )}
          {showRevisionDetails && (
            <>
              <DetailsPanel
                title={hypothesis.proposal.statement}
                close={closeDetails}
              >
                {!isEvidenceDialog && (
                  <h2>
                    {validation
                      ? "Diagnostic validation"
                      : hypothesis.proposal.statement}
                  </h2>
                )}
                {validation && <p>{hypothesis.proposal.statement}</p>}
                <p>
                  Diagnostic confidence ·{" "}
                  {label(hypothesis.proposal.confidence)}
                  {hypothesis.proposal.confidence === "confirmed" &&
                    !hypothesis.confirmation_current &&
                    " (historical or stale)"}
                </p>
                <p>
                  Approved priority ·{" "}
                  {active.find((item) => item.hypothesis_id === identity)
                    ?.level ?? "None"}
                </p>
                <p>{hypothesis.proposal.rationale}</p>
                {view === "Hypotheses" && !validation && (
                  <>
                    <h3>Supporting evidence and counterevidence</h3>
                    {!hypothesis.evidence.length && (
                      <p>No evidence linked to this revision.</p>
                    )}
                    {hypothesis.evidence.map((item) => (
                      <div key={item.id}>
                        <p>
                          {item.role === "support"
                            ? "Support"
                            : "Counterevidence"}{" "}
                          · {item.source_status}
                          {!item.basis_current &&
                            " · Evidence basis out of date"}{" "}
                          ·{" "}
                          {item.source_status === "current" && (
                            <EvidenceLink
                              finding={item}
                              href={
                                item.snapshot.finding?.viewer ??
                                (item.snapshot.provenance?.run
                                  ? `/analysis/games/${item.game_id}?run=${item.snapshot.provenance.run}${item.ply ? `&ply=${item.ply}` : ""}`
                                  : undefined)
                              }
                              openGame={openGame}
                            />
                          )}
                        </p>
                        <Provenance
                          title="Evidence provenance"
                          data={item.snapshot}
                        />
                      </div>
                    ))}
                    <Provenance
                      title="Current observations and contradictions"
                      data={selected.reconciled}
                    />
                    <h3>Competing explanations</h3>
                    {hypothesis.alternatives.length ? (
                      hypothesis.alternatives.map((id) => (
                        <p key={id}>
                          <Button
                            onClick={() =>
                              show("Hypotheses", { hypothesis: String(id) })
                            }
                          >
                            {dashboard.hypotheses.find((item) => item.id === id)
                              ?.proposal.statement ??
                              "Open competing explanation"}
                          </Button>
                        </p>
                      ))
                    ) : (
                      <p>No competing explanations recorded.</p>
                    )}
                    <Button
                      onClick={() =>
                        show("Hypotheses", {
                          hypothesis: String(identity),
                          edit: "true",
                        })
                      }
                    >
                      Revise hypothesis
                    </Button>
                    <Provenance
                      title="Hypothesis revision history"
                      data={selected.history}
                    />
                    <Button
                      onClick={() =>
                        show("Hypotheses", {
                          hypothesis: String(identity),
                          review: "validation",
                        })
                      }
                    >
                      Diagnostic validation
                    </Button>{" "}
                    <Button
                      onClick={() =>
                        show("Priorities", { hypothesis: String(identity) })
                      }
                    >
                      Manage priority
                    </Button>{" "}
                    <Button
                      onClick={() =>
                        show("Effectiveness", {
                          hypothesis: String(identity),
                        })
                      }
                    >
                      Training effectiveness
                    </Button>
                  </>
                )}
              </DetailsPanel>
              {view === "Priorities" && (
                <Card>
                  <h2>Review proposals and decision history</h2>
                  {!selected.priorities.length && (
                    <p>No proposals or decisions for this hypothesis.</p>
                  )}
                  {selected.priorities.map((item) => (
                    <article key={item.id}>
                      <h3>{label(item.status)}</h3>
                      {item.content.request &&
                      typeof item.content.request === "object"
                        ? (() => {
                            const proposal = item.content.request as {
                              action: string;
                              level?: string;
                              rationale: string;
                              training_action?: string;
                            };
                            return (
                              <>
                                <p>
                                  {label(proposal.action)}
                                  {proposal.level && ` · ${proposal.level}`}
                                </p>
                                <p>{proposal.rationale}</p>
                                {proposal.training_action && (
                                  <p>{proposal.training_action}</p>
                                )}
                              </>
                            );
                          })()
                        : null}
                      <Provenance
                        title="Proposal rationale, evidence and limitations"
                        data={item.content}
                      />
                      {item.review && (
                        <Provenance
                          title="Recorded decision"
                          data={item.review}
                        />
                      )}
                      {["pending", "stale"].includes(item.status) && (
                        <form
                          className="weakness-form"
                          onSubmit={(event) =>
                            reviewForm(
                              event,
                              `/priorities/${item.id}`,
                              (
                                event.nativeEvent as SubmitEvent
                              ).submitter?.getAttribute("value") ?? "disagree",
                            )
                          }
                        >
                          <label>
                            Reviewer
                            <input name="reviewer" required />
                          </label>
                          <label>
                            Decision rationale
                            <textarea name="rationale" required />
                          </label>
                          <div>
                            <button
                              className="button"
                              type="submit"
                              value="disagree"
                              disabled={busy}
                            >
                              Reject proposal
                            </button>{" "}
                            <button
                              className="button"
                              type="submit"
                              value="agree"
                              disabled={
                                busy ||
                                item.status === "stale" ||
                                (active.length >= 3 &&
                                  (
                                    item.content.request as
                                      { action?: string } | undefined
                                  )?.action === "activate")
                              }
                            >
                              Approve proposal
                            </button>
                          </div>
                        </form>
                      )}
                    </article>
                  ))}
                  <h3>Prepare proposal</h3>
                  <form
                    className="weakness-form"
                    onSubmit={(event) => {
                      event.preventDefault();
                      const values = new FormData(event.currentTarget);
                      const action = values.get("action");
                      void save(
                        `${revisionPath}/priorities/${crypto.randomUUID()}${snapshot && dashboard.candidates.some((item) => item.hypothesis_id === identity && item.fresh) ? `?refresh_id=${snapshot.id}` : ""}`,
                        {
                          action,
                          level:
                            action === "retire" ? null : values.get("level"),
                          rationale: values.get("rationale"),
                          training_action:
                            values.get("training_action") || null,
                        },
                      );
                    }}
                  >
                    <label>
                      Change
                      <select name="action">
                        {active.some(
                          (item) => item.hypothesis_id === identity,
                        ) ? (
                          <>
                            <option value="modify">Modify</option>
                            <option value="retire">Retire</option>
                          </>
                        ) : (
                          <option value="activate">Activate</option>
                        )}
                      </select>
                    </label>
                    <label>
                      Proposed level
                      <select name="level" defaultValue="">
                        <option value="">Select a level</option>
                        <option>high</option>
                        <option>medium</option>
                        <option>low</option>
                      </select>
                    </label>
                    <label>
                      Training action
                      <input name="training_action" />
                    </label>
                    <label>
                      Proposal rationale
                      <textarea name="rationale" required />
                    </label>
                    <Button type="submit" disabled={busy}>
                      Prepare proposal
                    </Button>
                  </form>
                </Card>
              )}
              {(validation || view === "Effectiveness") && (
                <Card key={`${identity}:${hypothesis.number}:${validation}`}>
                  <h2>
                    {validation
                      ? "Diagnostic protocol and independent roster"
                      : "Intervention definition"}
                  </h2>
                  <p>
                    {validation
                      ? "Set the criteria and freeze independent samples before recording measurements."
                      : "Define the method, dose, review conditions and separate transfer criteria."}
                  </p>
                  {!validation &&
                    !hypothesis.workflow?.can_start_intervention && (
                      <p>
                        A new intervention requires a probable hypothesis with
                        unresolved diagnosis or a current confirmed training
                        need, with current evidence.
                      </p>
                    )}
                  {(validation ||
                    hypothesis.workflow?.can_start_intervention) &&
                    schemas[
                      validation ? "ValidationProtocol" : "Intervention"
                    ] && (
                      <details open={editing || undefined}>
                        <summary>
                          {validation
                            ? "Define protocol"
                            : "Define intervention"}
                        </summary>
                        <ProtocolForm
                          key={
                            records?.[
                              validation
                                ? "diagnostic_validation"
                                : "training_intervention"
                            ].length
                          }
                          schema={
                            schemas[
                              validation ? "ValidationProtocol" : "Intervention"
                            ]
                          }
                          label={
                            validation
                              ? "Freeze protocol"
                              : "Record approved intervention"
                          }
                          context={{
                            kind: validation ? "validation" : "intervention",
                          }}
                          rosterPath={`${revisionPath}/roster`}
                          disabled={busy}
                          submit={(body, operationId) =>
                            void save(
                              `${revisionPath}/${validation ? "validation" : "intervention"}/${operationId}`,
                              body,
                            )
                          }
                        />
                      </details>
                    )}
                  <h2>
                    {validation
                      ? "Validation review history"
                      : "Effectiveness review history"}
                  </h2>
                  {!records?.[
                    validation
                      ? "diagnostic_validation"
                      : "training_intervention"
                  ].length && <p>No reviews for this revision.</p>}
                  {Object.entries(selected.reviews).flatMap(
                    ([number, groups]) =>
                      groups[
                        validation
                          ? "diagnostic_validation"
                          : "training_intervention"
                      ].map((item) => (
                        <article key={item.id} id={`review-${item.id}`}>
                          <h3>
                            {label(item.outcome)} · Revision {number}
                          </h3>
                          <p>
                            {item.created_at}
                            {!item.sources_current && " · Stale evidence"}
                            {!item.hypothesis_current &&
                              " · Historical revision"}
                          </p>
                          {item.definition.protocol && (
                            <dl className="weakness-facts">
                              {Object.entries(
                                validation
                                  ? {
                                      "Observed behavior":
                                        item.definition.protocol.criterion
                                          ?.behavior,
                                      "Eligible opportunity":
                                        item.definition.protocol.criterion
                                          ?.opportunity,
                                      "Measurement unit":
                                        item.definition.protocol.criterion
                                          ?.unit,
                                    }
                                  : {
                                      Objective:
                                        item.definition.protocol.objective,
                                      Method: item.definition.protocol.method,
                                      Resource:
                                        item.definition.protocol.resource,
                                      Dose: item.definition.protocol.dose,
                                      "Review conditions":
                                        item.definition.protocol
                                          .review_conditions,
                                    },
                              )
                                .filter(([, value]) => value)
                                .map(([field, value]) => (
                                  <div key={field}>
                                    <dt>{field}</dt>
                                    <dd>{value}</dd>
                                  </div>
                                ))}
                            </dl>
                          )}
                          {item.definition.samples?.length ? (
                            <details>
                              <summary>
                                Frozen roster · {item.definition.samples.length}{" "}
                                positions
                              </summary>
                              <ul>
                                {item.definition.samples.map(
                                  (sample, index) => (
                                    <li key={sample.id}>
                                      {label(sample.arm)} ·{" "}
                                      {sample.provenance ??
                                        `Position ${index + 1}`}
                                      {item.sources_current &&
                                      sample.game_id &&
                                      sample.ply ? (
                                        <>
                                          {" · "}
                                          <EvidenceLink
                                            openGame={openGame}
                                            finding={{
                                              game_id: sample.game_id,
                                              ply: sample.ply,
                                            }}
                                          />
                                        </>
                                      ) : null}
                                    </li>
                                  ),
                                )}
                              </ul>
                            </details>
                          ) : null}
                          <Provenance
                            title="Protocol, roster and provenance"
                            data={item.definition}
                          />
                          {!validation && (
                            <div className="weakness-grid">
                              <div>
                                <h4>Practice improvement</h4>
                                {item.assessment?.practice ? (
                                  <Provenance
                                    title={label(
                                      String(item.assessment.practice.finding),
                                    )}
                                    data={item.assessment.practice}
                                  />
                                ) : (
                                  <p>No practice review.</p>
                                )}
                              </div>
                              <div>
                                <h4>Real-game transfer</h4>
                                {item.assessment?.real_game_transfer ? (
                                  <Provenance
                                    title={label(
                                      String(
                                        item.assessment.real_game_transfer
                                          .finding,
                                      ),
                                    )}
                                    data={item.assessment.real_game_transfer}
                                  />
                                ) : (
                                  <p>No transfer review.</p>
                                )}
                              </div>
                            </div>
                          )}
                          {validation &&
                            item.outcome === "supported" &&
                            item.sources_current &&
                            item.hypothesis_current && (
                              <Button
                                disabled={busy}
                                onClick={() =>
                                  void save(
                                    `${revisionPath}/confirm/${item.id}`,
                                    {},
                                  )
                                }
                              >
                                Confirm training need
                              </Button>
                            )}
                          {validation &&
                            Boolean(item.assessment?.measurement) && (
                              <AssessmentSummary
                                assessment={
                                  item.assessment as unknown as Assessment
                                }
                              />
                            )}
                          {item.assessment ? (
                            <Provenance
                              title="Recorded measurements, integrity and decision"
                              data={item.assessment}
                            />
                          ) : (
                            schemas[
                              validation
                                ? "ValidationReview"
                                : "InterventionReview"
                            ] && (
                              <details
                                open={reviewRecord === item.id || undefined}
                              >
                                <summary>
                                  Record measurements and review
                                </summary>
                                <ProtocolForm
                                  schema={
                                    schemas[
                                      validation
                                        ? "ValidationReview"
                                        : "InterventionReview"
                                    ]
                                  }
                                  label="Record review"
                                  context={{
                                    kind: validation
                                      ? "validation"
                                      : "intervention",
                                    review: true,
                                    samples: item.definition.samples,
                                    counterevidence: selected.history
                                      .find(
                                        (row) => row.number === Number(number),
                                      )
                                      ?.evidence.filter(
                                        (entry) => entry.role === "counter",
                                      )
                                      .map((entry, index) => ({
                                        id: entry.id,
                                        label: `Counterexample ${index + 1} · ply ${entry.ply} · ${entry.source_status}`,
                                      })),
                                    competing: item.definition.competing?.map(
                                      ([id], index) => ({
                                        id,
                                        label:
                                          dashboard.hypotheses.find(
                                            (entry) => entry.id === id,
                                          )?.proposal.statement ??
                                          `Competing explanation ${index + 1}`,
                                      }),
                                    ),
                                  }}
                                  previewPath={
                                    validation
                                      ? `/validation/${item.id}/preview`
                                      : undefined
                                  }
                                  disabled={busy}
                                  submit={(body) =>
                                    void save(
                                      `/${validation ? "validation" : "intervention"}/${item.id}`,
                                      body,
                                    )
                                  }
                                />
                              </details>
                            )
                          )}
                        </article>
                      )),
                  )}
                </Card>
              )}
            </>
          )}
          {(view === "Priorities" || view === "Effectiveness") && !identity && (
            <Card>
              <h2>
                {view === "Priorities"
                  ? "Choose a hypothesis to review priorities"
                  : "Training interventions"}
              </h2>
              {!dashboard.hypotheses.length && (
                <p>No persisted hypotheses to review.</p>
              )}
              {dashboard.hypotheses.map((item) => (
                <p key={item.id}>{linkHypothesis(item, view)}</p>
              ))}
              {view === "Effectiveness" && (
                <div className="weakness-grid">
                  <div>
                    <h3>Practice improvement</h3>
                    <p>Select a hypothesis to review practice evidence.</p>
                  </div>
                  <div>
                    <h3>Real-game transfer</h3>
                    <p>Select a hypothesis to review real-game evidence.</p>
                  </div>
                </div>
              )}
            </Card>
          )}
        </>
      )}
    </section>
  );
}
