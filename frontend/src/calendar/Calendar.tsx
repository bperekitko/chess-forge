import { useEffect, useState } from "react";
import { dateLabel, localDate, monday, plannerRequest } from "../planner/plans";
import { Button, Card } from "../ui/components";
import {
  activeTime,
  rangeFor,
  states,
  type CalendarDay,
  type Period,
  type View,
} from "./calendar";
import { DayDetails, MissionDetails } from "./DayDetails";

const views: View[] = ["Week", "Month", "Year"];
const weekdays = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const months = [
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

function useCalendarData<T>(path: string, revision: number) {
  const [data, setData] = useState<{ path: string; value: T }>();
  const [error, setError] = useState<{ path: string; message: string }>();
  useEffect(() => {
    const controller = new AbortController();
    async function refresh() {
      try {
        const value = await plannerRequest<T>(
          path,
          undefined,
          controller.signal,
        );
        if (!controller.signal.aborted) {
          setData({ path, value });
          setError(undefined);
        }
      } catch (failure) {
        if (!controller.signal.aborted) {
          setError({
            path,
            message:
              failure instanceof Error
                ? failure.message
                : "Unable to load the calendar.",
          });
        }
      }
    }
    void refresh();
    return () => controller.abort();
  }, [path, revision]);
  return {
    data: data?.path === path ? data.value : undefined,
    error: error?.path === path ? error.message : undefined,
  };
}

function PeriodStatistics({ stats }: { stats: Period["stats"] }) {
  const entries = [
    ["Scheduled sessions", stats.scheduled],
    ["Completed sessions", stats.completed],
    ["Partial sessions", stats.partial],
    ["Missed sessions", stats.missed],
    ["Total active time", activeTime(stats.active_ms)],
    [
      "Overall completion",
      stats.completion_percentage === null
        ? "—"
        : `${stats.completion_percentage.toFixed(2)}%`,
    ],
  ];
  return (
    <dl className="calendar-stats">
      {entries.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Calendar() {
  const [today, setToday] = useState(localDate);
  const [anchor, setAnchor] = useState(today);
  const [selected, setSelected] = useState(today);
  const [view, setView] = useState<View>("Week");
  const [revision, setRevision] = useState(0);
  const range = rangeFor(anchor, view);
  const { data: period, error } = useCalendarData<Period>(
    `/calendar?start=${range.start}&end=${range.end}`,
    revision,
  );
  const { data: detail, error: detailError } = useCalendarData<CalendarDay>(
    `/calendar/${selected}`,
    revision,
  );

  useEffect(() => {
    const interval = window.setInterval(() => {
      setToday(localDate());
      setRevision((value) => value + 1);
    }, 5000);
    return () => window.clearInterval(interval);
  }, []);

  function go(day: string) {
    setAnchor(day);
    setSelected(day);
  }

  const offset = weekdays.indexOf(
    new Intl.DateTimeFormat("en", { weekday: "short", timeZone: "UTC" }).format(
      new Date(`${range.start}T00:00:00Z`),
    ),
  );
  const title =
    view === "Year"
      ? anchor.slice(0, 4)
      : view === "Month"
        ? `${months[Number(anchor.slice(5, 7)) - 1]} ${anchor.slice(0, 4)}`
        : `${dateLabel(range.start)} – ${dateLabel(range.end)}, ${range.end.slice(0, 4)}`;

  return (
    <div className="planner-stack">
      <Card>
        <div className="planner-stack">
          <div
            className="planner-actions"
            role="group"
            aria-label="Calendar view"
          >
            {views.map((item) => (
              <Button
                key={item}
                aria-pressed={view === item}
                onClick={() => {
                  setAnchor(selected);
                  setView(item);
                }}
              >
                {item}
              </Button>
            ))}
          </div>
          <div className="planner-heading">
            <h2 className="configuration-heading">{title}</h2>
            <div className="planner-actions">
              <Button
                onClick={() => go(range.previous)}
                aria-label={`Previous ${view.toLowerCase()}`}
              >
                ←
              </Button>
              <Button onClick={() => go(localDate())}>Today</Button>
              <Button
                onClick={() => go(range.next)}
                aria-label={`Next ${view.toLowerCase()}`}
              >
                →
              </Button>
            </div>
          </div>
          <ul className="calendar-legend" aria-label="Activity legend">
            {Object.entries(states).map(([state, label]) => (
              <li key={state}>
                <span className="calendar-swatch" data-state={state} />
                {label}
              </li>
            ))}
          </ul>
          {error && <p role="alert">{error}</p>}
          {period ? (
            <>
              <div
                className={
                  view === "Year" ? "calendar-heatmap-scroll" : undefined
                }
              >
                {view === "Year" && (
                  <div className="calendar-heatmap-months" aria-hidden="true">
                    {months.map((month, index) => {
                      const first = `${anchor.slice(0, 4)}-${String(index + 1).padStart(2, "0")}-01`;
                      const weeks =
                        (Date.parse(monday(first)) -
                          Date.parse(monday(range.start))) /
                        (7 * 86400000);
                      return (
                        <span key={month} style={{ gridColumn: weeks + 1 }}>
                          {month}
                        </span>
                      );
                    })}
                  </div>
                )}
                <div
                  className={`calendar-grid calendar-${view.toLowerCase()}`}
                  aria-label={`${view} calendar`}
                >
                  {view === "Month" &&
                    weekdays.map((day) => (
                      <div key={day} className="calendar-weekday">
                        {day}
                      </div>
                    ))}
                  {view !== "Week" &&
                    Array.from({ length: offset }, (_, i) => (
                      <span key={i} aria-hidden="true" />
                    ))}
                  {period.days.map((day) => {
                    const label = `${day.day}, ${states[day.state]}`;
                    return (
                      <div key={day.day} className="calendar-cell">
                        <button
                          type="button"
                          className="calendar-day"
                          data-state={day.state}
                          aria-label={label}
                          aria-current={day.day === today ? "date" : undefined}
                          aria-pressed={day.day === selected}
                          title={label}
                          onClick={() => setSelected(day.day)}
                        >
                          {view === "Week" ? (
                            <>
                              {dateLabel(day.day)}
                              <br />
                              {states[day.state]}
                            </>
                          ) : view === "Month" ? (
                            <>
                              {Number(day.day.slice(-2))}
                              <small>{states[day.state]}</small>
                            </>
                          ) : null}
                        </button>
                        {view === "Week" && day.mission && (
                          <MissionDetails mission={day.mission} />
                        )}
                      </div>
                    );
                  })}
                </div>
              </div>
              <PeriodStatistics stats={period.stats} />
            </>
          ) : (
            !error && <p role="status">Loading calendar…</p>
          )}
        </div>
      </Card>
      {detailError && <p role="alert">{detailError}</p>}
      {detail && (
        <DayDetails
          key={selected}
          day={detail}
          refresh={() => setRevision((value) => value + 1)}
        />
      )}
    </div>
  );
}
