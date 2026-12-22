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
      guided_steps: [],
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

test("guided execution reaches explicit completion and restores an unsaved draft", () => {
  const guided = {
    ...session,
    exercises: [
      {
        ...session.exercises[0],
        guided_steps: ["inspect", "attempt", "check", "record"].map((id) => ({
          id,
          title: id,
          objective: "Practice the task.",
          prompts: [],
          weight: 1,
          show_guidance: true,
        })),
        guided_progress: {
          scenario: "guided_practice",
          version: 2,
          revision: 1,
          step: "inspect",
          notes: {},
        } as const,
      },
    ],
  };
  const send = vi.fn();
  const view = (snapshot: Session = guided) => (
    <TrainingSession
      session={snapshot}
      receivedAt={performance.now()}
      busy={false}
      send={send}
      onRecordSaved={vi.fn()}
    />
  );
  const first = render(view());
  expect(screen.getByText("Step 1 of 4")).toBeTruthy();
  expect(
    screen.getByRole<HTMLButtonElement>("button", { name: "Previous step" })
      .disabled,
  ).toBe(true);
  fireEvent.click(screen.getByText("Step notes (optional)"));
  fireEvent.change(screen.getByRole("textbox", { name: "Notes for inspect" }), {
    target: { value: "Focus on forcing replies." },
  });
  fireEvent.click(screen.getByRole("button", { name: "Next step" }));
  expect(document.activeElement).toBe(
    screen.getByRole("heading", { name: "attempt" }),
  );
  first.unmount();

  const resumed = render(view());
  expect(screen.getByText("Step 2 of 4")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Next step" }));
  expect(screen.getByText("Step 3 of 4")).toBeTruthy();
  expect(
    screen.queryByRole("button", { name: "Complete exercise" }),
  ).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Next step" }));
  expect(screen.getByText("Step 4 of 4")).toBeTruthy();
  expect(screen.getByText("Focus on forcing replies.")).toBeTruthy();
  expect(
    screen.getByRole<HTMLButtonElement>("button", { name: "Complete exercise" })
      .disabled,
  ).toBe(true);
  expect(send).not.toHaveBeenCalled();
  resumed.unmount();
  sessionStorage.clear();
  render(
    view({
      ...guided,
      exercises: [
        {
          ...guided.exercises[0],
          guided_progress: {
            ...guided.exercises[0].guided_progress,
            revision: 2,
            step: "record",
          },
        },
      ],
    }),
  );
  fireEvent.click(screen.getByRole("button", { name: "Complete exercise" }));
  expect(send).toHaveBeenCalledWith({
    action: "complete",
    exercise_id: "exercise",
  });
});
