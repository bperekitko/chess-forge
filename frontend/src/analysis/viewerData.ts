import { useEffect, useState } from "react";
import { request, type Color } from "../game-sources/api";
import type { RecentGame } from "./api";

export interface ReplayPosition {
  placement: string;
  turn: Color;
  fullmove: number;
  check_square: string | null;
  mate: boolean;
}
export interface GameDetail extends Pick<
  RecentGame,
  | "id"
  | "user_color"
  | "white_name"
  | "black_name"
  | "white_rating"
  | "black_rating"
  | "played_on"
  | "result"
  | "time_control"
> {
  primary_source: {
    provider: RecentGame["provider"];
    pgn_filename: string | null;
  };
  opening: string | null;
  eco: string | null;
  termination: string | null;
  rated: boolean | null;
  time_class: string | null;
  notes: string | null;
  initial_clock_ms: number | null;
  moves: {
    san: string;
    uci: string;
    clock_remaining_ms: number | null;
    elapsed_ms: number | null;
  }[];
}

interface Run {
  id: string;
  game_id: string;
  status: "incomplete" | "completed" | "failed" | "cancelled";
  created_at_ms: number;
  job_status: "queued" | "running" | "paused" | null;
  engine_name: string;
  engine_version: string;
  engine_sha256: string;
  failure: string | null;
  incomplete_reason: string | null;
  coverage: {
    positions_recorded: number;
    moves_recorded: number;
    positions_eligible: number;
    positions_total: number;
    eligibility: "unusable" | "partial" | "eligible";
    comparable: boolean;
  };
}

interface Observation {
  position_index: number;
  purpose: string;
  root_move: string | null;
  eligibility: string;
  terminal_outcome: Color | "draw" | null;
  terminal_reason: string | null;
  lines: {
    rank: number;
    cp: number | null;
    mate: number | null;
    mate_winner: Color | null;
    bound: string | null;
  }[];
}

interface MoveEvidence {
  ply: number;
  verification_status: "verified" | "pending" | "unresolved";
  verified_classification: string | null;
  preliminary_classification: string | null;
  unresolved_reason: string | null;
}

interface Evidence {
  run: Pick<Run, "id" | "game_id" | "status">;
  positions: Observation[];
  moves: MoveEvidence[];
  critical: {
    id: string;
    supersedes_id: string | null;
    move_ply: number | null;
    flag: string;
    provenance: string;
    verification_status: string;
  }[];
}

export function defaultRun(runs: Run[]) {
  return (
    runs.find(
      (run) =>
        run.status === "completed" &&
        run.coverage.eligibility === "eligible" &&
        run.coverage.comparable,
    ) ??
    runs.find(
      (run) =>
        run.coverage.positions_recorded > 0 || run.coverage.moves_recorded > 0,
    ) ??
    runs[0]
  );
}

export function runLabel(run: Run) {
  const status =
    run.status === "incomplete" ? (run.job_status ?? run.status) : run.status;
  return `${new Date(run.created_at_ms).toLocaleString()} · ${run.engine_name} ${run.engine_version} · ${status} · ${run.coverage.eligibility} (${run.coverage.positions_eligible}/${run.coverage.positions_total})`;
}

type Evaluation =
  | { kind: "cp"; cp: number; label: string }
  | { kind: "mate" | "terminal"; outcome: Color | "draw"; label: string };

export function evaluations(evidence: Evidence | undefined, length: number) {
  const result = Array<Evaluation | undefined>(length).fill(undefined);
  for (const observation of evidence?.positions ?? []) {
    const index = observation.position_index;
    if (
      index < 0 ||
      index >= length ||
      observation.purpose !== "standard" ||
      observation.root_move !== null ||
      observation.eligibility !== "eligible"
    )
      continue;
    const outcome = observation.terminal_outcome;
    if (outcome) {
      const reason = observation.terminal_reason?.replaceAll("_", " ");
      const label =
        outcome === "draw"
          ? "Draw"
          : outcome === "white"
            ? "White wins"
            : "Black wins";
      result[index] = {
        kind: "terminal",
        outcome,
        label: reason ? `${label} · ${reason}` : label,
      };
      continue;
    }
    const line = observation.lines.find(
      ({ rank, bound }) => rank === 1 && bound === null,
    );
    if (line?.mate != null && line.mate_winner) {
      result[index] = {
        kind: "mate",
        outcome: line.mate_winner,
        label: `${line.mate_winner === "white" ? "White" : "Black"} mates in ${Math.abs(line.mate)}`,
      };
    } else if (line?.cp != null) {
      result[index] = {
        kind: "cp",
        cp: line.cp,
        label: `${line.cp > 0 ? "+" : ""}${(line.cp / 100).toFixed(2)}`,
      };
    }
  }
  return result;
}

export function classification(move: MoveEvidence | undefined) {
  if (!move) return "";
  if (move.verification_status === "verified")
    return move.verified_classification
      ? `Verified ${move.verified_classification}`
      : "Verified";
  const preliminary = move.preliminary_classification
    ? `Preliminary ${move.preliminary_classification}`
    : "";
  return move.verification_status === "unresolved"
    ? [preliminary, "Unresolved"].filter(Boolean).join(" · ")
    : preliminary;
}

export function significantPlies(evidence: Evidence | undefined) {
  const flags = evidence?.critical ?? [];
  const superseded = new Set(flags.map((flag) => flag.supersedes_id));
  const significant = new Set<number>();
  for (const flag of flags) {
    if (
      (flag.flag === "significant_mistake" ||
        flag.provenance.split(",").includes("significant_mistake")) &&
      flag.move_ply !== null &&
      !superseded.has(flag.id) &&
      flag.verification_status !== "rejected"
    )
      significant.add(flag.move_ply);
  }
  for (const move of evidence?.moves ?? []) {
    const label =
      move.verification_status === "verified"
        ? move.verified_classification
        : move.preliminary_classification;
    if (label === "mistake" || label === "blunder") significant.add(move.ply);
  }
  return [...significant].sort((a, b) => a - b);
}

const pollInterval = 4000;

export function useViewerData(
  gameId: string,
  explicitRun: string | null,
  valid: boolean,
  visible: boolean,
) {
  const [detail, setDetail] = useState<GameDetail>();
  const [positions, setPositions] = useState<ReplayPosition[]>();
  const [gameError, setGameError] = useState("");
  const [runError, setRunError] = useState("");
  const [runs, setRuns] = useState<Run[]>();
  const [snapshots, setSnapshots] = useState<Record<string, Evidence>>({});
  const [evidenceError, setEvidenceError] = useState<{
    id: string;
    message: string;
  }>();
  const selected =
    explicitRun === null
      ? defaultRun(runs ?? [])
      : runs?.find((run) => run.id === explicitRun);
  const selectedId = selected?.id;
  const status = selected?.status;
  const activeJob = selected?.job_status != null;
  const evidence = selectedId ? snapshots[selectedId] : undefined;
  const finalized =
    evidence !== undefined && evidence.run.status !== "incomplete";

  useEffect(() => {
    if (!valid) return;
    const controller = new AbortController();
    const signal = controller.signal;
    const path = `/api/games/${gameId}`;
    void request<GameDetail>(path, { signal })
      .then(async (game) => {
        if (signal.aborted) return;
        setDetail(game);
        const replay = await request<ReplayPosition[]>(path + "/replay", {
          signal,
        });
        if (replay.length !== game.moves.length + 1) {
          throw new Error("Recorded moves and replay positions disagree.");
        }
        if (!signal.aborted) setPositions(replay);
      })
      .catch((error: unknown) => {
        if (!signal.aborted)
          setGameError(
            error instanceof Error ? error.message : "Unable to load game.",
          );
      });
    return () => controller.abort();
  }, [gameId, valid]);

  useEffect(() => {
    if (!detail || !visible) return;
    const controller = new AbortController();
    const signal = controller.signal;
    let timer: ReturnType<typeof setTimeout>;
    let active = false;
    async function refresh() {
      try {
        const history = await request<Run[]>(`/api/games/${gameId}/analysis`, {
          signal,
        });
        if (signal.aborted) return;
        active = history.some(
          (run) => run.status === "incomplete" && run.job_status !== null,
        );
        setRuns(history);
        setRunError("");
      } catch (error) {
        if (!signal.aborted)
          setRunError(
            error instanceof Error
              ? error.message
              : "Unable to load run history.",
          );
      } finally {
        if (!signal.aborted && active)
          timer = setTimeout(() => void refresh(), pollInterval);
      }
    }
    void refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [detail, gameId, visible]);

  useEffect(() => {
    if (!selectedId || !visible || finalized) return;
    const id = selectedId;
    const controller = new AbortController();
    const signal = controller.signal;
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      let active = status === "incomplete" && activeJob;
      try {
        const snapshot = await request<Evidence>(`/api/analysis/runs/${id}`, {
          signal,
        });
        if (signal.aborted) return;
        if (snapshot.run.game_id !== gameId || snapshot.run.id !== id)
          throw new Error("Analysis run does not belong to this game.");
        active = active && snapshot.run.status === "incomplete";
        setSnapshots((previous) => ({ ...previous, [id]: snapshot }));
        setEvidenceError(undefined);
      } catch (error) {
        if (!signal.aborted)
          setEvidenceError({
            id,
            message:
              error instanceof Error
                ? error.message
                : "Unable to load run evidence.",
          });
      } finally {
        if (!signal.aborted && active)
          timer = setTimeout(() => void refresh(), pollInterval);
      }
    }
    void refresh();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [activeJob, finalized, gameId, selectedId, status, visible]);

  return {
    detail,
    positions,
    gameError,
    runs,
    selected,
    evidence,
    runError:
      runError ||
      (evidenceError?.id === selectedId ? evidenceError?.message : undefined),
  };
}
