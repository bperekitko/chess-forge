import type { ReactNode } from "react";
import { Icon } from "../ui/Icon";
import { Button, ErrorState, LoadingState } from "../ui/components";
import type { Fault } from "./api";

export type Area = "engine" | "profile" | "benchmark" | "diagnostics";

export interface Confirmation {
  area: Area;
  title: string;
  detail: ReactNode;
  label: string;
  apply: () => Promise<void>;
}

export function Heading({
  name,
  icon,
  area,
}: {
  name: string;
  icon: "cpu" | "monitor" | "gauge" | "rating";
  area: Area | "hardware";
}) {
  return (
    <h2
      className="settings-heading"
      id={`engine-${area}-heading`}
      tabIndex={-1}
    >
      <Icon name={icon} />
      {name}
    </h2>
  );
}

export function Notice({
  tone = "warning",
  children,
  live = false,
}: {
  tone?: "warning" | "success" | "error" | "info";
  children: ReactNode;
  live?: boolean;
}) {
  return (
    <div
      className="engine-notice"
      data-tone={tone}
      role={live ? (tone === "error" ? "alert" : "status") : undefined}
    >
      {children}
    </div>
  );
}

export function FaultNotice({ fault }: { fault: Fault }) {
  return (
    <Notice tone="error" live>
      <strong>{fault.message}</strong>
      <p className="engine-code">{fault.code}</p>
    </Notice>
  );
}

export function ReadState({
  error,
  loading,
  retry,
}: {
  error?: Fault;
  loading: string;
  retry: () => void;
}) {
  return error ? (
    <div className="engine-stack">
      <div role="alert">
        <ErrorState label={error.message} />
      </div>
      <div>
        <Button onClick={retry}>Retry</Button>
      </div>
    </div>
  ) : (
    <div role="status">
      <LoadingState label={loading} />
    </div>
  );
}

export function Meter({
  label,
  value,
}: {
  label: string;
  value: number | null;
}) {
  return value == null ? null : (
    <meter
      aria-label={label}
      min={0}
      max={100}
      value={value}
      className="engine-meter"
    />
  );
}
