import { useId } from "react";
import { dayLabel, days, type Draft, type Errors } from "./configuration";

type Props = {
  draft: Draft;
  edit: (patch: Partial<Draft>) => void;
  errors: Errors;
};

function Field({
  label,
  error,
  value,
  onChange,
  type = "text",
  optional = false,
  numeric = false,
  hint,
}: {
  label: string;
  error?: string;
  value: string;
  onChange: (value: string) => void;
  type?: "text" | "date";
  numeric?: boolean;
  optional?: boolean;
  hint?: string;
}) {
  const id = useId();
  return (
    <div className="configuration-field">
      <label htmlFor={id}>
        {label}
        {optional && <span className="field-note"> (optional)</span>}
      </label>
      <input
        id={id}
        type={type}
        inputMode={numeric ? "numeric" : undefined}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        required={!optional}
        aria-invalid={Boolean(error)}
        aria-describedby={error || hint ? id + "-detail" : undefined}
      />
      {(error || hint) && (
        <p id={id + "-detail"} className={error ? "field-error" : "field-note"}>
          {error ?? hint}
        </p>
      )}
    </div>
  );
}

export function ProfileFields({ draft, edit, errors }: Props) {
  return (
    <div className="configuration-fields">
      <Field
        label="Display name"
        value={draft.name}
        onChange={(name) => edit({ name })}
        error={errors.name}
      />
      <Field
        label="Chess.com username"
        optional
        value={draft.username}
        onChange={(username) => edit({ username })}
        error={errors.username}
      />
      <Field
        label="Current rating"
        optional
        numeric
        value={draft.rating}
        onChange={(rating) => edit({ rating })}
        error={errors.rating}
      />
    </div>
  );
}

export function ScheduleFields({
  draft,
  edit,
  errors,
  settingsTiles = false,
}: Props & { settingsTiles?: boolean }) {
  const errorId = useId();
  const validDuration =
    /^\d+$/.test(draft.minutes) &&
    Number(draft.minutes) >= 1 &&
    Number(draft.minutes) <= 1440;
  const duration = (
    <Field
      label="Session duration (minutes)"
      numeric
      value={draft.minutes}
      onChange={(minutes) => edit({ minutes })}
      error={errors.minutes}
    />
  );
  const count = draft.days.length;
  const weeklyBudget =
    validDuration && count ? count * Number(draft.minutes) : null;

  return (
    <div className="configuration-fields">
      <fieldset aria-describedby={errors.days ? errorId : undefined}>
        <legend className={settingsTiles ? "field-note" : undefined}>
          {settingsTiles
            ? "Choose your regular training days."
            : "Training days"}
        </legend>
        <div className="weekday-options">
          {days.map((day) => (
            <label key={day} className="day-option">
              <input
                type="checkbox"
                aria-label={settingsTiles ? dayLabel(day) : undefined}
                checked={draft.days.includes(day)}
                onChange={(event) =>
                  edit({
                    days: event.target.checked
                      ? [...draft.days, day]
                      : draft.days.filter((selected) => selected !== day),
                  })
                }
              />
              <span>
                {settingsTiles ? dayLabel(day).slice(0, 3) : dayLabel(day)}
              </span>
            </label>
          ))}
        </div>
        {errors.days && (
          <p id={errorId} className="field-error" tabIndex={-1}>
            {errors.days}
          </p>
        )}
      </fieldset>
      {settingsTiles ? (
        <div className="settings-budget-panel">
          {duration}
          <div className="settings-budget-value">
            <span className="field-note">Weekly budget</span>
            <strong>
              {weeklyBudget === null ? "—" : `${weeklyBudget} min`}
            </strong>
            <span className="field-note">
              {weeklyBudget === null
                ? "Select days and enter a duration"
                : `${count} training ${count === 1 ? "day" : "days"} per week`}
            </span>
          </div>
        </div>
      ) : (
        <>
          {duration}
          <p className="weekly-budget">
            Weekly budget:{" "}
            <strong>
              {weeklyBudget === null
                ? "Select days and enter a duration"
                : `${weeklyBudget} minutes`}
            </strong>
          </p>
        </>
      )}
    </div>
  );
}

export function CampaignFields({ draft, edit, errors }: Props) {
  return (
    <div className="configuration-fields">
      <label className="campaign-toggle">
        <input
          type="checkbox"
          checked={draft.campaign}
          onChange={(event) => edit({ campaign: event.target.checked })}
        />
        Include a campaign
      </label>
      {draft.campaign && (
        <>
          <Field
            label="Campaign goal"
            value={draft.goal}
            onChange={(goal) => edit({ goal })}
            error={errors.goal}
          />
          <Field
            label="Target date"
            type="date"
            value={draft.date}
            onChange={(date) => edit({ date })}
            error={errors.date}
          />
          <Field
            label="Preferred time control"
            value={draft.timeControl}
            onChange={(timeControl) => edit({ timeControl })}
            error={errors.timeControl}
            hint="For example, 15+10 or classical."
          />
        </>
      )}
    </div>
  );
}
