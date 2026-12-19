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
import { SnapshotComparison } from "./SnapshotComparison";
import "./weaknesses.css";

const route = "/analysis/weaknesses";
const api = "/api/analysis/weaknesses";
const views = [
  "Overview",
  "Hypotheses",
  "Skill Profile",
  "Priorities",
  "Effectiveness",
] as const;
type View = (typeof views)[number];
type Json = Record<string, unknown>;
interface Finding {
  game_id: string;
  ply: number;
  viewer?: string;
  error?: boolean;
}
interface Metric {
  errors?: number;
  known?: number;
  unknown?: number;
  unit?: string;
  supported?: boolean;
}
interface Candidate {
  rule: string;
  statement: string;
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
interface Hypothesis extends Revision {
  id: number;
  category: string;
  in_scope?: boolean;
}
interface Dashboard {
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
  for (const key of ["view", "hypothesis", "candidate", "review", "edit"])
    params.delete(key);
  const query = params.toString();
  const [report, setReport] = useState<{ query: string; data: Report }>();
  const [data, setData] = useState<{ query: string; data: Dashboard }>();
  const [detail, setDetail] = useState<{ id: number; data: Detail }>();
  const [schemas, setSchemas] = useState<Record<string, Schema>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const dashboard = data?.query === query ? data.data : undefined;
  const performance = report?.query === query ? report.data : undefined;
  const selected = detail?.id === identity ? detail?.data : undefined;
  const hypothesis = dashboard?.hypotheses.find((item) => item.id === identity);
  const candidate = dashboard?.candidates.find(
    (item) => item.rule === candidateRule,
  );
  const snapshot = dashboard?.snapshot;
  const cohort = performance?.cohorts[params.get("cohort") ?? ""];
  const changes = snapshot?.changes as
    Record<string, { status: string }[]> | undefined;
  const contradictory = Object.values(changes ?? {})
    .flat()
    .filter((item) => item.status === "contradictory").length;

  useEffect(() => {
    const controller = new AbortController();
    const signal = controller.signal;
    const failed = (reason: unknown) => {
      if (!signal.aborted) setError(message(reason));
    };
    void readPerformance(query, signal).then(
      (result) => setReport({ query, data: result }),
      failed,
    );
    void request<Dashboard>(`${api}?${query}`, { signal }).then(
      (result) => setData({ query, data: result }),
      failed,
    );
    return () => controller.abort();
  }, [query, attempt]);
  useEffect(() => {
    if (!identity) return;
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
  }, [identity, attempt]);

  function address(
    target: View,
    fields: Record<string, string> = {},
    filters = params,
  ) {
    const next = new URLSearchParams(filters);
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
  const closeDetails = () => show("Hypotheses");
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
        filters: Object.fromEntries(params),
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
      className="performance weaknesses"
      aria-label="Weaknesses dashboard"
    >
      <div className="performance-heading">
        <PageHeader
          title="Weaknesses"
          description="Review game evidence and decide what to train."
          headingRef={headingRef}
        />
        <Filters
          params={params}
          report={performance}
          apply={(filters) => {
            setError("");
            navigate(address(view, {}, filters));
          }}
        />
      </div>
      <nav className="weakness-tabs" aria-label="Weaknesses views">
        {views.map((tab) => (
          <a
            key={tab}
            href={address(tab)}
            aria-current={tab === view ? "page" : undefined}
            onClick={(event) => {
              if (
                !event.ctrlKey &&
                !event.metaKey &&
                !event.shiftKey &&
                !event.altKey
              ) {
                event.preventDefault();
                show(tab);
              }
            }}
          >
            {tab}
          </a>
        ))}
      </nav>
      {error && (
        <Card>
          <p role="alert">{error}</p>
          <Button
            onClick={() => {
              setError("");
              setAttempt((value) => value + 1);
            }}
          >
            Reload data
          </Button>
        </Card>
      )}
      {!dashboard && !error && <p role="status">Loading Weaknesses…</p>}
      {dashboard && (
        <>
          {(view === "Overview" || view === "Priorities") && (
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
              {view === "Overview" && (
                <Button onClick={() => show("Hypotheses")}>
                  Review hypotheses
                </Button>
              )}
            </Card>
          )}
          {(view === "Overview" ||
            view === "Hypotheses" ||
            view === "Skill Profile") &&
            !identity &&
            !candidateRule && (
              <Card>
                <div className="performance-spread">
                  <div>
                    <h2>Observation scope</h2>
                    {snapshot ? (
                      <p>
                        {cohort ? cohortName(cohort) : "Selected game group"} ·{" "}
                        {snapshot.created_at}
                      </p>
                    ) : (
                      <p>
                        {params.has("cohort")
                          ? "No evidence snapshot for these filters."
                          : "Choose a compatible game group in Filters to review observations."}
                      </p>
                    )}
                    {dashboard.candidates.some((item) => !item.fresh) && (
                      <p role="status">
                        Evidence has changed. Refresh the scope before using
                        these observations.
                      </p>
                    )}
                  </div>
                  {params.has("cohort") && (
                    <Button
                      disabled={busy}
                      onClick={() => {
                        const filters = Object.fromEntries(params);
                        void save("/refresh", filters);
                      }}
                    >
                      {busy ? "Refreshing…" : "Refresh evidence"}
                    </Button>
                  )}
                </div>
                {snapshot && (
                  <Provenance
                    title="Scope provenance and previous snapshots"
                    data={{
                      context: snapshot.context,
                      coverage: snapshot.coverage,
                      history: dashboard.snapshots,
                    }}
                  />
                )}
              </Card>
            )}
          {view === "Overview" && (
            <>
              {snapshot && (
                <div className="weakness-grid">
                  <Card>
                    <h2>Source games</h2>
                    <strong>{Object.keys(snapshot.sources).length}</strong>
                  </Card>
                  {Object.entries(snapshot.metrics)
                    .filter(
                      ([key]) => key === "conversion" || key.includes("mate"),
                    )
                    .map(([key, metric]) => (
                      <Card key={key}>
                        <h2>
                          {key === "conversion"
                            ? "Conversion failures"
                            : label(key)}
                        </h2>
                        <strong>{metric.errors ?? "Unavailable"}</strong>
                        {metric.known !== undefined && (
                          <p>
                            {metric.known}{" "}
                            {metric.unit === "game" ? "games" : "decisions"}{" "}
                            with known outcomes · {metric.unknown} unknown
                          </p>
                        )}
                        {metric.supported === false && (
                          <p>Insufficient evidence</p>
                        )}
                        <Provenance title="Units and coverage" data={metric} />
                      </Card>
                    ))}
                </div>
              )}
              <Card>
                <h2>Evidence requiring review</h2>
                <p>
                  {
                    dashboard.candidates.filter((item) => item.review_needed)
                      .length
                  }{" "}
                  objective candidates in this scope.
                </p>
                {contradictory > 0 && (
                  <p role="status">
                    {contradictory} contradictory observations in this refresh.
                  </p>
                )}
                {snapshot?.changes !== undefined && (
                  <Provenance
                    title="Changes and contradictions"
                    data={snapshot.changes}
                  />
                )}
              </Card>
              {dashboard.snapshots.length > 0 && (
                <SnapshotComparison
                  key={`${query}:${snapshot?.id}`}
                  snapshots={dashboard.snapshots}
                  openGame={openGame}
                />
              )}
              <Card>
                <h2>Training effectiveness</h2>
                <Button onClick={() => show("Effectiveness")}>
                  Review effectiveness
                </Button>
              </Card>
            </>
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
          {candidateRule && (
            <Card>
              <Button onClick={() => show("Hypotheses")}>
                Back to hypotheses
              </Button>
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
                initial={{
                  category: "tactical awareness",
                  statement: candidate.statement,
                  methodology: label(candidate.rule),
                  rationale: "",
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
          {editing && hypothesis && selected && (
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
          {identity && !selected && !error && (
            <p role="status">Loading hypothesis…</p>
          )}
          {identity && hypothesis && selected && !editing && (
            <>
              <DetailsPanel
                title={hypothesis.proposal.statement}
                close={closeDetails}
              >
                <Button onClick={() => show(view)}>
                  Back to {view.toLowerCase()}
                </Button>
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
                        show("Effectiveness", { hypothesis: String(identity) })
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
                  {schemas[
                    validation ? "ValidationProtocol" : "Intervention"
                  ] && (
                    <details>
                      <summary>
                        {validation ? "Define protocol" : "Define intervention"}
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
                        <article key={item.id}>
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
                              <details>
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
