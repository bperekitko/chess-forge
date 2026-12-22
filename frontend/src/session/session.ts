import type { GuidedScenario, ScheduledExercise } from "../planner/plans";

export type GuidedStep = {
  id: string;
  title: string;
  objective: string;
  prompts: string[];
  weight: number;
  show_guidance: boolean;
};

export type GuidedProgress = {
  scenario: GuidedScenario;
  version: number;
  revision: number;
  step: string;
  notes: Partial<Record<string, string>>;
};

export type RecordFields = {
  guided_progress?: GuidedProgress | null;
  result: string;
  notes: string;
  difficulty: number | null;
};

export type Execution = RecordFields & {
  exercise_id: string;
  guided_steps: GuidedStep[];
  definition: ScheduledExercise;
  resource_name: string | null;
  resource_url: string | null;
  resource_reference: string | null;
  status: "unfinished" | "completed" | "skipped";
  planned_minutes: number;
  duration_revision: number;
  active_ms: number;
};

export type Session = {
  id: string;
  mission_id: string;
  kind?: "regular" | "bonus";
  day: string;
  status: "in_progress" | "completed" | "partial";
  revision: number;
  budget_minutes: number;
  planned_minutes: number;
  running: boolean;
  current_id: string | null;
  active_ms: number;
  completion_percentage: number;
  exercises: Execution[];
  corrected?: boolean;
};

export type Command =
  | { action: "pause" | "resume" }
  | {
      action: "save" | "complete" | "skip" | "finish";
      exercise_id: string;
      record?: RecordFields;
    }
  | { action: "duration"; exercise_id: string; minutes: number }
  | { action: "move"; exercise_id: string; direction: "up" | "down" };

export function elapsedLabel(seconds: number) {
  const minutes = Math.floor(seconds / 60);
  return `${minutes}:${String(seconds % 60).padStart(2, "0")}`;
}
