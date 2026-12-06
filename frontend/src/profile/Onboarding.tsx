import { useEffect, useRef, useState, type FormEvent } from "react";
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

const steps = [
  "Player Profile",
  "Training Schedule",
  "Optional Campaign",
  "Configuration Summary",
];

function Summary({ draft }: { draft: Draft }) {
  const { profile, schedule, campaign } = toConfiguration(draft);
  const items = [
    ["Display name", profile.display_name],
    ["Chess.com username", profile.chess_com_username ?? "Not provided"],
    ["Current rating", profile.rating ?? "Not provided"],
    ["Training days", schedule.days.map(dayLabel).join(", ")],
    ["Session duration", `${schedule.session_minutes} minutes`],
    [
      "Weekly budget",
      `${schedule.days.length * schedule.session_minutes} minutes`,
    ],
    ...(campaign
      ? [
          ["Campaign goal", campaign.goal],
          ["Target date", campaign.target_date],
          ["Preferred time control", campaign.time_control],
        ]
      : [["Campaign", "None"]]),
  ];
  return (
    <dl className="configuration-summary">
      {items.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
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
  const [showErrors, setShowErrors] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const submitted = useRef(false);
  const heading = useRef<HTMLHeadingElement>(null);
  const form = useRef<HTMLFormElement>(null);
  const errors = showErrors ? validate(draft)[step] : {};

  useEffect(() => {
    heading.current?.focus();
  }, [step]);

  useEffect(() => {
    if (showErrors) {
      const firstInvalid = form.current?.querySelector<HTMLElement>(
        '[aria-invalid="true"], .field-error[tabindex]',
      );
      firstInvalid?.focus();
    }
  }, [showErrors]);

  function goTo(next: number) {
    setShowErrors(false);
    setError("");
    setConflict(false);
    setStep(next);
  }

  function edit(patch: Partial<Draft>) {
    setDraft((current) => ({ ...current, ...patch }));
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (submitted.current) return;
    if (step < 3) {
      if (Object.keys(validate(draft)[step]).length) setShowErrors(true);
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
    <section className="setup">
      <header className="page-header">
        <h1>Set up ChessForge</h1>
        <ol className="setup-steps" aria-label="Setup progress">
          {steps.map((label, index) => (
            <li key={label} aria-current={index === step ? "step" : undefined}>
              {label}
            </li>
          ))}
        </ol>
      </header>
      <Card>
        <form ref={form} onSubmit={(event) => void submit(event)} noValidate>
          <p className="field-note">
            Step {step + 1} of {steps.length}
          </p>
          <h2 className="configuration-heading" ref={heading} tabIndex={-1}>
            {steps[step]}
          </h2>
          {step === 0 && (
            <ProfileFields draft={draft} edit={edit} errors={errors} />
          )}
          {step === 1 && (
            <ScheduleFields draft={draft} edit={edit} errors={errors} />
          )}
          {step === 2 && (
            <CampaignFields draft={draft} edit={edit} errors={errors} />
          )}
          {step === 3 && <Summary draft={draft} />}
          {error && (
            <p className="field-error" role="alert">
              {error}
            </p>
          )}
          <div className="configuration-actions">
            {step > 0 && (
              <Button disabled={saving} onClick={() => goTo(step - 1)}>
                Back
              </Button>
            )}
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
        </form>
      </Card>
    </section>
  );
}
