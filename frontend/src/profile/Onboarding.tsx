import { useEffect, useRef, useState, type FormEvent } from "react";
import { Icon } from "../ui/Icon";
import { Button, Card } from "../ui/components";
import {
  ConfigurationError,
  dayLabel,
  emptyDraft,
  saveConfiguration,
  toConfiguration,
  validate,
  type Draft,
  type SavedConfiguration,
} from "./configuration";
import { CampaignFields, ProfileFields, ScheduleFields } from "./Fields";
import "./onboarding.css";

const steps = [
  {
    label: "Profile",
    heading: "Player Profile",
    icon: "target",
    description: "Set the basic information for your local player profile.",
  },
  {
    label: "Schedule",
    heading: "Training Schedule",
    icon: "calendar",
    description: "Build a routine that fits your available time.",
  },
  {
    label: "Campaign",
    heading: "Optional Campaign",
    icon: "flag",
    description: "Set a specific goal or continue without a campaign.",
  },
  {
    label: "Summary",
    heading: "Configuration Summary",
    icon: "library",
    description: "Review your configuration before saving.",
  },
] as const;

function SummaryGroup({
  title,
  items,
}: {
  title: string;
  items: [string, string | number][];
}) {
  return (
    <section className="setup-summary-group">
      <h3>{title}</h3>
      <dl>
        {items.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function Summary({ draft }: { draft: Draft }) {
  const { profile, schedule, campaign } = toConfiguration(draft);
  return (
    <div className="setup-summary">
      <SummaryGroup
        title="Player Profile"
        items={[
          ["Display name", profile.display_name],
          ["Chess.com username", profile.chess_com_username ?? "Not provided"],
          ["Current rating", profile.rating ?? "Not provided"],
        ]}
      />
      <SummaryGroup
        title="Training Schedule"
        items={[
          ["Training days", schedule.days.map(dayLabel).join(", ")],
          ["Session duration", `${schedule.session_minutes} minutes`],
          [
            "Weekly budget",
            `${schedule.days.length * schedule.session_minutes} minutes`,
          ],
        ]}
      />
      <SummaryGroup
        title="Optional Campaign"
        items={
          campaign
            ? [
                ["Campaign goal", campaign.goal],
                ["Target date", campaign.target_date],
                ["Preferred time control", campaign.time_control],
              ]
            : [["Campaign", "None"]]
        }
      />
    </div>
  );
}

export function Onboarding({
  onComplete,
  onLoadSaved,
}: {
  onComplete: (config: SavedConfiguration) => void;
  onLoadSaved: () => void;
}) {
  const [step, setStep] = useState(0);
  const [draft, setDraft] = useState(emptyDraft);
  const [validationAttempt, setValidationAttempt] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const submitted = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const failureMessage = useRef<HTMLParagraphElement>(null);
  const errors = validationAttempt ? validate(draft)[step] : {};
  const current = steps[step];

  useEffect(() => {
    heading.current?.focus();
  }, [step]);

  useEffect(() => {
    if (validationAttempt)
      form.current
        ?.querySelector<HTMLElement>('[aria-invalid="true"]')
        ?.focus();
  }, [validationAttempt]);

  useEffect(() => {
    if (error) failureMessage.current?.focus();
  }, [error]);

  function goTo(next: number) {
    setValidationAttempt(0);
    setError("");
    setConflict(false);
    setStep(next);
  }

  function edit(patch: Partial<Draft>) {
    setDraft((current) => ({ ...current, ...patch }));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitted.current || conflict) return;
    if (step < 3) {
      if (Object.keys(validate(draft)[step]).length)
        setValidationAttempt((attempt) => attempt + 1);
      else goTo(step + 1);
      return;
    }
    submitted.current = true;
    setSaving(true);
    setError("");
    setConflict(false);
    try {
      onComplete(await saveConfiguration(toConfiguration(draft), "POST"));
    } catch (failure) {
      const alreadyComplete =
        failure instanceof ConfigurationError && failure.status === 409;
      setConflict(alreadyComplete);
      setError(
        alreadyComplete
          ? "Setup is already complete in another window."
          : "Unable to save setup. Your entries are still here. Try again.",
      );
    } finally {
      submitted.current = false;
      setSaving(false);
    }
  }

  return (
    <section className="onboarding">
      <header className="setup-intro">
        <h1>Set up ChessForge</h1>
        <p>
          Create your player profile, set a regular training schedule and choose
          an optional campaign.
        </p>
      </header>
      <ol
        className="onboarding-progress"
        aria-label="Setup progress"
        role="list"
      >
        {steps.map(({ label }, index) => (
          <li
            key={label}
            aria-current={index === step ? "step" : undefined}
            data-complete={index < step}
          >
            <span className="setup-step-marker" aria-hidden="true">
              {index < step ? <Icon name="check" /> : index + 1}
            </span>
            <span>
              {index < step && <span className="sr-only">Completed: </span>}
              {label}
            </span>
          </li>
        ))}
      </ol>
      <Card className="setup-card">
        <form
          ref={form}
          className="setup-form"
          aria-labelledby="setup-step-heading"
          onSubmit={(event) => void submit(event)}
          noValidate
        >
          <div className="setup-step-head">
            <p className="setup-kicker">
              Step {step + 1} of {steps.length}
            </p>
            <h2 id="setup-step-heading" ref={heading} tabIndex={-1}>
              <Icon name={current.icon} />
              {current.heading}
            </h2>
            <p className="setup-step-description">{current.description}</p>
          </div>
          {step === 0 && (
            <div className="setup-profile">
              <ProfileFields
                draft={draft}
                edit={edit}
                errors={errors}
                showPlaceholders
              />
            </div>
          )}
          {step === 1 && (
            <ScheduleFields draft={draft} edit={edit} errors={errors} />
          )}
          {step === 2 && (
            <div className="setup-campaign">
              <CampaignFields draft={draft} edit={edit} errors={errors} />
            </div>
          )}
          {step === 3 && <Summary draft={draft} />}
          {error && (
            <p
              className="setup-error"
              role="alert"
              ref={failureMessage}
              tabIndex={-1}
            >
              {error}
            </p>
          )}
          <span
            className="sr-only"
            role="status"
            aria-label="Setup save status"
          >
            {saving ? "Saving configuration…" : ""}
          </span>
          <div className="setup-actions" data-summary={step === 3}>
            {step > 0 && (
              <Button disabled={saving} onClick={() => goTo(step - 1)}>
                Back
              </Button>
            )}
            <div className="setup-forward">
              {step === 2 && (
                <Button
                  onClick={() => {
                    edit({ campaign: false });
                    goTo(3);
                  }}
                >
                  Skip campaign
                </Button>
              )}
              {conflict ? (
                <Button variant="primary" onClick={onLoadSaved}>
                  Open saved setup
                </Button>
              ) : (
                <Button
                  variant="primary"
                  type="submit"
                  aria-busy={saving}
                  disabled={saving}
                >
                  {step < 3
                    ? "Continue"
                    : saving
                      ? "Saving…"
                      : "Confirm and save"}
                </Button>
              )}
            </div>
          </div>
        </form>
      </Card>
      <p className="field-note">
        Your configuration can be changed later in Settings.
      </p>
    </section>
  );
}
