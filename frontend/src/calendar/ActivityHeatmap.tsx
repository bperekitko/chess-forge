import { monday } from "../planner/plans";
import { months, states, weekdays, type ActivityDay } from "./calendar";

export function ActivityHeatmap({
  year,
  days,
  today,
}: {
  year: string;
  days: ActivityDay[];
  today: string;
}) {
  const start = `${year}-01-01`;
  const startWeek = Date.parse(monday(start));
  const offset = (Date.parse(start) - startWeek) / 86400000;

  return (
    <div
      className="calendar-heatmap-scroll"
      tabIndex={0}
      role="region"
      aria-label={`Training activity heatmap for ${year}`}
    >
      <div className="calendar-heatmap">
        <div className="calendar-heatmap-months" aria-hidden="true">
          {months.map((month, index) => {
            const first = `${year}-${String(index + 1).padStart(2, "0")}-01`;
            const column =
              (Date.parse(monday(first)) - startWeek) / (7 * 86400000) + 1;
            return (
              <span key={month} style={{ gridColumn: column }}>
                {month}
              </span>
            );
          })}
        </div>
        <div className="calendar-heatmap-days" aria-hidden="true">
          {weekdays.map((day) => (
            <span key={day}>{day}</span>
          ))}
        </div>
        <div
          className="calendar-grid calendar-year"
          role="group"
          aria-label="Year calendar"
        >
          {Array.from({ length: offset }, (_, i) => (
            <span key={i} aria-hidden="true" />
          ))}
          {days.map(({ day, state }) => {
            const label = `${day}, ${states[state]}`;
            return (
              <span
                key={day}
                role="img"
                aria-label={label}
                className="calendar-day"
                data-state={state}
                aria-current={day === today ? "date" : undefined}
                title={label}
              />
            );
          })}
        </div>
      </div>
    </div>
  );
}

export function ActivityLegend() {
  return (
    <ul className="calendar-legend" aria-label="Activity legend">
      {Object.entries(states).map(([state, label]) => (
        <li key={state}>
          <span className="calendar-swatch" data-state={state} />
          {label}
        </li>
      ))}
    </ul>
  );
}
