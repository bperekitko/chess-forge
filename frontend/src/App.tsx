import { useEffect, useRef } from "react";
import { BackendStatus } from "./shell/BackendStatus";
import { messages } from "./shell/messages";
import { routes, useNavigation } from "./shell/navigation";
import { EmptyState, NavigationItem, PageHeader } from "./ui/components";

export function App() {
  const { pathname, followLink } = useNavigation();
  const route = routes.find(({ path }) => path === pathname);
  const page = route ? messages.pages[route.key] : undefined;
  const title = page?.title ?? messages.missingTitle;
  const heading = useRef<HTMLHeadingElement>(null);
  const previousPath = useRef(pathname);

  useEffect(() => {
    document.title = `${title} | ${messages.brand}`;
    if (previousPath.current !== pathname) {
      previousPath.current = pathname;
      heading.current?.focus();
    }
  }, [pathname, title]);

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
        <BackendStatus />
      </aside>

      <main className="workspace" id="workspace" tabIndex={-1}>
        <PageHeader
          title={title}
          description={page?.description ?? messages.missingDescription}
          headingRef={heading}
        />
        {page && (
          <EmptyState
            title={page.emptyTitle}
            description={page.emptyDescription}
          />
        )}
      </main>
    </div>
  );
}
