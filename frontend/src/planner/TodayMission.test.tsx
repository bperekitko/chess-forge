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
  const fetchMock = vi.fn().mockResolvedValue(
    Response.json({
      day: localDate(),
      state,
      mission: null,
      resources: {},
      warnings: [],
    }),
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
  vi.stubGlobal("fetch", () =>
    Promise.resolve(
      Response.json({
        day: localDate(),
        state: "mission",
        mission: {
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
      }),
    ),
  );
  render(<TodayMission />);
  expect(await screen.findByText("Verify variations")).toBeTruthy();
  expect(screen.getByText("20 minutes planned")).toBeTruthy();
  expect(screen.getByText("Resource: Analysis notebook")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Start Training" })).toBeNull();
});
