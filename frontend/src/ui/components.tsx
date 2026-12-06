import type {
  ButtonHTMLAttributes,
  MouseEventHandler,
  ReactNode,
  Ref,
} from "react";

export function Button({
  className,
  variant = "secondary",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "destructive";
  ref?: Ref<HTMLButtonElement>;
}) {
  const variantClass = variant === "secondary" ? "" : ` button-${variant}`;
  return (
    <button
      type="button"
      className={`button${variantClass}${className ? ` ${className}` : ""}`}
      {...props}
    />
  );
}

export function Card({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={className ? `card ${className}` : "card"}>
      {children}
    </section>
  );
}

export function PageHeader({
  title,
  description,
  headingRef,
}: {
  title: string;
  description: string;
  headingRef: Ref<HTMLHeadingElement>;
}) {
  return (
    <header className="page-header">
      <h1 ref={headingRef} tabIndex={-1}>
        {title}
      </h1>
      <p>{description}</p>
    </header>
  );
}

export function NavigationItem({
  href,
  active,
  onClick,
  children,
}: {
  href: string;
  active: boolean;
  onClick: MouseEventHandler<HTMLAnchorElement>;
  children: ReactNode;
}) {
  return (
    <a
      className="navigation-item"
      href={href}
      aria-current={active ? "page" : undefined}
      onClick={onClick}
    >
      {children}
    </a>
  );
}

export function StatusIndicator({
  tone,
  children,
}: {
  tone: "success" | "warning" | "error";
  children: ReactNode;
}) {
  return (
    <span className="status-indicator" data-tone={tone}>
      <span className="status-dot" aria-hidden="true" />
      {children}
    </span>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <Card>
      <div className="empty-state">
        <span className="chess-mark" aria-hidden="true">
          ♞
        </span>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </Card>
  );
}

export function LoadingState({ label }: { label: string }) {
  return <StatusIndicator tone="warning">{label}</StatusIndicator>;
}

export function ErrorState({ label }: { label: string }) {
  return <StatusIndicator tone="error">{label}</StatusIndicator>;
}
