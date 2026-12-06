import { CalendarDays, Check, Clock3, Minus, X } from "lucide-react";
import { type Activity } from "./calendar";

const icons = {
  completed: Check,
  partial: Clock3,
  missed: X,
  planned: CalendarDays,
  rest: Minus,
};

export function CalendarState({ state }: { state: Activity }) {
  const Icon = icons[state];
  return <Icon className="calendar-state-icon" aria-hidden="true" />;
}
