import {
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { App } from "./App";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

test("shows ChessForge and checks the actual API response before reporting connected", async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ status: "ok" }));
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  expect(screen.getByText("ChessForge")).toBeTruthy();
  expect(
    screen.getByRole("heading", { name: "Overview", level: 1 }),
  ).toBeTruthy();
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

test("starts on a direct route and exposes only the current MVP workspaces", () => {
  window.history.replaceState(null, "", "/library");
  vi.stubGlobal("fetch", () => new Promise(() => {}));
  render(<App />);
  const nav = within(
    screen.getByRole("navigation", { name: "Main navigation" }),
  );
  expect(nav.getAllByRole("link").map((link) => link.textContent)).toEqual([
    "Overview",
    "Training",
    "Library",
    "Settings",
  ]);
  expect(
    nav.getByRole("link", { name: "Library" }).getAttribute("aria-current"),
  ).toBe("page");
  expect(
    screen.getByRole("heading", { name: "Library", level: 1 }),
  ).toBeTruthy();

  const settings = nav.getByRole("link", { name: "Settings" });
  fireEvent.click(settings);
  expect(window.location.pathname).toBe("/settings");
  expect(settings.getAttribute("aria-current")).toBe("page");
  expect(screen.getByRole("heading", { name: "Settings", level: 1 })).toBe(
    document.activeElement,
  );
});

test("retries the real health request when asked", async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(Response.json({}, { status: 503 }))
    .mockResolvedValueOnce(Response.json({ status: "ok" }));
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Retry connection" }),
  );
  await waitFor(() =>
    expect(screen.getByRole("status").textContent).toBe("Backend connected"),
  );
  expect(fetchMock).toHaveBeenCalledTimes(2);
});
