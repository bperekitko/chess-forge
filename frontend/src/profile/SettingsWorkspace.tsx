import { useRef } from "react";
import { EngineSettings } from "../engines/EngineSettings";
import { GameSources } from "../game-sources/GameSources";
import { BackupRecovery } from "../backup/BackupRecovery";
import { Button } from "../ui/components";
import type { SavedConfiguration } from "./configuration";
import { Settings } from "./Settings";
import "./settings.css";

const tabs = [
  ["configuration", "Configuration"],
  ["game-sources", "Game Sources"],
  ["engine", "Engine"],
  ["backup", "Backup & Recovery"],
] as const;
type Section = (typeof tabs)[number][0];

export function SettingsWorkspace({
  saved,
  onSaved,
  visible,
  section,
  onSection,
}: {
  saved: SavedConfiguration;
  onSaved: (configuration: SavedConfiguration) => void;
  visible: boolean;
  section: string | null;
  onSection: (section: Section) => void;
}) {
  const selected = Math.max(
    0,
    tabs.findIndex(([key]) => key === section),
  );
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  return (
    <div
      hidden={!visible}
      className="settings-workspace"
      data-engine={visible && selected === 2 ? "true" : undefined}
    >
      <div
        role="tablist"
        aria-label="Settings sections"
        className="settings-tabs"
      >
        {tabs.map(([key, label], index) => (
          <Button
            key={key}
            id={`settings-tab-${index}`}
            role="tab"
            aria-selected={selected === index}
            aria-controls={`settings-panel-${index}`}
            tabIndex={selected === index ? 0 : -1}
            ref={(button) => {
              buttons.current[index] = button;
            }}
            onClick={() => onSection(key)}
            onKeyDown={(event) => {
              const next =
                event.key === "Home"
                  ? 0
                  : event.key === "End"
                    ? tabs.length - 1
                    : ["ArrowLeft", "ArrowRight"].includes(event.key)
                      ? (index +
                          (event.key === "ArrowRight" ? 1 : -1) +
                          tabs.length) %
                        tabs.length
                      : null;
              if (next === null) return;
              event.preventDefault();
              onSection(tabs[next][0]);
              buttons.current[next]?.focus();
            }}
          >
            {label}
          </Button>
        ))}
      </div>
      <div
        role="tabpanel"
        aria-labelledby="settings-tab-0"
        id="settings-panel-0"
        hidden={selected !== 0}
      >
        <Settings
          saved={saved}
          onSaved={onSaved}
          visible={visible && selected === 0}
        />
      </div>
      <div
        role="tabpanel"
        aria-labelledby="settings-tab-1"
        id="settings-panel-1"
        hidden={selected !== 1}
      >
        {visible && selected === 1 && <GameSources />}
      </div>
      <div
        role="tabpanel"
        aria-labelledby="settings-tab-2"
        id="settings-panel-2"
        hidden={selected !== 2}
      >
        {visible && selected === 2 && <EngineSettings />}
      </div>
      <div
        role="tabpanel"
        aria-labelledby="settings-tab-3"
        id="settings-panel-3"
        hidden={selected !== 3}
      >
        {visible && selected === 3 && <BackupRecovery />}
      </div>
    </div>
  );
}
