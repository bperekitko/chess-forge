import { useEffect, useState } from "react";
import { message, request } from "../game-sources/api";
import { Button } from "../ui/components";

export const api = "/api/analysis/weaknesses";
export interface Game {
  id: string;
  white_name: string | null;
  black_name: string | null;
  played_on: string | null;
  included_in_diagnostics: boolean;
}
export interface GamePosition {
  game_id: string;
  game_revision: number;
  ply: number;
  label: string;
}
export function gameName(game: Game) {
  return `${game.white_name ?? "Unknown White"} – ${game.black_name ?? "Unknown Black"}${game.played_on ? ` · ${game.played_on}` : ""}`;
}

export function GamePicker({
  onPick,
  gameOnly = false,
}: {
  onPick: (game: GamePosition) => void;
  gameOnly?: boolean;
}) {
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [offset, setOffset] = useState(0);
  const [games, setGames] = useState<Game[]>();
  const [game, setGame] = useState<Game>();
  const [positions, setPositions] = useState<{
    revision: number;
    current: boolean;
    positions: { ply: number; san: string }[];
  }>();
  const [ply, setPly] = useState(0);
  const [error, setError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    const params = new URLSearchParams({ search, offset: String(offset) });
    void request<Game[]>(`${api}/games?${params}`, {
      signal: controller.signal,
    }).then(setGames, (reason) => {
      if (!controller.signal.aborted) setError(message(reason));
    });
    return () => controller.abort();
  }, [search, offset]);
  useEffect(() => {
    if (!game || gameOnly) return;
    const controller = new AbortController();
    void request<NonNullable<typeof positions>>(
      `${api}/games/${game.id}/positions`,
      { signal: controller.signal },
    ).then(setPositions, (reason) => {
      if (!controller.signal.aborted) setError(message(reason));
    });
    return () => controller.abort();
  }, [game, gameOnly]);
  return (
    <div className="weakness-picker">
      <label>
        Find local games
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </label>
      <Button
        type="button"
        onClick={() => {
          setError("");
          setSearch(query);
          setOffset(0);
        }}
      >
        Search games
      </Button>
      <label>
        Local game
        <select
          value={game?.id ?? ""}
          onChange={(event) => {
            setError("");
            setPositions(undefined);
            setPly(0);
            setGame(games?.find((item) => item.id === event.target.value));
          }}
        >
          <option value="">
            {games
              ? games.length
                ? "Select a game"
                : "No matching games"
              : "Loading games…"}
          </option>
          {game && !games?.some((item) => item.id === game.id) && (
            <option value={game.id}>{gameName(game)}</option>
          )}
          {games?.map((item) => (
            <option key={item.id} value={item.id}>
              {gameName(item)}
              {!item.included_in_diagnostics && " (excluded)"}
            </option>
          ))}
        </select>
      </label>
      {offset > 0 && (
        <Button type="button" onClick={() => setOffset(offset - 30)}>
          Previous games
        </Button>
      )}{" "}
      {games?.length === 30 && (
        <Button type="button" onClick={() => setOffset(offset + 30)}>
          More games
        </Button>
      )}
      {!gameOnly &&
        game &&
        (positions ? (
          <>
            {!positions.current && (
              <p role="status">
                This game is excluded from current diagnostic evidence.
              </p>
            )}
            <label>
              Position
              <select
                value={ply}
                onChange={(event) => setPly(Number(event.target.value))}
              >
                <option value={0}>Select a move</option>
                {positions.positions.map((move) => (
                  <option key={move.ply} value={move.ply}>
                    {Math.ceil(move.ply / 2)}
                    {move.ply % 2 ? "." : "…"} {move.san}
                  </option>
                ))}
              </select>
            </label>
            {ply > 0 && (
              <a
                href={`/analysis/games/${game.id}?ply=${ply}`}
                target="_blank"
                rel="noreferrer"
              >
                Inspect position in Game Viewer
              </a>
            )}
          </>
        ) : (
          !error && <p role="status">Loading positions…</p>
        ))}
      <Button
        type="button"
        disabled={!game || (!gameOnly && (!ply || !positions?.current))}
        onClick={() => {
          if (!game) return;
          const move = positions?.positions.find((item) => item.ply === ply);
          onPick({
            game_id: game.id,
            game_revision: positions?.revision ?? 0,
            ply,
            label: `${gameName(game)}${move ? ` · ${Math.ceil(ply / 2)}${ply % 2 ? "." : "…"} ${move.san}` : ""}`,
          });
        }}
      >
        {gameOnly ? "Use game" : "Use position"}
      </Button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}
