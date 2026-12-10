import { useEffect, useId, useRef, type ReactNode } from "react";
import { X } from "lucide-react";
import { Button } from "../ui/components";
import type { Candidate, GameEvidence } from "./api";

export function utc(
  seconds: number | null | undefined,
  fallback = "Unavailable",
) {
  return seconds == null
    ? fallback
    : `${new Date(seconds * 1000).toISOString().slice(0, 19).replace("T", " ")} UTC`;
}

export function gameTitle(game: GameEvidence) {
  return `${game.white ?? "Unknown White"} vs ${game.black ?? "Unknown Black"}`;
}

export function gameFacts(game: GameEvidence) {
  const result = game.result === "1/2-1/2" ? "½–½" : game.result;
  return [
    game.played_on ?? "Date unavailable",
    result ?? "Result unavailable",
  ].join(" · ");
}

export function candidateFacts(candidate: Candidate) {
  return [
    gameFacts(candidate),
    candidate.user_color ? `Playing as ${candidate.user_color}` : null,
    candidate.started_at_ms == null
      ? null
      : utc(candidate.started_at_ms / 1000),
  ]
    .filter(Boolean)
    .join(" · ");
}

export const fields = (names: string[]) =>
  names
    .map((name) => {
      const labels: Record<string, string> = {
        played_on: "game date",
        user_color: "playing color",
        started_at_ms: "start time",
        ended_at_ms: "end time",
        source_identity: "provider identity",
        original_pgn: "original PGN",
        eco: "ECO",
        initial_clock_ms: "initial clock",
        increment_ms: "increment",
      };
      return labels[name] ?? name.replaceAll("_", " ");
    })
    .join(", ");

export function SourceDialog({
  title,
  onClose,
  blocked = false,
  compact = false,
  children,
}: {
  title: string;
  onClose: () => void;
  blocked?: boolean;
  compact?: boolean;
  children: ReactNode;
}) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    const node = dialog.current;
    const trigger = document.activeElement;
    node?.showModal();
    return () => {
      node?.close();
      if (trigger instanceof HTMLElement && trigger.isConnected)
        trigger.focus();
    };
  }, []);
  useEffect(() => heading.current?.focus(), [title]);
  return (
    <dialog
      className="source-dialog"
      data-compact={compact || undefined}
      aria-labelledby={id}
      ref={dialog}
      onCancel={(event) => {
        event.preventDefault();
        if (!blocked) onClose();
      }}
    >
      <div className="source-row source-spread">
        <h2 ref={heading} id={id} tabIndex={-1}>
          {title}
        </h2>
        <Button
          className="source-quiet"
          aria-label="Close dialog"
          disabled={blocked}
          onClick={onClose}
        >
          <X size={18} aria-hidden="true" />
        </Button>
      </div>
      {children}
    </dialog>
  );
}

export function Actions({ children }: { children: ReactNode }) {
  return <div className="source-actions">{children}</div>;
}

export function Notice({
  children,
  error = false,
}: {
  children: ReactNode;
  error?: boolean;
}) {
  return (
    <p
      className={error ? "source-error" : "source-muted"}
      role={error ? "alert" : undefined}
    >
      {children}
    </p>
  );
}
