import { useEffect, useState, type MouseEvent } from "react";

export const routes = [
  { path: "/", key: "overview" },
  { path: "/training", key: "training" },
  { path: "/calendar", key: "calendar" },
  { path: "/library", key: "library" },
  { path: "/analysis", key: "analysis" },
  { path: "/settings", key: "settings" },
] as const;

function currentLocation(previousSettings = "/settings") {
  const { pathname, search } = window.location;
  return {
    pathname,
    search,
    settingsHref:
      pathname === "/settings" ? pathname + search : previousSettings,
  };
}

export function useNavigation() {
  const [{ pathname, search, settingsHref }, setLocation] = useState(() =>
    currentLocation(),
  );

  useEffect(() => {
    const onPopState = () =>
      setLocation((previous) => currentLocation(previous.settingsHref));
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, []);

  function followLink(event: MouseEvent<HTMLAnchorElement>, path: string) {
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.altKey ||
      event.shiftKey
    ) {
      return;
    }
    event.preventDefault();
    navigate(path);
  }

  function navigate(path: string, replace = false) {
    if (path === pathname + search && !window.location.hash) return;
    if (replace) window.history.replaceState(null, "", path);
    else window.history.pushState(null, "", path);
    setLocation((previous) => currentLocation(previous.settingsHref));
  }

  return { pathname, search, settingsHref, followLink, navigate };
}
