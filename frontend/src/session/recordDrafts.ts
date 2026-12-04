import { useEffect, useEffectEvent, useRef, useState } from "react";
import { plannerRequest } from "../planner/plans";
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
        if (!exercise) continue;
        if (exercise.status === "unfinished") {
          try {
            await plannerRequest<void>(
              `/sessions/${id}/records/${exerciseId}`,
              {
                method: "PUT",
                body: record,
              },
            );
            onSaved(exerciseId, record);
          } catch {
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
    edit(exerciseId: string, record: RecordFields) {
      if (!store({ ...latest.current, [exerciseId]: record })) {
        setWarning(
          "Draft recovery is unavailable in this browser. Keep this page open until the record is saved.",
        );
      }
    },
  };
}
