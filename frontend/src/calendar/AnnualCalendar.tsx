import { useLayoutEffect, useRef, useState, type CSSProperties } from "react";
import { monday, offsetDay } from "../planner/plans";
import { CalendarState } from "./CalendarState";
import {
  fullDate,
  months,
  states,
  weekdays,
  type ActivityDay,
} from "./calendar";

const arrowOffsets: Record<string, number> = {
  ArrowLeft: -7,
  ArrowRight: 7,
  ArrowUp: -1,
  ArrowDown: 1,
};
const dayMilliseconds = 86_400_000;

export function AnnualCalendar({
  days,
  today,
  selected,
  select,
}: {
  days: ActivityDay[];
  today: string;
  selected: string;
  select: (day: string) => void;
}) {
  const heatmap = useRef<HTMLDivElement>(null);
  const buttons = useRef(new Map<string, HTMLButtonElement>());
  const restoreFocus = useRef<string>(null);
  const [width, setWidth] = useState(0);
  const start = days[0].day;
  const year = start.slice(0, 4);
  const firstMonday = monday(start);
  const columnOf = (date: string) =>
    Math.floor(
      (Date.parse(date) - Date.parse(firstMonday)) / (7 * dayMilliseconds),
    );
  const weeks = columnOf(days[days.length - 1].day) + 1;
  const capacity = width ? Math.max(1, Math.floor((width - 38) / 32)) : weeks;
  const bands = Math.ceil(weeks / capacity);
  const base = Math.floor(weeks / bands);
  const extra = weeks % bands;
  const monthStarts = months.map((label, index) => ({
    label,
    column: columnOf(`${year}-${String(index + 1).padStart(2, "0")}-01`),
  }));
  const daysByDate = new Map(days.map((day) => [day.day, day]));
  const tabStop = daysByDate.has(selected) ? selected : start;

  useLayoutEffect(() => {
    const node = heatmap.current!;
    const observer = new ResizeObserver(([entry]) => {
      const current = document.activeElement;
      if (current instanceof HTMLButtonElement && node.contains(current)) {
        restoreFocus.current = current.dataset.date ?? null;
      }
      setWidth(Math.floor(entry.contentRect.width));
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, []);

  useLayoutEffect(() => {
    if (restoreFocus.current) {
      buttons.current.get(restoreFocus.current)?.focus({ preventScroll: true });
      restoreFocus.current = null;
    }
  }, [width]);

  return (
    <div className="calendar-annual">
      <p className="calendar-annual-hint" id="annual-navigation">
        Select a day to view its record. Use arrow keys to move between dates.
      </p>
      <div
        ref={heatmap}
        className="calendar-annual-bands"
        role="group"
        aria-label={`Annual training activity for ${year}`}
        aria-describedby="annual-navigation"
      >
        {Array.from({ length: bands }, (_, band) => {
          const begin = band * base + Math.min(band, extra);
          const count = base + Number(band < extra);
          const end = begin + count;
          const markers = monthStarts.filter(
            ({ column }) => column >= begin && column < end,
          );
          if (markers[0]?.column !== begin) {
            const month =
              Number(offsetDay(firstMonday, begin * 7).slice(5, 7)) - 1;
            markers.unshift({ label: months[month], column: begin });
          }
          return (
            <div
              className="calendar-annual-band"
              key={begin}
              style={{ "--calendar-weeks": count } as CSSProperties}
            >
              <div className="calendar-annual-months" aria-hidden="true">
                {markers.map(({ label, column }) => (
                  <span
                    key={column}
                    style={{
                      gridColumn: `${column - begin + 1} / span ${Math.min(3, end - column)}`,
                    }}
                  >
                    {label}
                  </span>
                ))}
              </div>
              <div className="calendar-annual-weekdays" aria-hidden="true">
                {weekdays.map((day) => (
                  <span key={day}>{day}</span>
                ))}
              </div>
              <div className="calendar-annual-cells">
                {Array.from({ length: count * 7 }, (_, index) => {
                  const date = offsetDay(firstMonday, begin * 7 + index);
                  const day = daysByDate.get(date);
                  if (!day) return <span key={date} aria-hidden="true" />;
                  const label = `${fullDate(date)}, ${states[day.state]}`;
                  return (
                    <button
                      key={date}
                      type="button"
                      className="calendar-day calendar-annual-day"
                      ref={(node) => {
                        if (node) {
                          buttons.current.set(date, node);
                          return () => {
                            buttons.current.delete(date);
                          };
                        }
                      }}
                      data-state={day.state}
                      data-date={date}
                      aria-label={label}
                      title={label}
                      aria-current={date === today ? "date" : undefined}
                      aria-pressed={date === selected}
                      tabIndex={date === tabStop ? 0 : -1}
                      onClick={() => select(date)}
                      onKeyDown={(event) => {
                        const offset = arrowOffsets[event.key];
                        if (offset === undefined) return;
                        event.preventDefault();
                        const next = offsetDay(date, offset);
                        const button = buttons.current.get(next);
                        if (button) {
                          select(next);
                          button.focus();
                        }
                      }}
                    >
                      <span className="calendar-annual-swatch">
                        <CalendarState state={day.state} />
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
