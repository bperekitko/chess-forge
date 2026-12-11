import { useCallback, useRef, useState } from "react";
import { RequestError } from "../game-sources/api";
import { SourceDialog } from "../game-sources/shared";
import { Button } from "../ui/components";
import {
  activeBenchmark,
  engineRequest,
  structuredFault,
  type AnalysisResult,
  type BenchmarkJob,
  type EngineJob,
  type Fault,
  type Preset,
  type Profile,
  type ResourceStatus,
  type Values,
} from "./api";
import { BenchmarkPanel } from "./BenchmarkPanel";
import { analysisActive, DiagnosticsPanel } from "./DiagnosticsPanel";
import { EngineManagement } from "./EngineManagement";
import { HardwarePanel } from "./HardwarePanel";
import { ProfilePanel, profileDraft, type Draft } from "./ProfilePanel";
import {
  readDiagnostics,
  useDocumentVisible,
  useEngineQueries,
  usePolling,
} from "./queries";
import type { Area, Confirmation } from "./shared";
import "./engines.css";

export function EngineSettings() {
  const visible = useDocumentVisible();
  const { engine, hardware, resources, benchmark, diagnostics, history } =
    useEngineQueries(visible);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [confirmation, setConfirmation] = useState<Confirmation>();
  const [pending, setPending] = useState<Area>();
  const mutation = useRef(false);
  const [faults, setFaults] = useState<Partial<Record<Area, Fault>>>({});
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [cancelling, setCancelling] = useState<"benchmark" | "diagnostics">();
  const cancellingRef = useRef(false);
  const engineJob = engine.data?.job;
  const benchmarkJob = benchmark.data;
  const operationId = engineJob?.id;
  const engineRunning = engineJob?.status === "running";
  const benchmarkRunning = benchmarkJob?.status === "running";
  const diagnosisRunning = analysisActive(diagnostics.data?.state);
  const selected = engine.data?.selected;
  const available = selected?.status === "available";
  const busy = Boolean(
    pending ||
    engineRunning ||
    benchmarkRunning ||
    diagnosisRunning ||
    !engine.data ||
    benchmark.data === undefined ||
    !diagnostics.data ||
    engine.error ||
    benchmark.error ||
    diagnostics.error,
  );

  const setFault = useCallback((area: Area, fault?: Fault) => {
    setFaults((previous) => ({ ...previous, [area]: fault }));
  }, []);

  const { refresh: refreshEngine, setData: setEngine } = engine;
  const { refresh: refreshHardware } = hardware;
  const { refresh: refreshResources, setData: setResources } = resources;
  const { refresh: refreshHistory } = history;
  const { refresh: refreshBenchmark, setData: setBenchmark } = benchmark;
  const { refresh: refreshDiagnostics, setData: setDiagnostics } = diagnostics;

  const refreshContext = useCallback(() => {
    void refreshEngine();
    void refreshDiagnostics();
    void refreshResources();
    void refreshHistory();
  }, [refreshEngine, refreshDiagnostics, refreshResources, refreshHistory]);

  const pollEngine = useCallback(
    async (signal: AbortSignal) => {
      if (!operationId) return;
      try {
        const job = await engineRequest<EngineJob>(
          `/operations/${operationId}`,
          { signal },
        );
        if (signal.aborted) return;
        setEngine((previous) => (previous ? { ...previous, job } : previous));
        setFault("engine");
        if (job.status !== "running") refreshContext();
      } catch (error) {
        if (signal.aborted) return;
        if (error instanceof RequestError && error.status === 404)
          void refreshEngine();
        else setFault("engine", structuredFault(error));
      }
    },
    [operationId, setEngine, refreshContext, refreshEngine, setFault],
  );

  const pollBenchmark = useCallback(
    async (signal: AbortSignal) => {
      try {
        const job = await activeBenchmark(signal);
        if (signal.aborted) return;
        setBenchmark(job);
        setFault("benchmark");
        if (job?.status !== "running") refreshContext();
      } catch (error) {
        if (!signal.aborted) setFault("benchmark", structuredFault(error));
      }
    },
    [setBenchmark, refreshContext, setFault],
  );

  const pollDiagnosis = useCallback(
    async (signal: AbortSignal) => {
      try {
        const data = await readDiagnostics(signal);
        if (!signal.aborted) setDiagnostics(data);
      } catch (error) {
        if (!signal.aborted) setFault("diagnostics", structuredFault(error));
      }
    },
    [setDiagnostics, setFault],
  );

  usePolling(visible && engineRunning, pollEngine);
  usePolling(visible && benchmarkRunning, pollBenchmark);
  usePolling(
    visible && (diagnosisRunning || pending === "diagnostics"),
    pollDiagnosis,
  );

  async function runMutation(area: Area, apply: () => Promise<void>) {
    if (busy || mutation.current) return;
    mutation.current = true;
    setPending(area);
    setFault(area);
    try {
      await apply();
    } catch (error) {
      setFault(area, structuredFault(error));
      // Re-read local state before offering another write after a conflict or interrupted response.
      refreshContext();
      void refreshBenchmark();
    } finally {
      mutation.current = false;
      setPending(undefined);
    }
  }

  async function applyProfile(profile: Profile, values?: Values) {
    const saved = await engineRequest<ResourceStatus>("/resources", {
      method: "PUT",
      body: { profile, ...values, confirmed: true },
    });
    setResources(saved);
    setDraft(null);
    void refreshDiagnostics();
    void refreshHistory();
  }

  async function startBenchmark() {
    const job = await engineRequest<BenchmarkJob>("/benchmarks", {
      method: "POST",
      body: { confirmed: true },
    });
    setBenchmark(job);
  }

  function runAnalysis(fen: string) {
    void runMutation("diagnostics", async () => {
      setResult(null);
      try {
        setResult(
          await engineRequest<AnalysisResult>("/analysis", {
            method: "POST",
            body: { fen, limits: { depth: 6, time_ms: 3000 }, multipv: 1 },
            timeoutMs: 25_000,
          }),
        );
      } catch (error) {
        if (!(error instanceof RequestError && error.code === "cancelled"))
          throw error;
      } finally {
        void refreshDiagnostics();
        void refreshResources();
      }
    });
  }

  async function cancel(area: "benchmark" | "diagnostics") {
    if (cancellingRef.current) return;
    cancellingRef.current = true;
    setCancelling(area);
    setFault(area);
    try {
      await engineRequest(
        area === "benchmark" ? "/benchmarks/active" : "/analysis",
        { method: "DELETE" },
      );
    } catch (error) {
      setFault(area, structuredFault(error));
    } finally {
      if (area === "benchmark") {
        await refreshBenchmark();
        refreshContext();
      } else {
        await refreshDiagnostics();
      }
      cancellingRef.current = false;
      setCancelling(undefined);
    }
  }

  function stageRecommendation(profile: Preset) {
    setDraft(profileDraft(profile, resources.data?.saved_custom));
    document.getElementById("engine-profile-heading")?.focus();
  }

  function applyConfirmation() {
    if (!confirmation || busy) return;
    setConfirmation(undefined);
    void runMutation(confirmation.area, confirmation.apply);
    requestAnimationFrame(() =>
      document.getElementById(`engine-${confirmation.area}-heading`)?.focus(),
    );
  }

  const workload =
    benchmark.error ??
    (benchmarkRunning || engineRunning || diagnosisRunning
      ? undefined
      : diagnostics.error);
  return (
    <div className="engine-grid">
      {workload && (
        <div className="engine-actions engine-wide">
          <p role="alert">{workload.message}</p>
          <Button
            onClick={() => {
              refreshContext();
              void refreshBenchmark();
            }}
          >
            Refresh engine controls
          </Button>
        </div>
      )}
      <EngineManagement
        engine={engine}
        lifecycle={diagnostics.data?.state}
        busy={busy}
        fault={faults.engine}
        confirm={setConfirmation}
        updateJob={(job) =>
          setEngine((previous) => (previous ? { ...previous, job } : previous))
        }
      />
      <HardwarePanel
        hardware={hardware}
        distribution={engine.data?.host.distribution}
        onRefresh={() => {
          void refreshHardware();
          void refreshResources();
          void refreshHistory();
        }}
      />
      <ProfilePanel
        resources={resources}
        effectiveThreads={hardware.data?.effective_threads ?? null}
        engineAvailable={available}
        busy={busy}
        fault={faults.profile}
        draft={draft}
        setDraft={setDraft}
        confirm={setConfirmation}
        apply={applyProfile}
      />
      <BenchmarkPanel
        job={benchmarkJob}
        history={history}
        fault={faults.benchmark}
        busy={busy}
        allowed={available}
        cancelling={cancelling === "benchmark"}
        currentProfile={resources.data?.requested.profile}
        engineSha={
          !engine.data || engine.loading || engineRunning
            ? undefined
            : available && !engine.error
              ? (selected.installation?.sha256 ?? null)
              : null
        }
        visible={visible}
        confirm={setConfirmation}
        start={startBenchmark}
        cancel={() => void cancel("benchmark")}
        onStage={stageRecommendation}
      />
      <DiagnosticsPanel
        diagnostics={diagnostics}
        result={result}
        fault={faults.diagnostics}
        busy={busy}
        allowed={available}
        submitting={pending === "diagnostics"}
        cancelling={cancelling === "diagnostics"}
        run={runAnalysis}
        cancel={() => void cancel("diagnostics")}
      />
      {confirmation && (
        <SourceDialog
          title={confirmation.title}
          compact
          onClose={() => setConfirmation(undefined)}
        >
          <div className="engine-dialog-copy">
            {typeof confirmation.detail === "string" ? (
              <p>{confirmation.detail}</p>
            ) : (
              confirmation.detail
            )}
          </div>
          <div className="engine-dialog-actions">
            <Button onClick={() => setConfirmation(undefined)}>Cancel</Button>
            <Button
              variant="primary"
              disabled={busy}
              onClick={applyConfirmation}
            >
              {confirmation.label}
            </Button>
          </div>
        </SourceDialog>
      )}
    </div>
  );
}
