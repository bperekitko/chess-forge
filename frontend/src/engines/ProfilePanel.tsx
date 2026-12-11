import { useId } from "react";
import { Button, Card, StatusIndicator } from "../ui/components";
import {
  profileKeys,
  profileLabel,
  profiles,
  type Fault,
  type Profile,
  type ResourceStatus,
  type Values,
} from "./api";
import type { useEngineQuery } from "./queries";
import {
  FaultNotice,
  Heading,
  Notice,
  ReadState,
  type Confirmation,
} from "./shared";

export interface Draft {
  profile: Profile;
  threads: string;
  hash: string;
}

export function profileDraft(
  profile: Profile,
  saved: Values | null | undefined,
): Draft {
  return {
    profile,
    threads: saved?.threads.toString() ?? "",
    hash: saved?.hash_mib.toString() ?? "",
  };
}

function allocation(values: Values) {
  return `${values.threads} threads · ${values.hash_mib} MiB Hash`;
}

function validInteger(value: string, maximum: number) {
  return /^\d+$/.test(value) && Number(value) >= 1 && Number(value) <= maximum;
}

export function ProfilePanel({
  resources,
  effectiveThreads,
  engineAvailable,
  busy,
  fault,
  draft,
  setDraft,
  confirm,
  apply,
}: {
  resources: ReturnType<typeof useEngineQuery<ResourceStatus>>;
  effectiveThreads: number | null;
  engineAvailable: boolean;
  busy: boolean;
  fault?: Fault;
  draft: Draft | null;
  setDraft: (draft: Draft | null) => void;
  confirm: (confirmation: Confirmation) => void;
  apply: (profile: Profile, values?: Values) => Promise<void>;
}) {
  const hint = useId();
  const data = resources.data;
  const selected = data?.requested.profile;
  const current =
    draft ?? profileDraft(selected ?? "balanced", data?.saved_custom);
  const isCustom = current.profile === "custom";
  const values = {
    threads: Number(current.threads),
    hash_mib: Number(current.hash),
  };
  const threadsValid = validInteger(
    current.threads,
    Math.min(1024, effectiveThreads ?? 1024),
  );
  const hashValid = validInteger(current.hash, 1_048_576);
  const dirty = Boolean(
    draft &&
    (current.profile !== selected ||
      (isCustom &&
        (values.threads !== data?.requested.threads ||
          values.hash_mib !== data?.requested.hash_mib))),
  );
  const invalid = isCustom && (!threadsValid || !hashValid);
  const resolved = data?.resolved;
  const picked = profiles[current.profile];
  const pendingThreads = isCustom
    ? values.threads
    : effectiveThreads != null && picked.share != null
      ? Math.max(1, Math.floor((effectiveThreads * picked.share) / 100))
      : null;
  const pendingHash = isCustom ? values.hash_mib : picked.hash;
  const pending =
    invalid || pendingThreads == null || pendingHash == null
      ? null
      : { threads: pendingThreads, hash_mib: pendingHash };

  function prepare() {
    confirm({
      area: "profile",
      title: `Apply ${profileLabel(current.profile)} profile?`,
      label: "Confirm profile",
      detail: (
        <>
          <p>
            {pending
              ? `Requested: ${allocation(pending)}.`
              : "CPU availability will be checked when Stockfish is available."}
          </p>
          <p>
            {current.profile === "maximum"
              ? "Maximum requests all available CPU threads and 1024 MiB Hash. The engine and hardware limits determine the effective settings."
              : "The engine and current hardware limits determine the effective settings."}
          </p>
        </>
      ),
      apply: () => apply(current.profile, isCustom ? values : undefined),
    });
  }

  return (
    <Card className="engine-card engine-wide">
      <div className="engine-row">
        <Heading name="Performance Profile" icon="gauge" area="profile" />
        {selected && (
          <div role="status">
            <StatusIndicator tone="success">
              {profileLabel(selected)} selected
            </StatusIndicator>
          </div>
        )}
      </div>
      {!data ? (
        <ReadState
          error={resources.error}
          retry={resources.refresh}
          loading="Loading resource settings…"
        />
      ) : (
        <>
          {resources.error && (
            <div className="engine-stack">
              <FaultNotice fault={resources.error} />
              <div>
                <Button onClick={() => void resources.refresh()}>
                  Refresh profile
                </Button>
              </div>
            </div>
          )}
          <p className="engine-muted">
            Choose how much CPU and memory Stockfish can use. The actual
            allocation is validated before every search.
          </p>
          <fieldset className="engine-profile-list" disabled={busy}>
            <legend className="sr-only">Stockfish performance profile</legend>
            {profileKeys.map((profile) => {
              const info = profiles[profile];
              const threads =
                info.share != null && effectiveThreads != null
                  ? Math.max(
                      1,
                      Math.floor((effectiveThreads * info.share) / 100),
                    )
                  : null;
              return (
                <label className="engine-profile" key={profile}>
                  <input
                    type="radio"
                    name="engine-profile"
                    value={profile}
                    checked={profile === current.profile}
                    onChange={() => setDraft({ ...current, profile })}
                    aria-label={info.label}
                  />
                  <span>
                    <strong>{info.label}</strong>
                    {profile === selected && (
                      <small className="engine-profile-selected">
                        {" "}
                        · Selected
                      </small>
                    )}
                    <small className="engine-profile-description">
                      {info.description}
                    </small>
                  </span>
                  <span className="engine-profile-values">
                    {profile === "custom" ? (
                      <small>Manual</small>
                    ) : (
                      <>
                        {threads == null
                          ? "Threads unavailable"
                          : `${threads} threads`}
                        <small>{info.hash} MiB Hash</small>
                      </>
                    )}
                  </span>
                </label>
              );
            })}
          </fieldset>
          {isCustom && (
            <>
              <div className="engine-custom">
                <label className="engine-field">
                  CPU threads
                  <input
                    type="number"
                    min={1}
                    max={Math.min(1024, effectiveThreads ?? 1024)}
                    step={1}
                    value={current.threads}
                    disabled={busy}
                    onChange={(event) =>
                      setDraft({ ...current, threads: event.target.value })
                    }
                    aria-invalid={Boolean(current.threads && !threadsValid)}
                    aria-describedby={hint}
                  />
                </label>
                <label className="engine-field">
                  Hash (MiB)
                  <input
                    type="number"
                    min={1}
                    max={1048576}
                    step={1}
                    value={current.hash}
                    disabled={busy}
                    onChange={(event) =>
                      setDraft({ ...current, hash: event.target.value })
                    }
                    aria-invalid={Boolean(current.hash && !hashValid)}
                    aria-describedby={hint}
                  />
                </label>
              </div>
              <small id={hint}>
                Enter positive whole numbers. Stockfish checks memory and UCI
                limits before saving.
              </small>
            </>
          )}
          <small>
            Saved Custom:{" "}
            {data.saved_custom
              ? allocation(data.saved_custom)
              : "No custom values saved"}
          </small>
          {isCustom && !engineAvailable && (
            <Notice>
              A validated Stockfish installation is required to save Custom
              settings.
            </Notice>
          )}
          {dirty && (
            <Notice>
              <strong>
                {profileLabel(current.profile)} awaiting confirmation
              </strong>
              <p>
                {pending
                  ? `Requested: ${allocation(pending)}`
                  : "Requested allocation is incomplete or unavailable."}
              </p>
            </Notice>
          )}
          {fault && <FaultNotice fault={fault} />}
          {data.error && <FaultNotice fault={data.error} />}
          <div className="engine-row">
            <div>
              {resolved && (
                <small>
                  Selected request: {allocation(resolved.requested)}
                </small>
              )}
              <div>
                <small>Effective settings</small>
              </div>
              <p>
                {resolved
                  ? allocation(resolved.effective)
                  : "Pending engine and hardware validation"}
              </p>
              {resolved && resolved.adjustments.length > 0 && (
                <small>
                  Adjusted to hardware or UCI limits:{" "}
                  {resolved.adjustments.join(", ")}
                </small>
              )}
            </div>
            <div className="engine-actions">
              <Button disabled={!draft || busy} onClick={() => setDraft(null)}>
                Discard changes
              </Button>
              <Button
                variant="primary"
                disabled={
                  !dirty || busy || invalid || (isCustom && !engineAvailable)
                }
                onClick={prepare}
              >
                Apply profile
              </Button>
            </div>
          </div>
        </>
      )}
    </Card>
  );
}
