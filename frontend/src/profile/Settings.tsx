import { useEffect, useState } from "react";
import { Icon } from "../ui/Icon";
import { Button, Card, StatusIndicator } from "../ui/components";
import {
  ConfigurationError,
  loadConfiguration,
  saveConfiguration,
  toConfiguration,
  toDraft,
  validate,
  type Draft,
  type SavedConfiguration,
} from "./configuration";
import { CampaignFields, ProfileFields, ScheduleFields } from "./Fields";

type SaveState = "idle" | "saving" | "saved" | "error" | "conflict";

export function Settings({
  saved,
  onSaved,
  visible,
}: {
  saved: SavedConfiguration;
  onSaved: (config: SavedConfiguration) => void;
  visible: boolean;
}) {
  const [draft, setDraft] = useState(() => toDraft(saved));
  const [state, setState] = useState<SaveState>("saved");
  const errors = validate(draft);
  const valid = errors.every((section) => Object.keys(section).length === 0);
  const payload = JSON.stringify(toConfiguration(draft));
  const dirty =
    payload !==
    JSON.stringify({
      profile: saved.profile,
      schedule: saved.schedule,
      campaign: saved.campaign,
    });

  useEffect(() => {
    if (!valid || !dirty || !["idle", "saved"].includes(state)) return;
    const timer = window.setTimeout(() => {
      setState("saving");
      const data = JSON.parse(payload) as Omit<SavedConfiguration, "revision">;
      void saveConfiguration({ ...data, revision: saved.revision }, "PUT").then(
        (result) => {
          onSaved(result);
          setState("saved");
        },
        (failure: unknown) =>
          setState(
            failure instanceof ConfigurationError && failure.status === 409
              ? "conflict"
              : "error",
          ),
      );
    }, 350);
    return () => window.clearTimeout(timer);
  }, [dirty, valid, payload, saved.revision, onSaved, state]);

  function edit(patch: Partial<Draft>) {
    setDraft((current) => ({ ...current, ...patch }));
    setState((current) =>
      current === "saving" || current === "conflict" ? current : "idle",
    );
  }

  async function reload() {
    setState("saving");
    try {
      const config = await loadConfiguration();
      if (!config) throw new Error("Missing saved configuration.");
      setDraft(toDraft(config));
      onSaved(config);
      setState("saved");
    } catch {
      setState("conflict");
    }
  }

  const status =
    state === "saving"
      ? "Saving…"
      : state === "conflict"
        ? "Unable to save. Settings changed in another window."
        : !valid
          ? "Fix validation errors to save your changes."
          : state === "error"
            ? "Unable to save. Your edits are still here."
            : dirty
              ? "Saving…"
              : "Saved";

  return (
    <div hidden={!visible} className="settings-sections">
      <div
        className="settings-status"
        data-status={
          status === "Saved"
            ? "saved"
            : status === "Saving…"
              ? "saving"
              : "attention"
        }
      >
        <div role="status" aria-label="Settings save status">
          <StatusIndicator
            tone={
              state === "error" || state === "conflict" || !valid
                ? "error"
                : dirty || state === "saving"
                  ? "warning"
                  : "success"
            }
          >
            {status}
          </StatusIndicator>
        </div>
        {state === "error" && valid && (
          <Button onClick={() => setState("idle")}>Retry save</Button>
        )}
        {state === "conflict" && (
          <Button onClick={() => void reload()}>
            Discard edits and load saved settings
          </Button>
        )}
      </div>
      <Card>
        <h2 className="configuration-heading">
          <Icon name="profile" />
          Player Profile
        </h2>
        <ProfileFields draft={draft} edit={edit} errors={errors[0]} />
      </Card>
      <Card className="settings-schedule">
        <h2 className="configuration-heading">
          <Icon name="calendar" />
          Training Schedule
        </h2>
        <ScheduleFields
          draft={draft}
          edit={edit}
          errors={errors[1]}
          showBudgetIcon
        />
      </Card>
      <Card>
        <h2 className="configuration-heading">
          <Icon name="flag" />
          Optional Campaign
        </h2>
        <CampaignFields draft={draft} edit={edit} errors={errors[2]} />
      </Card>
    </div>
  );
}
