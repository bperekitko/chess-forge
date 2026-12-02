import { useEffect, useState } from "react";

const statusLabels = {
  checking: "Checking backend connection…",
  connected: "Backend connected",
  unavailable: "Backend unavailable",
};

export function App() {
  const [status, setStatus] = useState<keyof typeof statusLabels>("checking");

  useEffect(() => {
    const controller = new AbortController();
    const timeout = window.setTimeout(() => controller.abort(), 5_000);
    let active = true;

    async function checkBackend() {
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
      }
    }

    void checkBackend();
    return () => {
      active = false;
      window.clearTimeout(timeout);
      controller.abort();
    };
  }, []);

  return (
    <main className="grid min-h-screen place-items-center bg-zinc-950 px-6 text-zinc-100">
      <section className="w-full max-w-sm rounded-2xl border border-zinc-800 bg-zinc-900 p-8">
        <h1 className="text-4xl font-semibold tracking-tight text-amber-300">
          ChessForge
        </h1>
        <p className="mt-4 text-sm text-zinc-300" role="status">
          {statusLabels[status]}
        </p>
      </section>
    </main>
  );
}
