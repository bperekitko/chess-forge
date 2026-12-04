import { useEffect, useRef, useState } from "react";
import { Calendar } from "./calendar/Calendar";
import { Library } from "./library/Library";
import { TodayMission } from "./planner/TodayMission";
import { Training } from "./planner/Training";
import {
  dayLabel,
  loadConfiguration,
  type SavedConfiguration,
} from "./profile/configuration";
import { Onboarding } from "./profile/Onboarding";
import { Settings } from "./profile/Settings";
import { BackendStatus } from "./shell/BackendStatus";
import { messages } from "./shell/messages";
import { routes, useNavigation } from "./shell/navigation";
import { Button, Card, NavigationItem, PageHeader } from "./ui/components";

export function App() {
  const { pathname, followLink, navigate } = useNavigation();
  const [saved, setSaved] = useState<SavedConfiguration | null | undefined>(
    undefined,
  );
  const [loadError, setLoadError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const route = routes.find(({ path }) => path === pathname);
  const page = route ? messages.pages[route.key] : undefined;
  const title = page?.title ?? messages.missingTitle;
  const heading = useRef<HTMLHeadingElement>(null);
  const previousPath = useRef(pathname);
  const previousSetup = useRef(false);
  const configured = Boolean(saved);

  useEffect(() => {
    const controller = new AbortController();
    void loadConfiguration(controller.signal).then(
      (result) => {
        if (!controller.signal.aborted) setSaved(result);
      },
      () => {
        if (!controller.signal.aborted) setLoadError(true);
      },
    );
    return () => controller.abort();
  }, [attempt]);

  useEffect(() => {
    document.title =
      saved === null
        ? `Set up | ${messages.brand}`
        : `${title} | ${messages.brand}`;
    if (
      configured &&
      (previousSetup.current || previousPath.current !== pathname)
    ) {
      heading.current?.focus();
    }
    previousSetup.current = saved === null;
    previousPath.current = pathname;
  }, [configured, pathname, saved, title]);

  function reload() {
    setSaved(undefined);
    setLoadError(false);
    setAttempt((value) => value + 1);
  }

  return (
    <div className="app-shell">
      <a className="skip-link" href="#workspace">
        {messages.skip}
      </a>
      <aside className="sidebar">
        <div className="brand">
          <span className="chess-mark" aria-hidden="true">
            ♞
          </span>
          <span>{messages.brand}</span>
        </div>
        {saved && (
          <nav className="navigation" aria-label={messages.navigation}>
            {routes.map(({ path, key }) => (
              <NavigationItem
                key={path}
                href={path}
                active={pathname === path}
                onClick={(event) => followLink(event, path)}
              >
                {messages.pages[key].title}
              </NavigationItem>
            ))}
          </nav>
        )}
        <BackendStatus />
      </aside>

      <main className="workspace" id="workspace" tabIndex={-1}>
        {saved === undefined &&
          (loadError ? (
            <Card>
              <p role="alert">Unable to load your configuration.</p>
              <Button onClick={reload}>Retry loading setup</Button>
            </Card>
          ) : (
            <p className="field-note">Loading configuration…</p>
          ))}
        {saved === null && (
          <Onboarding
            onComplete={(config) => {
              navigate("/", true);
              setSaved(config);
            }}
            onLoadSaved={() => {
              navigate("/", true);
              reload();
            }}
          />
        )}
        {saved && (
          <>
            <PageHeader
              title={title}
              description={page?.description ?? messages.missingDescription}
              headingRef={heading}
            />
            <Settings
              saved={saved}
              onSaved={setSaved}
              visible={route?.key === "settings"}
            />
            <div hidden={route?.key !== "overview"}>
              <TodayMission visible={route?.key === "overview"} />
            </div>
            {route?.key === "overview" && (
              <Card>
                <h2 className="configuration-heading">Player profile</h2>
                <dl className="configuration-summary">
                  <div>
                    <dt>Display name</dt>
                    <dd>{saved.profile.display_name}</dd>
                  </div>
                  {saved.profile.chess_com_username && (
                    <div>
                      <dt>Chess.com username</dt>
                      <dd>{saved.profile.chess_com_username}</dd>
                    </div>
                  )}
                  {saved.profile.rating !== null && (
                    <div>
                      <dt>Current rating</dt>
                      <dd>{saved.profile.rating}</dd>
                    </div>
                  )}
                  <div>
                    <dt>Training days</dt>
                    <dd>{saved.schedule.days.map(dayLabel).join(", ")}</dd>
                  </div>
                  <div>
                    <dt>Weekly training budget</dt>
                    <dd>
                      {saved.schedule.days.length *
                        saved.schedule.session_minutes}{" "}
                      minutes
                    </dd>
                  </div>
                  {saved.campaign && (
                    <>
                      <div>
                        <dt>Campaign goal</dt>
                        <dd>{saved.campaign.goal}</dd>
                      </div>
                      <div>
                        <dt>Target date</dt>
                        <dd>{saved.campaign.target_date}</dd>
                      </div>
                      <div>
                        <dt>Preferred time control</dt>
                        <dd>{saved.campaign.time_control}</dd>
                      </div>
                    </>
                  )}
                </dl>
              </Card>
            )}
            {route?.key === "calendar" && <Calendar />}
            {route?.key === "library" && <Library />}
            {route?.key === "training" && <Training />}
          </>
        )}
      </main>
    </div>
  );
}
