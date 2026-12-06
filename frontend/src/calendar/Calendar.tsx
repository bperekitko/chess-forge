import { useEffect, useState, type Ref } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import {
  duration,
  localDate,
  offsetDay,
  plannerRequest,
} from "../planner/plans";
import { Button, Card, PageHeader } from "../ui/components";
import {
  compactActiveTime,
  fullDate,
  weekdays,
  rangeFor,
  states,
  type CalendarDay,
  type Period,
  type View,
} from "./calendar";
import { ActivityLegend } from "./ActivityHeatmap";
import { DayDetails } from "./DayDetails";
import { AnnualCalendar } from "./AnnualCalendar";
import { CalendarState } from "./CalendarState";
import "./calendar.css";

const views: View[] = ["Week", "Month", "Year"];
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
    ["Scheduled", stats.scheduled],
    ["Completed", stats.completed],
    ["Partial / Missed", `${stats.partial} / ${stats.missed}`],
    ["Active training", compactActiveTime(stats.active_ms)],
    [
      "Completion",
      stats.completion_percentage === null
        ? "—"
        : `${stats.completion_percentage.toFixed(2)}%`,
    ],
  ];
  return (
    <dl className="calendar-period-stats">
      {entries.map(([label, value]) => (
        <div className="card" key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function Calendar({
  headingRef,
  description,
}: {
  headingRef: Ref<HTMLHeadingElement>;
  description: string;
}) {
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

  const offset = weekdays.indexOf(fullDate(range.start, { weekday: "short" }));
  const title =
    view === "Year"
      ? anchor.slice(0, 4)
      : view === "Month"
        ? fullDate(anchor, { month: "long", year: "numeric" })
        : `${fullDate(range.start, { day: "numeric", month: "short", year: range.start.slice(0, 4) !== range.end.slice(0, 4) ? "numeric" : undefined })} – ${fullDate(range.end, { day: "numeric", month: "short", year: "numeric" })}`;

  return (
    <>
      <div className="calendar-top">
        <PageHeader
          title="Calendar"
          description={description}
          headingRef={headingRef}
        />
        <Button onClick={() => go(localDate())}>Today</Button>
      </div>
      {period && <PeriodStatistics stats={period.stats} />}
      <div className="calendar-workspace" data-view={view}>
        <Card className="calendar-board">
          <div className="calendar-controls">
            <div className="calendar-period-controls">
              <Button
                onClick={() => go(range.previous)}
                aria-label={`Previous ${view.toLowerCase()}`}
              >
                <ChevronLeft size={16} aria-hidden="true" />
              </Button>
              <h2 className="calendar-period-title" aria-live="polite">
                {title}
              </h2>
              <Button
                onClick={() => go(range.next)}
                aria-label={`Next ${view.toLowerCase()}`}
              >
                <ChevronRight size={16} aria-hidden="true" />
              </Button>
            </div>
            <div
              className="calendar-view-controls"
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
          </div>
          {error && <p role="alert">{error}</p>}
          {period ? (
            view === "Year" ? (
              <AnnualCalendar
                key={range.start}
                days={period.days}
                today={today}
                selected={selected}
                select={setSelected}
              />
            ) : (
              <div
                className={`calendar-tiles calendar-tiles-${view.toLowerCase()}`}
                role="group"
                aria-label={`${view} calendar`}
              >
                {view === "Month" &&
                  weekdays.map((day) => (
                    <div
                      key={day}
                      className="calendar-weekday"
                      aria-hidden="true"
                    >
                      {day}
                    </div>
                  ))}
                {view === "Month" &&
                  Array.from({ length: offset }, (_, i) => (
                    <span
                      className="calendar-outside-date"
                      key={i}
                      aria-hidden="true"
                    >
                      {Number(offsetDay(range.start, i - offset).slice(-2))}
                    </span>
                  ))}
                {period.days.map((day) => {
                  const label = `${fullDate(day.day)}, ${states[day.state]}`;
                  const planned = day.mission
                    ? duration(day.mission)
                    : undefined;
                  return (
                    <button
                      key={day.day}
                      type="button"
                      className="calendar-day calendar-date-tile"
                      data-state={day.state}
                      aria-label={label}
                      aria-describedby={
                        view === "Week" ? `calendar-time-${day.day}` : undefined
                      }
                      aria-current={day.day === today ? "date" : undefined}
                      aria-pressed={day.day === selected}
                      title={label}
                      onClick={() => setSelected(day.day)}
                    >
                      <span className="calendar-date-number">
                        {view === "Week"
                          ? fullDate(day.day, {
                              weekday: "short",
                              day: "numeric",
                            })
                          : Number(day.day.slice(-2))}
                      </span>
                      <CalendarState state={day.state} />
                      <span className="calendar-date-status" aria-hidden="true">
                        {states[day.state]}
                      </span>
                      {view === "Week" && (
                        <span
                          className="calendar-date-time"
                          id={`calendar-time-${day.day}`}
                        >
                          {compactActiveTime(day.active_ms)} active
                          {planned !== undefined && (
                            <>
                              <br />
                              {planned} min planned
                            </>
                          )}
                        </span>
                      )}
                    </button>
                  );
                })}
                {view === "Month" &&
                  Array.from(
                    { length: (7 - ((offset + period.days.length) % 7)) % 7 },
                    (_, i) => (
                      <span
                        className="calendar-outside-date"
                        key={`next-${i}`}
                        aria-hidden="true"
                      >
                        {i + 1}
                      </span>
                    ),
                  )}
              </div>
            )
          ) : (
            !error && <p role="status">Loading calendar…</p>
          )}
          <label className="calendar-date-picker">
            Go to date
            <input
              type="date"
              min="0001-01-08"
              max="9999-12-24"
              value={selected}
              onChange={(event) => {
                if (event.target.value && event.target.validity.valid)
                  go(event.target.value);
              }}
            />
          </label>
          <ActivityLegend />
        </Card>
        <div aria-busy={!detail && !detailError}>
          {detailError && <p role="alert">{detailError}</p>}
          {detail && (
            <DayDetails
              key={selected}
              day={detail}
              refresh={() => setRevision((value) => value + 1)}
            />
          )}
        </div>
      </div>
    </>
  );
}
