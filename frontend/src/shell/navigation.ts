import { useEffect, useState, type MouseEvent } from "react";

export const routes = [
  { path: "/", key: "overview" },
  { path: "/training", key: "training" },
  { path: "/calendar", key: "calendar" },
  { path: "/library", key: "library" },
  { path: "/settings", key: "settings" },
] as const;

export function useNavigation() {
  const [pathname, setPathname] = useState(() => window.location.pathname);

  useEffect(() => {
    const onPopState = () => setPathname(window.location.pathname);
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
    if (path === pathname && !window.location.search && !window.location.hash)
      return;
    if (replace) window.history.replaceState(null, "", path);
    else window.history.pushState(null, "", path);
    setPathname(path);
  }

  return { pathname, followLink, navigate };
}
