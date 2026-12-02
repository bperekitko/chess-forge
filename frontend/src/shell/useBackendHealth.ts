import { useEffect, useRef, useState } from "react";

type ConnectionStatus = "checking" | "connected" | "unavailable";
const retryIntervalMs = 5_000;
const timeoutMs = 4_000;

export function useBackendHealth() {
  const [status, setStatus] = useState<ConnectionStatus>("checking");
  const checkNow = useRef<() => void>(() => {});

  useEffect(() => {
    let active = true;
    let nextCheck: number | undefined;
    let request: AbortController | undefined;

    async function check() {
      if (!active || request) return;

      window.clearTimeout(nextCheck);
      const controller = new AbortController();
      request = controller;
      const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
      try {
        const response = await fetch("/api/health", {
          signal: controller.signal,
          cache: "no-store",
        });
        if (!response.ok) throw new Error("Health check failed.");
        const payload: unknown = await response.json();
        if (
          !payload ||
          typeof payload !== "object" ||
          !("status" in payload) ||
          payload.status !== "ok"
        ) {
          throw new Error("Unexpected health response.");
        }
        if (active) setStatus("connected");
      } catch {
        if (active) setStatus("unavailable");
      } finally {
        window.clearTimeout(timeout);
        request = undefined;
        if (active) nextCheck = window.setTimeout(check, retryIntervalMs);
      }
    }

    checkNow.current = () => void check();
    void check();

    return () => {
      active = false;
      window.clearTimeout(nextCheck);
      request?.abort();
    };
  }, []);

  return { status, retry: () => checkNow.current() };
}
