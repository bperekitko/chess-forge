import { useEffect, useEffectEvent, useRef, useState } from "react";
import { PlannerRequestError, plannerRequest } from "../planner/plans";
import type { RecordFields, Session } from "./session";

type Drafts = Record<string, RecordFields>;

export function useRecordDrafts(
  session: Session,
  onSaved: (exerciseId: string, record: RecordFields) => void,
) {
  const { id } = session;
  const key = `chessforge:records:${id}`;
  const [drafts, setDrafts] = useState<Drafts>(() => {
    try {
      return JSON.parse(sessionStorage.getItem(key) ?? "{}") as Drafts;
    } catch {
      return {};
    }
  });
  const latest = useRef(drafts);
  const saving = useRef(false);
  const [warning, setWarning] = useState("");
  const [conflicts, setConflicts] = useState<string[]>([]);

  function discard(exerciseId: string) {
    const next = { ...latest.current };
    delete next[exerciseId];
    store(next);
    setConflicts((previous) => previous.filter((id) => id !== exerciseId));
  }

  function store(next: Drafts) {
    latest.current = next;
    setDrafts(next);
    try {
      if (Object.keys(next).length)
        sessionStorage.setItem(key, JSON.stringify(next));
      else sessionStorage.removeItem(key);
      return true;
    } catch {
      return false;
    }
  }

  const flush = useEffectEvent(async () => {
    if (saving.current) return;
    saving.current = true;
    try {
      for (const [exerciseId, record] of Object.entries(latest.current)) {
        const exercise = session.exercises.find(
          (item) => item.exercise_id === exerciseId,
        );
        if (!exercise || conflicts.includes(exerciseId)) continue;
        if (exercise.status === "unfinished") {
          try {
            await plannerRequest<void>(
              `/sessions/${id}/records/${exerciseId}`,
              {
                method: "PUT",
                body: record,
              },
            );
            const progress = record.guided_progress;
            if (progress) {
              const revision = progress.revision + 1;
              const newer = latest.current[exerciseId];
              if (
                newer !== record &&
                newer?.guided_progress?.revision === progress.revision
              ) {
                store({
                  ...latest.current,
                  [exerciseId]: {
                    ...newer,
                    guided_progress: { ...newer.guided_progress, revision },
                  },
                });
              }
              onSaved(exerciseId, {
                ...record,
                guided_progress: { ...progress, revision },
              });
            } else {
              onSaved(exerciseId, record);
            }
          } catch (error) {
            if (
              record.guided_progress &&
              error instanceof PlannerRequestError &&
              error.status === 409
            ) {
              setConflicts((previous) => [...previous, exerciseId]);
              continue;
            }
            setWarning("Could not save the exercise record. Retrying…");
            continue;
          }
        }
        if (latest.current[exerciseId] === record) {
          const next = { ...latest.current };
          delete next[exerciseId];
          store(next);
          setWarning("");
        }
      }
    } finally {
      saving.current = false;
    }
  });

  useEffect(() => {
    if (!Object.keys(drafts).length) return;
    const debounce = window.setTimeout(() => void flush(), 150);
    const retry = window.setInterval(() => void flush(), 1000);
    return () => {
      window.clearTimeout(debounce);
      window.clearInterval(retry);
    };
  }, [drafts]);

  return {
    drafts,
    warning,
    conflicts,
    discard,
    edit(exerciseId: string, record: RecordFields) {
      if (!store({ ...latest.current, [exerciseId]: record })) {
        setWarning(
          "Draft recovery is unavailable in this browser. Keep this page open until the record is saved.",
        );
      }
    },
  };
}
