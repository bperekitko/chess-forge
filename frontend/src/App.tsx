import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { GameViewer } from "./analysis/GameViewer";
import { GameLibrary } from "./analysis/GameLibrary";
import { AnalysisOverview } from "./analysis/AnalysisOverview";
import { Calendar } from "./calendar/Calendar";
import { Library } from "./library/Library";
import { Dashboard } from "./dashboard/Dashboard";
import { Training } from "./planner/Training";
import {
  loadConfiguration,
  type SavedConfiguration,
} from "./profile/configuration";
import { Onboarding } from "./profile/Onboarding";
import { SettingsWorkspace } from "./profile/SettingsWorkspace";
import { BackendStatus } from "./shell/BackendStatus";
import { Icon } from "./ui/Icon";
import { messages } from "./shell/messages";
import { routes, useNavigation } from "./shell/navigation";
import { Button, Card, NavigationItem, PageHeader } from "./ui/components";

const Weaknesses = lazy(() => import("./weaknesses/Weaknesses"));
const Performance = lazy(() => import("./performance/Performance"));

export function App() {
  const { pathname, search, settingsHref, viewerOrigin, followLink, navigate } =
    useNavigation();
  const [saved, setSaved] = useState<SavedConfiguration | null | undefined>(
    undefined,
  );
  const [loadError, setLoadError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const exerciseId = new URLSearchParams(search).get("exercise");
  const gameId = /^\/analysis\/games\/([^/]+)$/.exec(pathname)?.[1];
  const viewer = gameId !== undefined;
  const games = pathname === "/analysis/games";
  const gamesSection = games || viewer;
  const performance = pathname === "/analysis/performance";
  const weaknesses = pathname === "/analysis/weaknesses";
  const backHref =
    viewerOrigin === "/analysis" ||
    ["/analysis/performance", "/analysis/weaknesses"].includes(
      viewerOrigin?.split("?")[0] ?? "",
    )
      ? (viewerOrigin ?? "/analysis/games")
      : "/analysis/games";
  const route = routes.find(
    ({ path }) =>
      path ===
      (gamesSection || performance || weaknesses ? "/analysis" : pathname),
  );
  const page = route ? messages.pages[route.key] : undefined;
  const title = viewer
    ? "Game viewer"
    : weaknesses
      ? "Weaknesses"
      : games
        ? "Game library"
        : performance
          ? "Performance"
          : route?.key === "library"
            ? "Training Library"
            : (page?.title ?? messages.missingTitle);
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
    if (saved !== undefined) previousSetup.current = saved === null;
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
                href={key === "settings" ? settingsHref : path}
                active={route?.path === path}
                onClick={(event) =>
                  followLink(event, key === "settings" ? settingsHref : path)
                }
              >
                <Icon
                  name={
                    key === "library"
                      ? "book"
                      : key === "training"
                        ? "dumbbell"
                        : key
                  }
                />
                <span>{messages.pages[key].title}</span>
              </NavigationItem>
            ))}
          </nav>
        )}
        <BackendStatus />
      </aside>

      <main
        className="workspace"
        id="workspace"
        tabIndex={-1}
        data-page={route?.key}
      >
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
            {route?.key === "analysis" && !viewer && (
              <nav className="analysis-navigation" aria-label="Analysis">
                <NavigationItem
                  href="/analysis"
                  active={!gamesSection && !performance && !weaknesses}
                  onClick={(event) => followLink(event, "/analysis")}
                >
                  Overview
                </NavigationItem>
                <NavigationItem
                  href="/analysis/games"
                  active={gamesSection}
                  onClick={(event) => followLink(event, "/analysis/games")}
                >
                  Games
                </NavigationItem>
                <NavigationItem
                  href="/analysis/performance"
                  active={performance}
                  onClick={(event) =>
                    followLink(event, "/analysis/performance")
                  }
                >
                  Performance
                </NavigationItem>
                <NavigationItem
                  href="/analysis/weaknesses"
                  active={weaknesses}
                  onClick={(event) => followLink(event, "/analysis/weaknesses")}
                >
                  Weaknesses
                </NavigationItem>
              </nav>
            )}
            {route?.key !== "calendar" &&
              !viewer &&
              !performance &&
              !weaknesses && (
                <PageHeader
                  title={
                    route?.key === "analysis" && !games
                      ? "Analysis overview"
                      : title
                  }
                  description={
                    games
                      ? "Find, organize and analyze your imported games."
                      : route?.key === "overview"
                        ? saved.profile.display_name
                        : (page?.description ?? messages.missingDescription)
                  }
                  headingRef={heading}
                />
              )}
            <SettingsWorkspace
              saved={saved}
              onSaved={setSaved}
              visible={route?.key === "settings"}
              section={new URLSearchParams(search).get("tab")}
              onSection={(section) =>
                navigate(
                  section === "configuration"
                    ? "/settings"
                    : `/settings?tab=${section}`,
                )
              }
            />
            <Dashboard saved={saved} visible={route?.key === "overview"} />
            {route?.key === "calendar" && (
              <Calendar
                headingRef={heading}
                description={messages.pages.calendar.description}
              />
            )}
            {(games || (viewer && viewerOrigin === "/analysis/games")) && (
              <div hidden={!games}>
                <GameLibrary
                  active={games}
                  openEngine={() => navigate("/settings?tab=engine")}
                  openGame={followLink}
                />
              </div>
            )}
            {gameId !== undefined && (
              <GameViewer
                key={gameId}
                gameId={gameId}
                search={search}
                update={navigate}
                backHref={backHref}
                goBack={(event) => followLink(event, backHref)}
                headingRef={heading}
              />
            )}
            {weaknesses && (
              <Suspense fallback={<p role="status">Loading Weaknesses…</p>}>
                <Weaknesses
                  search={search}
                  navigate={navigate}
                  openGame={followLink}
                  headingRef={heading}
                />
              </Suspense>
            )}
            {performance && (
              <Suspense fallback={<p role="status">Loading Performance…</p>}>
                <Performance
                  search={search}
                  navigate={navigate}
                  openGame={followLink}
                  headingRef={heading}
                />
              </Suspense>
            )}
            {route?.key === "analysis" &&
              !gamesSection &&
              !performance &&
              !weaknesses && (
                <AnalysisOverview
                  openGame={followLink}
                  openGames={(event) => followLink(event, "/analysis/games")}
                  openSettings={(section) =>
                    navigate(`/settings?tab=${section}`)
                  }
                />
              )}
            {route?.key === "library" && <Library />}
            {route?.key === "training" && (
              <Training key={exerciseId} exerciseId={exerciseId} />
            )}
          </>
        )}
      </main>
    </div>
  );
}
