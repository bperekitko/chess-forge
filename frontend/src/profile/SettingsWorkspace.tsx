import { useRef, useState } from "react";
import { GameSources } from "../game-sources/GameSources";
import { BackupRecovery } from "../backup/BackupRecovery";
import { Button } from "../ui/components";
import type { SavedConfiguration } from "./configuration";
import { Settings } from "./Settings";
import "./settings.css";

const tabs = ["Configuration", "Game Sources", "Backup & Recovery"];

export function SettingsWorkspace({
  saved,
  onSaved,
  visible,
}: {
  saved: SavedConfiguration;
  onSaved: (configuration: SavedConfiguration) => void;
  visible: boolean;
}) {
  const [selected, setSelected] = useState(0);
  const buttons = useRef<(HTMLButtonElement | null)[]>([]);
  return (
    <div hidden={!visible} className="settings-workspace">
      <div
        role="tablist"
        aria-label="Settings sections"
        className="settings-tabs"
      >
        {tabs.map((label, index) => (
          <Button
            key={label}
            id={`settings-tab-${index}`}
            role="tab"
            aria-selected={selected === index}
            aria-controls={`settings-panel-${index}`}
            tabIndex={selected === index ? 0 : -1}
            ref={(button) => {
              buttons.current[index] = button;
            }}
            onClick={() => setSelected(index)}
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
              setSelected(next);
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
        {visible && selected === 2 && <BackupRecovery />}
      </div>
    </div>
  );
}
