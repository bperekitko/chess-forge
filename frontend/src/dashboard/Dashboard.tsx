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
}: {
  label: string;
  value: string | number;
  unit: string;
  icon: ComponentProps<typeof Icon>["name"];
}) {
  return (
    <Card>
      <dl>
        <dt>
          <Icon name={icon} />
          {label}
        </dt>
        <dd>
          <strong>{value}</strong>
          <span>{unit}</span>
        </dd>
      </dl>
    </Card>
  );
}

function WeeklyProgress({ data }: { data: DashboardData }) {
  const { completed, scheduled } = data.week;
  return (
    <Card>
      <div className="dashboard-card-heading">
        <h2>Weekly progress</h2>
        {scheduled > 0 && (
          <p>
            <strong>
              {completed}/{scheduled}
            </strong>{" "}
            missions
          </p>
        )}
      </div>
      {scheduled > 0 ? (
        <progress
          aria-label="Weekly completion"
          value={completed}
          max={scheduled}
        />
      ) : (
        <p className="field-note">No missions scheduled this week.</p>
      )}
      <ul className="dashboard-week" aria-label="This week’s training status">
        {data.week_days.map(({ day, state }, index) => (
          <li key={day} aria-current={day === data.today ? "date" : undefined}>
            <span aria-hidden="true">{weekdays[index]}</span>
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

  return (
    <div className="dashboard" hidden={!visible}>
      {data && !failed && (
        <time className="dashboard-date" dateTime={data.today}>
          <Icon name="calendar" />
          {dateLabel(data.today)} {data.today.slice(0, 4)}
        </time>
      )}
      <div className="dashboard-top" data-campaign={Boolean(hasProfileDetails)}>
        <div className="dashboard-mission">
          <TodayMission visible={visible} />
        </div>
        {hasProfileDetails && (
          <Card
            className={
              campaign
                ? "dashboard-campaign dashboard-campaign-art"
                : "dashboard-campaign"
            }
          >
            {campaign && (
              <>
                <h2 className="dashboard-eyebrow">Active campaign</h2>
                <p className="dashboard-mission-title">{campaign.goal}</p>
                <p className="dashboard-icon-label">
                  <Icon name="target" />
                  {campaign.time_control}
                </p>
              </>
            )}
            {profile.rating !== null && (
              <dl className="dashboard-rating">
                <dt>Current rating</dt>
                <dd>{profile.rating}</dd>
              </dl>
            )}
          </Card>
        )}
      </div>
      {failed ? (
        <p role="alert">Unable to load training activity. Retrying…</p>
      ) : data ? (
        <>
          <div className="dashboard-metrics">
            <Metric
              label="Current streak"
              icon="streak"
              value={data.current_streak}
              unit="training days"
            />
            <Metric
              label="Longest streak"
              icon="trophy"
              value={data.longest_streak}
              unit="training days"
            />
            {data.month.scheduled > 0 && (
              <Metric
                label="Monthly consistency"
                icon="target"
                value={`${Math.round((100 * data.month.completed) / data.month.scheduled)}%`}
                unit={`${data.month.completed} of ${data.month.scheduled} missions`}
              />
            )}
            <Metric
              label="Perfect weeks"
              icon="perfect"
              value={data.perfect_weeks}
              unit="weeks"
            />
          </div>
          <div className="dashboard-bottom">
            <WeeklyProgress data={data} />
            <Card>
              <h2>Training activity</h2>
              <ActivityHeatmap
                year={data.today.slice(0, 4)}
                days={data.year_days}
                today={data.today}
              />
              <ActivityLegend />
              <dl className="dashboard-totals">
                <div>
                  <dt>
                    <Icon name="clock" />
                    Total training time
                  </dt>
                  <dd>{activeTime(data.active_ms)}</dd>
                </div>
                <div>
                  <dt>
                    <Icon name="library" />
                    Lifetime sessions
                  </dt>
                  <dd>{data.lifetime_sessions}</dd>
                </div>
              </dl>
            </Card>
          </div>
        </>
      ) : null}
    </div>
  );
}
