import { fullDate } from "../calendar/calendar";
import type { Plan } from "./plans";

export function programDate(day: string) {
  return fullDate(day, { day: "numeric", month: "short", year: "numeric" });
}

export function ProgramStatus({ status }: { status: Plan["status"] }) {
  return (
    <span className="training-status" data-status={status}>
      {status}
    </span>
  );
}

export function BudgetUsage({
  planned,
  budget,
  label,
}: {
  planned: number;
  budget: number;
  label: string;
}) {
  return (
    <progress
      className="training-budget-usage"
      aria-label={label}
      aria-valuetext={`${planned} min planned / ${budget} min available`}
      max={budget || 1}
      value={budget ? Math.min(planned, budget) : Number(planned > 0)}
    />
  );
}
