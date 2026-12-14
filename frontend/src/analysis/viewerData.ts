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

export interface Observation {
  id: string;
  attained_depth: number | null;
  requested_depth: number | null;
  incomplete_reason: string | null;
  position_index: number;
  purpose: string;
  root_move: string | null;
  eligibility: string;
  terminal_outcome: Color | "draw" | null;
  terminal_reason: string | null;
  lines: {
    rank: number;
    pv: string[];
    wins: number | null;
    draws: number | null;
    losses: number | null;
    cp: number | null;
    mate: number | null;
    mate_winner: Color | null;
    bound: string | null;
  }[];
}

export interface MoveEvidence {
  before_id: string;
  after_id: string;
  verification_id: string | null;
  verification_reference_id: string | null;
  ply: number;
  verification_status: "verified" | "pending" | "unresolved";
  verified_classification: string | null;
  preliminary_classification: string | null;
  unresolved_reason: string | null;
}

export interface Evidence {
  run: Run;
  principal_variations?: Record<string, string[]>;
  comparable_plies?: number[];
  positions: Observation[];
  moves: MoveEvidence[];
  critical: {
    id: string;
    supersedes_id: string | null;
    move_ply: number | null;
    flag: string;
    reason: string | null;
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
  return `${new Date(run.created_at_ms).toLocaleString()} · ${status} · ${run.coverage.eligibility} (${run.coverage.positions_eligible}/${run.coverage.positions_total})`;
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
    result[index] = evaluation(observation);
  }
  return result;
}

export function evaluation(observation?: Observation): Evaluation | undefined {
  if (observation?.eligibility !== "eligible") return;
  const outcome = observation.terminal_outcome;
  if (outcome) {
    const reason = observation.terminal_reason?.replaceAll("_", " ");
    const label =
      outcome === "draw"
        ? "Draw"
        : outcome === "white"
          ? "White wins"
          : "Black wins";
    return {
      kind: "terminal",
      outcome,
      label: reason ? `${label} · ${reason}` : label,
    };
  }
  const line = observation.lines.find(
    ({ rank, bound }) => rank === 1 && bound === null,
  );
  if (line?.mate != null && line.mate_winner) {
    return {
      kind: "mate",
      outcome: line.mate_winner,
      label: `${line.mate_winner === "white" ? "White" : "Black"} mates in ${Math.abs(line.mate)}`,
    };
  }
  if (line?.cp != null) {
    return {
      kind: "cp",
      cp: line.cp,
      label: `${line.cp > 0 ? "+" : ""}${(line.cp / 100).toFixed(2)}`,
    };
  }
}

const labels: Record<string, string> = {
  best: "Best",
  equivalent: "Equivalent",
  good: "Good",
  inaccuracy: "Inaccuracy",
  mistake: "Mistake",
  blunder: "Blunder",
};

export function classification(move: MoveEvidence | undefined) {
  if (!move) return "";
  if (move.verification_status === "verified")
    return labels[move.verified_classification ?? ""] ?? "";
  const preliminary = move.preliminary_classification;
  return preliminary === "inaccuracy" ||
    preliminary === "mistake" ||
    preliminary === "blunder"
    ? `Suspected ${labels[preliminary]}`
    : (labels[preliminary ?? ""] ?? "");
}

export function inspectMove(
  evidence: Evidence | undefined,
  move: MoveEvidence | undefined,
  playedUci?: string,
) {
  const positions = new Map(
    evidence?.positions.map((position) => [position.id, position]),
  );
  function at(
    id: string | null | undefined,
    index: number,
    root: string | null,
  ) {
    const position = id && positions.get(id);
    return position &&
      position.position_index === index &&
      position.root_move === root
      ? position
      : undefined;
  }
  const index = (move?.ply ?? 0) - 1;
  const standardBefore = at(move?.before_id, index, null);
  const standardAfter = at(move?.after_id, index + 1, null);
  const before =
    standardBefore?.purpose === "standard" ? standardBefore : undefined;
  const after =
    standardAfter?.purpose === "standard" ? standardAfter : undefined;
  const reference = at(move?.verification_reference_id, index, null);
  const forced = playedUci
    ? at(move?.verification_id, index, playedUci)
    : undefined;
  function pv(position?: Observation) {
    if (position?.eligibility !== "eligible") return;
    const san = evidence?.principal_variations?.[position.id];
    const uci = position.lines.find(
      ({ rank, bound }) => rank === 1 && bound === null,
    )?.pv?.[0];
    return san?.length && uci ? { san, uci } : undefined;
  }
  const referencePV = pv(reference);
  const best = referencePV ?? pv(before);
  const comparable = !!(
    referencePV &&
    forced &&
    move &&
    evidence?.comparable_plies?.includes(move.ply)
  );
  return {
    before,
    after,
    reference,
    forced,
    best,
    preliminary: !!best && !referencePV,
    comparable,
  };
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
  const [gameRetry, setGameRetry] = useState(0);
  const [historyRetry, setHistoryRetry] = useState(0);
  const [evidenceRetry, setEvidenceRetry] = useState(0);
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
  }, [gameId, valid, gameRetry]);

  const detailId = detail?.id;
  useEffect(() => {
    if (!detailId || !visible) return;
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
  }, [detailId, gameId, visible, historyRetry]);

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
        setEvidenceError((error) => (error?.id === id ? undefined : error));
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
  }, [
    activeJob,
    finalized,
    gameId,
    selectedId,
    status,
    visible,
    evidenceRetry,
  ]);

  return {
    detail,
    positions,
    gameError,
    runs,
    selected,
    evidence,
    runError,
    evidenceError:
      evidenceError?.id === selectedId ? evidenceError?.message : undefined,
    retryGame() {
      setGameError("");
      setGameRetry((value) => value + 1);
    },
    retryHistory() {
      setRunError("");
      setHistoryRetry((value) => value + 1);
    },
    retryEvidence() {
      setEvidenceError(undefined);
      setEvidenceRetry((value) => value + 1);
    },
  };
}
