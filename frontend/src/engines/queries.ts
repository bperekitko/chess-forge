import {
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import {
  activeBenchmark,
  engineRequest,
  structuredFault,
  type BenchmarkView,
  type Diagnostics,
  type EngineStatus,
  type Fault,
  type Hardware,
  type ResourceStatus,
} from "./api";

export const readEngine = (signal: AbortSignal) =>
  engineRequest<EngineStatus>("", { signal });
export const readHardware = (signal: AbortSignal) =>
  engineRequest<Hardware>("/hardware", { signal });
export const readResources = (signal: AbortSignal) =>
  engineRequest<ResourceStatus>("/resources", { signal });
export const readDiagnostics = (signal: AbortSignal) =>
  engineRequest<Diagnostics>("/analysis", { signal });
export const readHistory = (signal: AbortSignal) =>
  engineRequest<BenchmarkView[]>("/benchmarks?limit=20", { signal });

function subscribeVisibility(notify: () => void) {
  document.addEventListener("visibilitychange", notify);
  return () => document.removeEventListener("visibilitychange", notify);
}

export function useDocumentVisible() {
  return useSyncExternalStore(subscribeVisibility, () => !document.hidden);
}

export function useEngineQuery<T>(
  read: (signal: AbortSignal) => Promise<T>,
  enabled = false,
) {
  const request = useRef<AbortController | null>(null);
  const [data, setData] = useState<T>();
  const [error, setError] = useState<Fault>();
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    try {
      const result = await read(controller.signal);
      if (controller.signal.aborted) return;
      setData(result);
      setError(undefined);
      return result;
    } catch (error) {
      if (!controller.signal.aborted) setError(structuredFault(error));
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }, [read]);

  useEffect(() => {
    if (enabled) void refresh();
    return () => request.current?.abort();
  }, [enabled, refresh]);

  return { data, error, loading, refresh, setData };
}

export function usePolling(
  enabled: boolean,
  update: (signal: AbortSignal) => Promise<void>,
) {
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function tick() {
      await update(controller.signal);
      if (!controller.signal.aborted) timer = setTimeout(tick, 650);
    }
    timer = setTimeout(tick, 400);
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [enabled, update]);
}

export function useEngineQueries(visible: boolean) {
  return {
    engine: useEngineQuery(readEngine, visible),
    hardware: useEngineQuery(readHardware, visible),
    resources: useEngineQuery(readResources, visible),
    benchmark: useEngineQuery(activeBenchmark, visible),
    diagnostics: useEngineQuery(readDiagnostics, visible),
    history: useEngineQuery(readHistory, visible),
  };
}
