import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { emptyExercise } from "../planner/plans";
import { TrainingSession } from "./TrainingSession";
import type { Session } from "./session";

afterEach(() => {
  cleanup();
  vi.useRealTimers();
});

test("announces expiration and continues timing until explicit completion", () => {
  vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "performance"] });
  const session: Session = {
    id: "session",
    mission_id: "mission",
    day: "2026-12-03",
    status: "in_progress",
    revision: 1,
    budget_minutes: 1,
    planned_minutes: 1,
    running: true,
    current_id: "exercise",
    active_ms: 59_000,
    completion_percentage: 0,
    exercises: [
      {
        exercise_id: "exercise",
        definition: {
          ...emptyExercise,
          name: "Calculation",
          minutes: 1,
          template_id: null,
          confirm_access: false,
        },
        result: "",
        notes: "",
        difficulty: null,
        resource_name: null,
        resource_url: null,
        resource_reference: null,
        status: "unfinished",
        planned_minutes: 1,
        active_ms: 59_000,
      },
    ],
  };
  const send = vi.fn();
  render(
    <TrainingSession
      session={session}
      receivedAt={performance.now()}
      busy={false}
      send={send}
    />,
  );
  expect(screen.getByRole("timer").textContent).toBe("Time left 0:01");
  act(() => vi.advanceTimersByTime(3000));
  expect(screen.getByRole("timer").textContent).toBe("Overtime 0:02");
  expect(screen.getByRole("status").textContent).toMatch(
    /Planned time has ended/,
  );
  expect(send).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Complete exercise" }));
  expect(send).toHaveBeenCalledOnce();
  expect(send).toHaveBeenCalledWith(
    expect.objectContaining({ action: "complete", exercise_id: "exercise" }),
  );
});
