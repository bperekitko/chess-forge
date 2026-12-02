import { cleanup, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("shows ChessForge and checks the actual API response before reporting connected", async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ status: "ok" }));
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  expect(screen.getByRole("heading", { name: "ChessForge" })).toBeTruthy();
  expect(screen.getByRole("status").textContent).toBe(
    "Checking backend connection…",
  );
  await waitFor(() =>
    expect(screen.getByRole("status").textContent).toBe("Backend connected"),
  );
  expect(fetchMock).toHaveBeenCalledWith(
    "/api/health",
    expect.objectContaining({ cache: "no-store" }),
  );
});

test.each([
  () => Promise.reject(new Error("network error")),
  () => Promise.resolve(Response.json({ status: "ok" }, { status: 503 })),
  () => Promise.resolve(Response.json({ status: "unknown" })),
])(
  "reports an unavailable backend if the health check fails",
  async (fetchMock) => {
    vi.stubGlobal("fetch", fetchMock);
    render(<App />);
    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe(
        "Backend unavailable",
      ),
    );
  },
);
