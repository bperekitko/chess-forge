export const days = [
  "monday",
  "tuesday",
  "wednesday",
  "thursday",
  "friday",
  "saturday",
  "sunday",
] as const;
type Day = (typeof days)[number];

export type Configuration = {
  profile: {
    display_name: string;
    chess_com_username: string | null;
    rating: number | null;
  };
  schedule: { days: Day[]; session_minutes: number };
  campaign: { goal: string; target_date: string; time_control: string } | null;
};

export type SavedConfiguration = Configuration & { revision: number };

export type Draft = {
  name: string;
  username: string;
  rating: string;
  days: Day[];
  minutes: string;
  campaign: boolean;
  goal: string;
  date: string;
  timeControl: string;
};

export type Errors = Partial<Record<keyof Draft, string>>;
export const emptyDraft: Draft = {
  name: "",
  username: "",
  rating: "",
  days: [],
  minutes: "",
  campaign: false,
  goal: "",
  date: "",
  timeControl: "",
};

export function toDraft(config: Configuration): Draft {
  return {
    name: config.profile.display_name,
    username: config.profile.chess_com_username ?? "",
    rating: String(config.profile.rating ?? ""),
    days: config.schedule.days,
    minutes: String(config.schedule.session_minutes),
    campaign: config.campaign !== null,
    goal: config.campaign?.goal ?? "",
    date: config.campaign?.target_date ?? "",
    timeControl: config.campaign?.time_control ?? "",
  };
}

function integer(value: string, maximum: number) {
  const number = Number(value);
  return /^\d+$/.test(value) && number >= 1 && number <= maximum;
}

export function validate(draft: Draft): Errors[] {
  const profile: Errors = {};
  const schedule: Errors = {};
  const campaign: Errors = {};
  const { name, username, rating, minutes, goal, date, timeControl } = draft;
  if (!name.trim() || Array.from(name.trim()).length > 80) {
    profile.name = "Enter a display name of 1–80 characters.";
  }
  if (username.trim() && !/^[a-zA-Z0-9_-]{1,64}$/.test(username.trim())) {
    profile.username = "Use up to 64 letters, digits, hyphens or underscores.";
  }
  if (rating && !integer(rating, 9999))
    profile.rating = "Enter a whole rating from 1 to 9999.";
  if (!draft.days.length) schedule.days = "Select at least one training day.";
  if (!integer(minutes, 1440))
    schedule.minutes = "Enter a whole duration from 1 to 1440 minutes.";
  if (draft.campaign) {
    if (!goal.trim() || Array.from(goal.trim()).length > 240)
      campaign.goal = "Enter a goal of 1–240 characters.";
    if (
      !/^\d{4}-\d{2}-\d{2}$/.test(date) ||
      date.startsWith("0000") ||
      !Number.isFinite(Date.parse(date)) ||
      new Date(date).toISOString().slice(0, 10) !== date
    ) {
      campaign.date = "Enter a valid target date.";
    }
    if (!timeControl.trim() || Array.from(timeControl.trim()).length > 40) {
      campaign.timeControl =
        "Enter a preferred time control of 1–40 characters.";
    }
  }
  return [profile, schedule, campaign];
}

export function toConfiguration(draft: Draft): Configuration {
  return {
    profile: {
      display_name: draft.name.trim(),
      chess_com_username: draft.username.trim() || null,
      rating: draft.rating === "" ? null : Number(draft.rating),
    },
    schedule: {
      days: days.filter((day) => draft.days.includes(day)),
      session_minutes: Number(draft.minutes),
    },
    campaign: draft.campaign
      ? {
          goal: draft.goal.trim(),
          target_date: draft.date,
          time_control: draft.timeControl.trim(),
        }
      : null,
  };
}

export class ConfigurationError extends Error {
  constructor(public readonly status: number) {
    super("Configuration request failed.");
  }
}

async function request<T>(init?: RequestInit): Promise<T> {
  const response = await fetch("/api/configuration", {
    cache: "no-store",
    signal: AbortSignal.timeout(8_000),
    ...init,
  });
  if (!response.ok) throw new ConfigurationError(response.status);
  return (await response.json()) as T;
}

export async function loadConfiguration(signal?: AbortSignal) {
  const result = await request<{ configuration: SavedConfiguration | null }>(
    signal
      ? { signal: AbortSignal.any([signal, AbortSignal.timeout(8_000)]) }
      : undefined,
  );
  if (!result || !Object.hasOwn(result, "configuration")) {
    throw new Error("Missing configuration response.");
  }
  return result.configuration;
}

export function saveConfiguration(
  data: Configuration | SavedConfiguration,
  method: "POST" | "PUT",
) {
  return request<SavedConfiguration>({
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function dayLabel(day: Day) {
  return day[0].toUpperCase() + day.slice(1);
}
