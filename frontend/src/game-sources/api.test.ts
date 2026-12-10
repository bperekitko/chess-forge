import { afterEach, expect, test, vi } from "vitest";
import { READ_TIMEOUT_MS, request, WRITE_TIMEOUT_MS } from "./api";

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test("aborts a stalled read and reports a recoverable timeout", async () => {
  vi.useFakeTimers();
  vi.stubGlobal(
    "fetch",
    (_path: string, { signal }: RequestInit) =>
      new Promise<Response>((_, reject) => {
        signal?.addEventListener("abort", () => reject(signal.reason));
      }),
  );

  const failed = expect(request("/games")).rejects.toMatchObject({
    status: 0,
    message: expect.stringContaining("timed out"),
  });
  await vi.advanceTimersByTimeAsync(READ_TIMEOUT_MS);
  await failed;
  expect(vi.getTimerCount()).toBe(0);
});

test("keeps the write deadline active through a stalled response body", async () => {
  vi.useFakeTimers();
  vi.stubGlobal("fetch", (_path: string, { signal }: RequestInit) =>
    Promise.resolve(
      new Response(
        new ReadableStream<Uint8Array>({
          start(controller) {
            controller.enqueue(new TextEncoder().encode('{"token":'));
            signal?.addEventListener("abort", () =>
              controller.error(signal.reason),
            );
          },
        }),
      ),
    ),
  );

  const failed = expect(
    request("/games/confirm", { method: "POST" }),
  ).rejects.toMatchObject({
    status: 0,
    message: expect.stringContaining("timed out"),
  });
  await vi.advanceTimersByTimeAsync(WRITE_TIMEOUT_MS);
  await failed;
  expect(vi.getTimerCount()).toBe(0);
});

test("clears the deadline when its caller cancels an obsolete request", async () => {
  vi.useFakeTimers();
  vi.stubGlobal(
    "fetch",
    (_path: string, { signal }: RequestInit) =>
      new Promise<Response>((_, reject) => {
        signal?.addEventListener("abort", () => reject(signal.reason));
      }),
  );
  const controller = new AbortController();
  const reason = new Error("Page changed");
  const failed = expect(
    request("/games", { signal: controller.signal }),
  ).rejects.toBe(reason);
  controller.abort(reason);
  await failed;
  expect(vi.getTimerCount()).toBe(0);
});
