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
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  localStorage.clear();
  sessionStorage.clear();
});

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
      duration_revision: 0,
      active_ms: 59_000,
    },
  ],
};
function mockSound() {
  const start = vi.fn();
  vi.stubGlobal(
    "AudioContext",
    class {
      state = "running";
      currentTime = 0;
      resume = vi.fn().mockResolvedValue(undefined);
      close = vi.fn().mockResolvedValue(undefined);
      createGain() {
        return {
          connect: vi.fn(),
          gain: {
            setValueAtTime: vi.fn(),
            exponentialRampToValueAtTime: vi.fn(),
          },
        };
      }
      createOscillator() {
        return {
          start,
          stop: vi.fn(),
          connect: vi.fn(),
          frequency: { value: 0 },
        };
      }
    },
  );
  return start;
}

test("a presence update in a background tab sounds once and overtime continues", async () => {
  let now = 0;
  vi.spyOn(performance, "now").mockImplementation(() => now);
  const start = mockSound();
  let tick: (() => void) | undefined;
  vi.spyOn(document, "hidden", "get").mockReturnValue(true);
  vi.stubGlobal(
    "EventSource",
    class {
      set onmessage(handler: () => void) {
        tick = handler;
      }
      close() {}
    },
  );
  const send = vi.fn();
  render(
    <TrainingSession
      session={session}
      receivedAt={performance.now()}
      busy={false}
      onRecordSaved={vi.fn()}
      send={send}
    />,
  );
  expect(screen.getByRole("timer").textContent).toBe("Time left 0:01");
  fireEvent.click(screen.getByText("Timer settings"));
  await act(async () =>
    fireEvent.click(screen.getByRole("button", { name: "Enable timer sound" })),
  );
  now = 3000;
  act(() => tick?.());
  expect(screen.getByRole("timer").textContent).toBe("Overtime 0:02");
  expect(screen.getByRole("status").textContent).toMatch(
    /Planned time has ended/,
  );
  expect(start).toHaveBeenCalledOnce();
  now = 6000;
  act(() => tick?.());
  expect(start).toHaveBeenCalledOnce();
  expect(send).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: "Complete exercise" }));
  expect(send).toHaveBeenCalledOnce();
  expect(send).toHaveBeenCalledWith(
    expect.objectContaining({ action: "complete", exercise_id: "exercise" }),
  );
});

test("muting keeps the countdown and overtime silent", async () => {
  const start = mockSound();
  vi.useFakeTimers({ toFake: ["setInterval", "clearInterval", "performance"] });
  render(
    <TrainingSession
      session={session}
      receivedAt={performance.now()}
      busy={false}
      onRecordSaved={vi.fn()}
      send={vi.fn()}
    />,
  );
  fireEvent.click(screen.getByText("Timer settings"));
  await act(async () =>
    fireEvent.click(screen.getByRole("button", { name: "Enable timer sound" })),
  );
  fireEvent.click(screen.getByRole("button", { name: "Mute timer sound" }));
  act(() => vi.advanceTimersByTime(3000));
  expect(screen.getByRole("timer").textContent).toBe("Overtime 0:02");
  expect(start).not.toHaveBeenCalled();
});

test("restricted audio leaves the visual timer available", async () => {
  vi.stubGlobal("AudioContext", undefined);
  render(
    <TrainingSession
      session={session}
      receivedAt={performance.now()}
      busy={false}
      onRecordSaved={vi.fn()}
      send={vi.fn()}
    />,
  );
  fireEvent.click(screen.getByText("Timer settings"));
  await act(async () =>
    fireEvent.click(screen.getByRole("button", { name: "Enable timer sound" })),
  );
  expect(screen.getByText(/Timer sound is unavailable/)).toBeTruthy();
  expect(screen.getByRole("timer").textContent).toMatch(/Time left/);
});
