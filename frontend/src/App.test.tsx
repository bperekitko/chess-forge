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
import { testConfiguration } from "./profile/testConfiguration";

function withHealth(
  health: () => Promise<Response>,
  configuration = testConfiguration,
  rapidRating: number | null = null,
) {
  vi.stubGlobal("fetch", (path: string, init?: RequestInit) => {
    if (path === "/api/health") return (health as typeof fetch)(path, init);
    if (path === "/api/configuration/chess-com-rating")
      return Promise.resolve(
        Response.json({
          username: configuration.profile.chess_com_username,
          rating: rapidRating,
        }),
      );
    if (path.startsWith("/api/planner/sessions?"))
      return Promise.resolve(Response.json(null));
    if (path === "/api/planner/calendar/dashboard") {
      return Promise.resolve(
        Response.json({
          today: "2026-12-05",
          current_streak: 0,
          longest_streak: 0,
          perfect_weeks: 0,
          week: { scheduled: 0, completed: 0 },
          month: { scheduled: 0, completed: 0 },
          week_budget_minutes: 0,
          week_credited_minutes: 0,
          active_ms: 0,
          lifetime_sessions: 0,
          week_days: [],
          year_days: [],
        }),
      );
    }
    return Promise.resolve(
      Response.json(path === "/api/resources" ? [] : { configuration }),
    );
  });
}

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/");
});

test("shows ChessForge and checks the actual API response before reporting connected", async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json({ status: "ok" }));
  withHealth(fetchMock);
  render(<App />);
  expect(screen.getByRole("status").textContent).toBe(
    "Checking backend connection…",
  );
  expect(screen.getByText("ChessForge")).toBeTruthy();
  expect(
    await screen.findByRole("heading", { name: "Overview", level: 1 }),
  ).toBeTruthy();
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
    withHealth(fetchMock);
    render(<App />);
    await waitFor(() =>
      expect(screen.getByRole("status").textContent).toBe(
        "Backend unavailable",
      ),
    );
  },
);

test("starts on a direct route and exposes the delivered workspaces", async () => {
  window.history.replaceState(null, "", "/library");
  withHealth(() => new Promise(() => {}));
  render(<App />);
  const nav = within(
    await screen.findByRole("navigation", { name: "Main navigation" }),
  );
  expect(nav.getAllByRole("link").map((link) => link.textContent)).toEqual([
    "Overview",
    "Training",
    "Calendar",
    "Library",
    "Analysis",
    "Settings",
  ]);
  expect(
    nav.getByRole("link", { name: "Library" }).getAttribute("aria-current"),
  ).toBe("page");
  expect(
    screen.getByRole("heading", { name: "Training Library", level: 1 }),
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
  withHealth(fetchMock);
  render(<App />);
  fireEvent.click(
    await screen.findByRole("button", { name: "Retry connection" }),
  );
  await waitFor(() =>
    expect(screen.getByRole("status").textContent).toBe("Backend connected"),
  );
  expect(fetchMock).toHaveBeenCalledTimes(2);
});

test("failed configuration lookup never shows first-launch setup", async () => {
  vi.stubGlobal("fetch", (path: string) =>
    Promise.resolve(
      path === "/api/health"
        ? Response.json({ status: "ok" })
        : Response.json({}, { status: 503 }),
    ),
  );
  render(<App />);
  expect((await screen.findByRole("alert")).textContent).toBe(
    "Unable to load your configuration.",
  );
  expect(
    screen.queryByRole("heading", { name: "Set up ChessForge" }),
  ).toBeNull();
});

test("shows empty history without inventing consistency percentages or rating", async () => {
  withHealth(() => Promise.resolve(Response.json({ status: "ok" })));
  render(<App />);
  expect(await screen.findByText("Training Streak")).toBeTruthy();
  expect(screen.getByText("Lifetime sessions")).toBeTruthy();
  expect(screen.getByText("No missions scheduled this week.")).toBeTruthy();
  expect(screen.queryByRole("progressbar")).toBeNull();
  expect(screen.queryByText("Monthly consistency")).toBeNull();
  expect(screen.queryByText("Current rating", { selector: "dt" })).toBeNull();
});

test.each([
  [1520, "Chess.com Rapid rating", "1520"],
  [null, "Manual rating", "1400"],
])(
  "shows the appropriate Overview rating when Chess.com returns %s",
  async (rating, label, value) => {
    withHealth(
      () => Promise.resolve(Response.json({ status: "ok" })),
      {
        ...testConfiguration,
        profile: {
          ...testConfiguration.profile,
          chess_com_username: "alice",
          rating: 1400,
        },
      },
      rating,
    );
    render(<App />);
    const term = await screen.findByText(label, { selector: "dt" });
    expect(term.nextElementSibling?.textContent).toBe(value);
  },
);
