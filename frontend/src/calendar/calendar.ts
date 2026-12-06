import { monday, offsetDay } from "../planner/plans";
import type { Mission } from "../planner/plans";
import type { RecordFields, Session } from "../session/session";

export const states = {
  completed: "Completed",
  partial: "Partial",
  missed: "Missed",
  planned: "Planned",
  rest: "Rest",
};
export type View = "Week" | "Month" | "Year";
export type Activity = keyof typeof states;
export type ActivityDay = { day: string; state: Activity };
export const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
export const months = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];
export type Outcome = RecordFields & {
  exercise_id: string;
  status: "unfinished" | "completed" | "skipped";
  active_ms: number;
};
export type History = {
  session: Session;
  manual: boolean;
  changes: {
    id: number;
    recorded_at: string;
    before: Session | null;
    after: Session;
  }[];
};
export type CalendarDay = ActivityDay & {
  mission: Mission | null;
  version_id: string | null;
  sessions: History[];
  moves: {
    source: string;
    destination: string;
    recorded_at: string;
    mission: Mission | null;
  }[];
  can_reschedule: boolean;
  can_record: boolean;
  active_ms: number;
  budget_minutes: number;
};

export type Period = {
  days: CalendarDay[];
  stats: {
    scheduled: number;
    completed: number;
    partial: number;
    missed: number;
    active_ms: number;
    completion_percentage: number | null;
  };
};

export function rangeFor(day: string, view: View) {
  if (view === "Week") {
    const start = monday(day);
    return {
      start,
      end: offsetDay(start, 6),
      previous: offsetDay(start, -7),
      next: offsetDay(start, 7),
    };
  }
  const start =
    view === "Month" ? `${day.slice(0, 7)}-01` : `${day.slice(0, 4)}-01-01`;
  const boundary = new Date(`${start}T00:00:00Z`);
  const step = view === "Month" ? 1 : 12;
  boundary.setUTCMonth(boundary.getUTCMonth() - step);
  const previous = boundary.toISOString().slice(0, 10);
  boundary.setUTCMonth(boundary.getUTCMonth() + 2 * step);
  const next = boundary.toISOString().slice(0, 10);
  return { start, end: offsetDay(next, -1), previous, next };
}

export function activeTime(activeMs: number) {
  const seconds = Math.floor(activeMs / 1000);
  return `${Math.floor(seconds / 3600)}h ${Math.floor((seconds % 3600) / 60)}m ${seconds % 60}s`;
}

export function fullDate(
  day: string,
  options: Intl.DateTimeFormatOptions = { dateStyle: "full" },
) {
  return new Intl.DateTimeFormat("en-GB", {
    ...options,
    timeZone: "UTC",
  }).format(new Date(`${day}T00:00:00Z`));
}

export function compactActiveTime(activeMs: number) {
  const seconds = Math.floor(activeMs / 1000);
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const remaining = seconds % 60;
  return (
    [
      hours && `${hours}h`,
      minutes && `${minutes}m`,
      remaining && `${remaining}s`,
    ]
      .filter(Boolean)
      .join(" ") || "0m"
  );
}
