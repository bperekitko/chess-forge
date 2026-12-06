import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { TodayMission } from "./TodayMission";
import { emptyExercise, localDate } from "./plans";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test.each([
  ["rest", "Planned rest day."],
  ["training_day", "Training day. No mission is scheduled."],
])("renders the %s state accurately", async (state, message) => {
  const fetchMock = vi.fn((path: string) =>
    Promise.resolve(
      Response.json(
        path.includes("/sessions")
          ? null
          : {
              day: localDate(),
              state,
              mission: null,
              resources: {},
              warnings: [],
            },
      ),
    ),
  );
  vi.stubGlobal("fetch", fetchMock);
  render(<TodayMission />);
  expect(await screen.findByText(message)).toBeTruthy();
  expect(fetchMock).toHaveBeenCalledWith(
    `/api/planner/today?day=${localDate()}`,
    expect.objectContaining({ cache: "no-store" }),
  );
});

test("shows scheduled instructions, duration and resource names", async () => {
  vi.stubGlobal("fetch", (path: string) =>
    Promise.resolve(
      Response.json(
        path.includes("/sessions")
          ? null
          : {
              day: localDate(),
              state: "mission",
              mission: {
                id: "mission",
                objective: "Verify variations",
                exercises: [
                  {
                    ...emptyExercise,
                    id: "exercise",
                    name: "Analyse",
                    minutes: 20,
                    resource_id: "resource",
                  },
                ],
              },
              resources: { resource: "Analysis notebook" },
              warnings: [],
            },
      ),
    ),
  );
  render(<TodayMission />);
  expect(await screen.findByText("Verify variations")).toBeTruthy();
  expect(screen.getByText("20 minutes planned")).toBeTruthy();
  expect(screen.getByText("Resource: Analysis notebook")).toBeTruthy();
  expect(
    await screen.findByRole("button", { name: "Start Training" }),
  ).toBeTruthy();
});

test("refreshes the finished summary immediately when returning to Overview", async () => {
  const day = localDate();
  const original = {
    id: "session",
    day,
    status: "completed",
    mission_id: "mission",
    budget_minutes: 20,
    planned_minutes: 20,
    active_ms: 60_000,
    completion_percentage: 100,
    exercises: [],
  };
  let session = original;
  vi.stubGlobal("fetch", (path: string) =>
    Promise.resolve(
      Response.json(
        path.includes("/sessions")
          ? session
          : {
              day,
              state: "training_day",
              mission: null,
              resources: {},
              warnings: [],
            },
      ),
    ),
  );
  const { rerender } = render(<TodayMission visible={false} />);
  expect(await screen.findByText("100%")).toBeTruthy();

  session = {
    ...original,
    status: "partial",
    completion_percentage: 50,
  };
  rerender(<TodayMission visible />);
  expect(await screen.findByText("50%")).toBeTruthy();
});

test.each([
  ["scheduled", false],
  ["superseded", true],
])(
  "uses mission identity when a bonus follows a %s regular session",
  async (recordedMission, canStart) => {
    const day = localDate();
    const bonus = {
      id: "bonus",
      day,
      kind: "bonus",
      status: "completed",
      mission_id: "bonus-preview",
      budget_minutes: 20,
      planned_minutes: 10,
      active_ms: 60_000,
      completion_percentage: 100,
      exercises: [],
    };
    vi.stubGlobal("fetch", (path: string) => {
      if (path.includes("/calendar/")) {
        return Promise.resolve(
          Response.json({
            sessions: [
              { session: bonus },
              {
                session: {
                  ...bonus,
                  id: "regular",
                  kind: "regular",
                  mission_id: recordedMission,
                },
              },
            ],
          }),
        );
      }
      return Promise.resolve(
        Response.json(
          path.includes("/sessions")
            ? bonus
            : {
                day,
                state: "mission",
                mission: {
                  id: "scheduled",
                  objective: "Verify variations",
                  exercises: [
                    {
                      ...emptyExercise,
                      id: "exercise",
                      name: "Analyse",
                      minutes: 20,
                    },
                  ],
                },
                resources: {},
                warnings: [],
              },
        ),
      );
    });
    render(<TodayMission />);
    await screen.findByRole("heading", { name: "Session summary" });
    if (canStart) {
      expect(
        await screen.findByRole("button", { name: "Start Training" }),
      ).toBeTruthy();
    } else {
      expect(
        screen.queryByRole("button", { name: "Start Training" }),
      ).toBeNull();
    }
  },
);
