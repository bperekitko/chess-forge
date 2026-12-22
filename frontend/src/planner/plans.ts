import { days, type Configuration } from "../profile/configuration";

export const exerciseTypes = {
  time: "Time-based",
  quantity: "Quantity-based",
  mastery: "Mastery-based",
  study: "Study-based",
  analysis: "Analysis-based",
  review: "Review-based",
  assessment: "Assessment-based",
};

export const guidedScenarios = {
  guided_practice: "Guided practice",
};

export type GuidedScenario = keyof typeof guidedScenarios;

export type Exercise = {
  guided_scenario?: GuidedScenario | null;
  name: string;
  exercise_type: keyof typeof exerciseTypes;
  minutes: number;
  category: string | null;
  competency_labels: string[];
  difficulty: string | null;
  tool: string | null;
  resource_id: string | null;
  instructions: string;
  completion_criteria: string;
  result_metrics: string;
  repetition_rules: string;
};
export type Template = Exercise & {
  id: string;
  revision: number;
  built_in: boolean;
  archived: boolean;
};
export type ScheduledExercise = Exercise & {
  id?: string | null;
  template_id: string | null;
  confirm_access: boolean;
  access_confirmed_for?: string;
};
export type Mission = {
  id?: string | null;
  day: string;
  objective: string;
  adjusted_minutes: number | null;
  adjustment_approved_for?: string;
  exercises: ScheduledExercise[];
};
export type Week = {
  id?: string | null;
  starts_on: string;
  missions: Mission[];
};
export type Phase = {
  id?: string | null;
  name: string;
  objective: string;
  starts_on: string;
  ends_on: string;
  weeks: Week[];
};
export type Plan = {
  name: string;
  description: string;
  rationale?: string;
  objective: string;
  starts_on: string;
  ends_on: string;
  campaign_id: string | null;
  status: "inactive" | "active" | "archived";
  phases: Phase[];
};
export type Warning = { day: string; message: string };
export type SavedPlan = Plan & {
  id: string;
  revision: number;
  campaign_goal: string | null;
  warnings: Warning[];
};
export type PlannerContext = {
  schedule: Configuration["schedule"];
  campaign_id: string | null;
  campaign_goal: string | null;
};
export type Today = {
  day: string;
  state: "mission" | "rest" | "training_day";
  mission: Mission | null;
  resources: Record<string, string>;
  warnings: Warning[];
};

export const emptyExercise: Exercise = {
  name: "",
  exercise_type: "time",
  minutes: 10,
  category: null,
  competency_labels: [],
  difficulty: null,
  tool: null,
  resource_id: null,
  instructions: "",
  completion_criteria: "",
  result_metrics: "",
  repetition_rules: "",
};

export function exerciseDefinition(template: Template): Exercise {
  const { id, revision, built_in, archived, ...definition } = template;
  void [id, revision, built_in, archived];
  return definition;
}

export function asPlan(saved: SavedPlan): Plan {
  const { id, revision, campaign_goal, warnings, ...plan } = saved;
  void [id, revision, campaign_goal, warnings];
  return plan;
}

export function localDate(now = new Date()) {
  const parts = [now.getFullYear(), now.getMonth() + 1, now.getDate()];
  return parts
    .map((value, index) => String(value).padStart(index === 0 ? 4 : 2, "0"))
    .join("-");
}

export function offsetDay(day: string, offset: number) {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + offset);
  return date.toISOString().slice(0, 10);
}

function weekday(day: string) {
  return (new Date(`${day}T00:00:00Z`).getUTCDay() + 6) % 7;
}

export function monday(day: string) {
  return offsetDay(day, -weekday(day));
}

export function baseline(schedule: PlannerContext["schedule"], day: string) {
  return schedule.days.includes(days[weekday(day)])
    ? schedule.session_minutes
    : 0;
}

export function duration(mission: Mission) {
  return mission.exercises.reduce(
    (total, exercise) => total + exercise.minutes,
    0,
  );
}

export function dateLabel(day: string) {
  return new Intl.DateTimeFormat("en", {
    weekday: "short",
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  }).format(new Date(`${day}T00:00:00Z`));
}

export const trainingHistoryChanged = "chessforge:training-history-changed";

export class PlannerRequestError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

export async function plannerRequest<T>(
  path: string,
  options?: { method: string; body?: object },
  signal?: AbortSignal,
): Promise<T> {
  const timeout = AbortSignal.timeout(8000);
  const response = await fetch(`/api/planner${path}`, {
    cache: "no-store",
    signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
    method: options?.method,
    headers: options?.body ? { "Content-Type": "application/json" } : undefined,
    body: options?.body ? JSON.stringify(options.body) : undefined,
  });
  if (!response.ok) {
    const problem: { detail?: string | { loc: string[]; msg: string }[] } =
      await response.json();
    const detail = problem.detail;
    if (typeof detail === "string")
      throw new PlannerRequestError(response.status, detail);
    if (Array.isArray(detail) && detail.length) {
      throw new PlannerRequestError(
        response.status,
        `${detail[0].loc.slice(1).join(" → ")}: ${detail[0].msg}`,
      );
    }
    throw new PlannerRequestError(
      response.status,
      "The Training Planner request failed.",
    );
  }
  const result: unknown =
    response.status === 204 ? undefined : await response.json();
  if (
    (options?.method === "POST" && path.startsWith("/calendar/")) ||
    (options?.method === "DELETE" && path.startsWith("/sessions/")) ||
    (options?.method === "POST" &&
      path.startsWith("/sessions/") &&
      result &&
      typeof result === "object" &&
      "status" in result &&
      (result.status === "completed" || result.status === "partial"))
  ) {
    window.dispatchEvent(new Event(trainingHistoryChanged));
  }
  return result as T;
}

export function errorText(error: unknown) {
  if (
    error instanceof Error &&
    !["TypeError", "TimeoutError", "AbortError"].includes(error.name)
  ) {
    return error.message;
  }
  return "Could not reach the Training Planner. Try again.";
}
