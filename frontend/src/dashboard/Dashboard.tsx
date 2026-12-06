import { useEffect, useState, type ComponentProps } from "react";
import { ActivityHeatmap, ActivityLegend } from "../calendar/ActivityHeatmap";
import {
  activeTime,
  states,
  weekdays,
  type ActivityDay,
} from "../calendar/calendar";
import {
  dateLabel,
  plannerRequest,
  trainingHistoryChanged,
} from "../planner/plans";
import { TodayMission } from "../planner/TodayMission";
import type { SavedConfiguration } from "../profile/configuration";
import { Icon } from "../ui/Icon";
import { Card } from "../ui/components";

type MissionProgress = { completed: number; scheduled: number };
type DashboardData = {
  today: string;
  current_streak: number;
  longest_streak: number;
  perfect_weeks: number;
  week: MissionProgress;
  month: MissionProgress;
  week_budget_minutes: number;
  week_credited_minutes: number;
  active_ms: number;
  lifetime_sessions: number;
  week_days: ActivityDay[];
  year_days: ActivityDay[];
};

function useDashboard(visible: boolean) {
  const [data, setData] = useState<DashboardData>();
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!visible) return;
    let pending: AbortController | undefined;
    async function refresh() {
      pending?.abort();
      const request = new AbortController();
      pending = request;
      try {
        const result = await plannerRequest<DashboardData>(
          "/calendar/dashboard",
          undefined,
          request.signal,
        );
        if (!request.signal.aborted) {
          setData(result);
          setFailed(false);
        }
      } catch {
        if (!request.signal.aborted) setFailed(true);
      }
    }
    void refresh();
    const interval = window.setInterval(refresh, 15_000);
    window.addEventListener("focus", refresh);
    window.addEventListener(trainingHistoryChanged, refresh);
    return () => {
      pending?.abort();
      window.clearInterval(interval);
      window.removeEventListener("focus", refresh);
      window.removeEventListener(trainingHistoryChanged, refresh);
    };
  }, [visible]);

  return { data, failed };
}

function Metric({
  label,
  value,
  unit,
  icon,
  progress,
}: {
  label: string;
  value: string | number;
  unit: string;
  icon: ComponentProps<typeof Icon>["name"];
  progress?: MissionProgress;
}) {
  return (
    <div>
      <dt>
        <Icon name={icon} />
        {label}
      </dt>
      <dd>
        <strong>{value}</strong>
        <span>{unit}</span>
        {progress && (
          <progress
            aria-label="Monthly consistency"
            value={progress.completed}
            max={progress.scheduled}
          />
        )}
      </dd>
    </div>
  );
}

function WeeklyProgress({ data }: { data: DashboardData }) {
  const { completed, scheduled } = data.week;
  return (
    <div className="dashboard-week-layout">
      <Card className="dashboard-week-card">
        <h2 className="dashboard-card-title">
          <Icon name="rating" />
          Weekly Progress
        </h2>
        <div className="dashboard-week-completion">
          {scheduled > 0 ? (
            <>
              <p>
                Weekly Completion{" "}
                <strong>
                  {completed} / {scheduled}
                </strong>
              </p>
              <progress
                aria-label="Weekly completion"
                value={completed}
                max={scheduled}
              />
            </>
          ) : (
            <p className="field-note">No missions scheduled this week.</p>
          )}
        </div>
        {data.week_budget_minutes > 0 && (
          <p className="dashboard-icon-label">
            <Icon name="clock" />
            <span>
              {data.week_credited_minutes} / {data.week_budget_minutes} planned
              minutes credited
            </span>
          </p>
        )}
      </Card>
      <Card className="dashboard-week-card">
        <h2 className="dashboard-card-title">
          <Icon name="calendar" />
          This Week’s Training
        </h2>
        <ul className="dashboard-week" aria-label="This week’s training status">
          {data.week_days.map(({ day, state }, index) => (
            <li
              key={day}
              aria-current={day === data.today ? "date" : undefined}
            >
              <span aria-hidden="true" className="dashboard-week-date">
                <strong>{weekdays[index]}</strong>
                <time dateTime={day}>
                  {new Intl.DateTimeFormat("en", {
                    month: "short",
                    day: "numeric",
                    timeZone: "UTC",
                  }).format(new Date(`${day}T00:00:00Z`))}
                </time>
              </span>
              <span
                title={states[state]}
                data-state={state}
                className="calendar-swatch"
                aria-hidden="true"
              >
                {
                  {
                    completed: "✓",
                    partial: "◐",
                    missed: "×",
                    planned: "○",
                    rest: "–",
                  }[state]
                }
              </span>
              <span className="sr-only">
                {dateLabel(day)}, {states[state]}
              </span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}

export function Dashboard({
  saved,
  visible,
}: {
  saved: SavedConfiguration;
  visible: boolean;
}) {
  const { data, failed } = useDashboard(visible);
  const { campaign, profile } = saved;
  const hasProfileDetails = campaign || profile.rating !== null;
  const hour = new Date().getHours();
  const greeting =
    hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  const [bonusTarget, setBonusTarget] = useState<HTMLDivElement | null>(null);

  return (
    <div className="dashboard" hidden={!visible}>
      {data && !failed && (
        <time className="dashboard-date" dateTime={data.today}>
          <Icon name="calendar" />
          {dateLabel(data.today)} {data.today.slice(0, 4)}
        </time>
      )}
      <div className="dashboard-greeting">
        <Icon name="crown" />
        <p>
          {greeting}, {profile.display_name}!
        </p>
      </div>
      <div className="dashboard-top">
        <div className="dashboard-mission">
          <TodayMission visible={visible} bonusTarget={bonusTarget} />
        </div>
        <div className="dashboard-bonus-slot" ref={setBonusTarget} />
      </div>
      {hasProfileDetails && (
        <div className="dashboard-profile">
          {campaign && (
            <Card className="dashboard-campaign dashboard-campaign-art">
              <h2 className="dashboard-card-title">
                <Icon name="flag" />
                Active Campaign
              </h2>
              <p className="dashboard-mission-title">{campaign.goal}</p>
              <p className="field-note dashboard-campaign-meta">
                <span>
                  Target{" "}
                  <time dateTime={campaign.target_date}>
                    {dateLabel(campaign.target_date)}{" "}
                    {campaign.target_date.slice(0, 4)}
                  </time>
                </span>
                <span>Time control {campaign.time_control}</span>
              </p>
            </Card>
          )}
          {profile.rating !== null && (
            <Card className="dashboard-rating-card">
              <dl className="dashboard-rating">
                <dt className="dashboard-card-title">
                  <Icon name="rating" />
                  Current rating
                </dt>
                <dd>{profile.rating}</dd>
              </dl>
            </Card>
          )}
        </div>
      )}
      {failed ? (
        <p role="alert">Unable to load training activity. Retrying…</p>
      ) : data ? (
        <>
          <Card className="dashboard-streak-card">
            <dl className="dashboard-metrics">
              <Metric
                label="Training Streak"
                icon="streak"
                value={data.current_streak}
                unit="training days"
              />
              <Metric
                label="Longest Streak"
                icon="trophy"
                value={data.longest_streak}
                unit="training days"
              />
              <Metric
                label="Perfect Weeks"
                icon="perfect"
                value={data.perfect_weeks}
                unit="weeks"
              />
              {data.month.scheduled > 0 && (
                <Metric
                  label="Monthly consistency"
                  icon="target"
                  progress={data.month}
                  value={`${Math.round((100 * data.month.completed) / data.month.scheduled)}%`}
                  unit={`${data.month.completed} of ${data.month.scheduled} missions`}
                />
              )}
            </dl>
          </Card>
          <WeeklyProgress data={data} />
          <div className="dashboard-bottom">
            <Card>
              <div className="dashboard-calendar-heading">
                <h2 className="dashboard-card-title">
                  <Icon name="calendar" />
                  Annual Activity
                </h2>
                <span>{data.today.slice(0, 4)}</span>
              </div>
              <ActivityHeatmap
                year={data.today.slice(0, 4)}
                days={data.year_days}
                today={data.today}
              />
              <ActivityLegend />
            </Card>
            <dl className="dashboard-lifetime">
              <div className="card">
                <dt className="dashboard-card-title">
                  <Icon name="library" />
                  Lifetime sessions
                </dt>
                <dd>{data.lifetime_sessions}</dd>
              </div>
              <div className="card">
                <dt className="dashboard-card-title">
                  <Icon name="clock" />
                  Total training time
                </dt>
                <dd>{activeTime(data.active_ms)}</dd>
              </div>
            </dl>
          </div>
        </>
      ) : null}
    </div>
  );
}
