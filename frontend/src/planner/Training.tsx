import { useEffect, useRef, useState } from "react";
import { listResources, type Resource } from "../library/resources";
import { Icon } from "../ui/Icon";
import { Button, Card, LoadingState } from "../ui/components";
import { PlanImport } from "./PlanImport";
import { PlanEditor } from "./PlanEditor";
import { Templates } from "./Templates";
import { ProgramStatus, programDate } from "./trainingPresentation";
import "./training.css";
import {
  asPlan,
  errorText,
  plannerRequest,
  type PlannerContext,
  type SavedPlan,
  type Template,
} from "./plans";

type Data = {
  context: PlannerContext;
  plans: SavedPlan[];
  templates: Template[];
  resources: Resource[];
};

export function Training({ exerciseId }: { exerciseId?: string | null }) {
  const [data, setData] = useState<Data>();
  const [attempt, setAttempt] = useState(0);
  const [view, setView] = useState<"programs" | "templates">(
    exerciseId ? "templates" : "programs",
  );
  const [importOpen, setImportOpen] = useState(false);
  const [editorId, setEditorId] = useState<string | null>();
  const [showArchived, setShowArchived] = useState(false);
  const [archive, setArchive] = useState<SavedPlan>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const focusReturn = useRef<string | null>(null);
  const programs = useRef<HTMLDivElement>(null);
  const archiveHeading = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    if (archive) archiveHeading.current?.focus();
    else if (!importOpen && editorId === undefined && focusReturn.current) {
      const area = programs.current;
      const trigger = area?.querySelector<HTMLElement>(
        `[id="${CSS.escape(focusReturn.current)}"]`,
      );
      (trigger ?? area?.querySelector<HTMLElement>("h2"))?.focus();
      focusReturn.current = null;
    }
  }, [archive, editorId, importOpen]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    void Promise.all([
      plannerRequest<PlannerContext>("/context", undefined, signal),
      plannerRequest<SavedPlan[]>("/plans", undefined, signal),
      plannerRequest<Template[]>("/templates", undefined, signal),
      listResources(false, signal),
      listResources(true, signal),
    ]).then(
      ([context, plans, templates, active, archived]) => {
        if (!signal.aborted)
          setData({
            context,
            plans,
            templates,
            resources: [...active, ...archived],
          });
      },
      (failure) => {
        if (!signal.aborted) setError(errorText(failure));
      },
    );
    return () => controller.abort();
  }, [attempt]);

  function updatePlan(plan: SavedPlan) {
    setData(
      (current) =>
        current && {
          ...current,
          plans: [...current.plans.filter(({ id }) => id !== plan.id), plan],
        },
    );
  }

  async function changeStatus(plan: SavedPlan, status: SavedPlan["status"]) {
    setBusy(true);
    setError("");
    try {
      updatePlan(
        await plannerRequest<SavedPlan>(`/plans/${plan.id}`, {
          method: "PUT",
          body: { ...asPlan(plan), revision: plan.revision, status },
        }),
      );
      setArchive(undefined);
    } catch (failure) {
      setError(errorText(failure));
    } finally {
      setBusy(false);
    }
  }

  function reload() {
    setData(undefined);
    setError("");
    setAttempt((value) => value + 1);
  }

  if (!data)
    return (
      <Card>
        {error ? (
          <div className="planner-stack">
            <p role="alert" className="field-error">
              {error}
            </p>
            <div>
              <Button onClick={reload}>Retry loading planner</Button>
            </div>
          </div>
        ) : (
          <LoadingState label="Loading training planner…" />
        )}
      </Card>
    );

  if (importOpen)
    return (
      <PlanImport
        onCancel={() => setImportOpen(false)}
        onSaved={(plan) => {
          updatePlan(plan);
          setEditorId(plan.id);
          setImportOpen(false);
          setAttempt((value) => value + 1);
        }}
      />
    );

  if (editorId !== undefined)
    return (
      <PlanEditor
        saved={data.plans.find(({ id }) => id === editorId)}
        context={data.context}
        resources={data.resources}
        templates={data.templates}
        onSaved={(plan) => {
          updatePlan(plan);
          setEditorId(plan.id);
        }}
        onClose={() => setEditorId(undefined)}
      />
    );

  return (
    <div className="training-stack">
      <div
        className="training-tabs"
        role="group"
        aria-label="Training workspace"
      >
        <Button
          aria-pressed={view === "programs"}
          onClick={() => setView("programs")}
        >
          Programs
        </Button>
        <Button
          aria-pressed={view === "templates"}
          onClick={() => setView("templates")}
        >
          Exercise templates
        </Button>
      </div>
      {view === "templates" ? (
        <Templates
          templates={data.templates}
          exerciseId={exerciseId}
          resources={data.resources}
          onChange={(templates) => setData({ ...data, templates })}
        />
      ) : (
        <div ref={programs}>
          <Card className="training-card">
            <div className="training-toolbar">
              <h2 className="training-heading" tabIndex={-1}>
                <Icon name="library" /> Training programs
              </h2>
              <div className="planner-actions">
                <div
                  className="planner-actions"
                  role="group"
                  aria-label="Plan interchange"
                >
                  <a
                    className="button"
                    href="/api/planner/training-context"
                    download
                  >
                    Export Training Context
                  </a>
                  <Button
                    id="training-import"
                    disabled={Boolean(archive)}
                    onClick={() => {
                      setError("");
                      focusReturn.current = "training-import";
                      setImportOpen(true);
                    }}
                  >
                    Import Training Plan
                  </Button>
                </div>
                <Button
                  variant="primary"
                  id="training-create"
                  disabled={Boolean(archive)}
                  onClick={() => {
                    setError("");
                    focusReturn.current = "training-create";
                    setEditorId(null);
                  }}
                >
                  <span aria-hidden="true">+</span> Create Training Plan
                </Button>
              </div>
            </div>
            <label className="planner-check">
              <input
                type="checkbox"
                checked={showArchived}
                disabled={Boolean(archive)}
                onChange={(event) => setShowArchived(event.target.checked)}
              />{" "}
              Show archived plans
            </label>
            {error && (
              <p role="alert" className="training-notice" data-tone="error">
                {error}
              </p>
            )}
            {archive && (
              <div className="training-stack training-notice">
                <h3 ref={archiveHeading} tabIndex={-1}>
                  Archive {archive.name}?
                </h3>
                <p>Its saved plan will remain available to view.</p>
                <div className="planner-actions">
                  <Button
                    variant="destructive"
                    disabled={busy}
                    onClick={() => void changeStatus(archive, "archived")}
                  >
                    Confirm plan archive
                  </Button>
                  <Button
                    disabled={busy}
                    onClick={() => {
                      setArchive(undefined);
                      setError("");
                    }}
                  >
                    Cancel archive
                  </Button>
                </div>
              </div>
            )}
            <ul className="training-stack" role="list">
              {[...data.plans]
                .filter((plan) => (plan.status === "archived") === showArchived)
                .sort(
                  (a, b) =>
                    a.status.localeCompare(b.status) ||
                    a.name.localeCompare(b.name),
                )
                .map((plan) => (
                  <li
                    key={plan.id}
                    className="training-program"
                    data-status={plan.status}
                  >
                    <h3 className="training-program-title">
                      <span>{plan.name}</span>{" "}
                      <ProgramStatus status={plan.status} />
                    </h3>
                    <div className="training-meta">
                      <span>
                        <Icon name="calendar" /> {programDate(plan.starts_on)} –{" "}
                        {programDate(plan.ends_on)}
                      </span>
                      {plan.campaign_goal && (
                        <span>
                          <Icon name="flag" /> {plan.campaign_goal}
                        </span>
                      )}
                    </div>
                    {plan.objective && <p>{plan.objective}</p>}
                    {plan.warnings.length > 0 && (
                      <p className="field-error">
                        Review{" "}
                        {new Set(plan.warnings.map(({ day }) => day)).size}{" "}
                        affected mission dates.
                      </p>
                    )}
                    <div className="planner-actions">
                      <Button
                        id={`training-edit-${plan.id}`}
                        variant={
                          plan.status === "active" ? "primary" : "secondary"
                        }
                        disabled={busy || Boolean(archive)}
                        onClick={() => {
                          setError("");
                          focusReturn.current = `training-edit-${plan.id}`;
                          setEditorId(plan.id);
                        }}
                        aria-label={`${showArchived ? "View" : "Edit"} plan ${plan.name}`}
                      >
                        {showArchived ? "View" : "Edit"}
                      </Button>
                      {!showArchived && (
                        <>
                          <Button
                            disabled={busy || Boolean(archive)}
                            onClick={() =>
                              void changeStatus(
                                plan,
                                plan.status === "active"
                                  ? "inactive"
                                  : "active",
                              )
                            }
                          >
                            {plan.status === "active"
                              ? "Deactivate"
                              : "Activate"}
                          </Button>
                          <Button
                            id={`training-archive-${plan.id}`}
                            className="training-subtle"
                            disabled={busy || Boolean(archive)}
                            onClick={() => {
                              setError("");
                              focusReturn.current = `training-archive-${plan.id}`;
                              setArchive(plan);
                            }}
                            aria-label={`Archive plan ${plan.name}`}
                          >
                            Archive
                          </Button>
                        </>
                      )}
                    </div>
                  </li>
                ))}
            </ul>
            {!data.plans.some(
              (plan) => (plan.status === "archived") === showArchived,
            ) && (
              <p className="field-note">
                {showArchived
                  ? "No archived training plans."
                  : "Create a training plan to schedule your first mission."}
              </p>
            )}
          </Card>
        </div>
      )}
    </div>
  );
}
