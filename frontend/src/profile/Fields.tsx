import { useId } from "react";
import { dayLabel, days, type Draft, type Errors } from "./configuration";
import "./schedule-fields.css";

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
  placeholder,
}: {
  label: string;
  error?: string;
  value: string;
  onChange: (value: string) => void;
  type?: "text" | "date";
  numeric?: boolean;
  optional?: boolean;
  hint?: string;
  placeholder?: string;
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
        placeholder={placeholder}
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

export function ProfileFields({
  draft,
  edit,
  errors,
  showPlaceholders = false,
}: Props & { showPlaceholders?: boolean }) {
  return (
    <div className="configuration-fields">
      <Field
        label="Display name"
        placeholder={showPlaceholders ? "Your display name" : undefined}
        value={draft.name}
        onChange={(name) => edit({ name })}
        error={errors.name}
      />
      <Field
        label="Chess.com username"
        placeholder={showPlaceholders ? "Username" : undefined}
        optional
        value={draft.username}
        onChange={(username) => edit({ username })}
        error={errors.username}
      />
      <Field
        label="Current rating"
        placeholder={showPlaceholders ? "e.g. 2000" : undefined}
        optional
        numeric
        value={draft.rating}
        onChange={(rating) => edit({ rating })}
        error={errors.rating}
      />
    </div>
  );
}

export function ScheduleFields({ draft, edit, errors }: Props) {
  const errorId = useId();
  const validDuration =
    /^\d+$/.test(draft.minutes) &&
    Number(draft.minutes) >= 1 &&
    Number(draft.minutes) <= 1440;
  const count = draft.days.length;
  const weeklyBudget =
    validDuration && count ? count * Number(draft.minutes) : null;

  return (
    <div className="configuration-fields schedule-fields">
      <fieldset
        aria-describedby={errors.days ? errorId : undefined}
        aria-invalid={Boolean(errors.days) || undefined}
        tabIndex={errors.days ? -1 : undefined}
      >
        <legend className="field-note">
          Choose your regular training days.
        </legend>
        <div className="weekday-options">
          {days.map((day) => (
            <label key={day} className="day-option">
              <input
                type="checkbox"
                aria-label={dayLabel(day)}
                checked={draft.days.includes(day)}
                onChange={(event) =>
                  edit({
                    days: event.target.checked
                      ? [...draft.days, day]
                      : draft.days.filter((selected) => selected !== day),
                  })
                }
              />
              <span>{dayLabel(day).slice(0, 3)}</span>
            </label>
          ))}
        </div>
        {errors.days && (
          <p id={errorId} className="field-error">
            {errors.days}
          </p>
        )}
      </fieldset>
      <div className="schedule-budget-panel">
        <Field
          label="Session duration (minutes)"
          numeric
          value={draft.minutes}
          onChange={(minutes) => edit({ minutes })}
          error={errors.minutes}
        />
        <div className="schedule-budget-value">
          <span className="field-note">Weekly budget</span>
          <strong>{weeklyBudget === null ? "—" : `${weeklyBudget} min`}</strong>
          <span className="field-note">
            {weeklyBudget === null
              ? "Select days and enter a duration"
              : `${count} training ${count === 1 ? "day" : "days"} per week`}
          </span>
        </div>
      </div>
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
