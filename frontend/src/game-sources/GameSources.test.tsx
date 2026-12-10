import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import { GameSources } from "./GameSources";
import type { Review } from "./api";

afterEach(() => {
  cleanup();
  Reflect.deleteProperty(HTMLDialogElement.prototype, "showModal");
  Reflect.deleteProperty(HTMLDialogElement.prototype, "close");
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function review(number: number): Review {
  return {
    id: String(number),
    external_id: `review-${number}`,
    reason: "ambiguous",
    white: `Player ${number}`,
    black: "Opponent",
    played_on: "2025-01-01",
    result: "1-0",
    note: null,
    original_pgn: "1. e4 1-0",
    provider_metadata: null,
    can_keep_separate: true,
    candidates: [
      {
        game_id: "candidate",
        primary_provider: "pgn",
        verified_url: false,
        blockers: [],
        metadata_conflicts: [],
        can_link: true,
        started_at_ms: null,
        user_color: "white",
        white: "Candidate",
        black: "Opponent",
        played_on: "2025-01-01",
        result: "1-0",
      },
    ],
  };
}

test("refreshes only the changed provider while its review page and selected candidate stay open", async () => {
  // jsdom omits the native modal methods. Chromium exercises real focus behavior.
  Object.assign(HTMLDialogElement.prototype, {
    showModal(this: HTMLDialogElement) {
      this.open = true;
    },
    close(this: HTMLDialogElement) {
      this.open = false;
    },
  });
  vi.useFakeTimers();
  let lichess = Array.from({ length: 16 }, (_, index) => review(index));
  const pages: string[] = [];
  let details = 0;
  let finishRefresh: ((response: Response) => void) | undefined;
  let hold = false;
  vi.stubGlobal("fetch", (path: string) => {
    const url = new URL(path, "http://localhost");
    if (url.pathname === "/api/games/summary") {
      return Promise.resolve(
        Response.json({
          revision: "database",
          total: 0,
          providers: { lichess: 0, chess_com: 0, pgn: 0 },
          pgn_limits: {
            max_files: 8,
            max_file_bytes: 1048576,
            max_batch_bytes: 2097152,
            max_games: 500,
            encodings: ["utf-8"],
          },
        }),
      );
    }
    const source = url.pathname.includes("/lichess") ? "lichess" : "chess-com";
    if (url.pathname.endsWith("/reviews")) {
      const offset = Number(url.searchParams.get("offset"));
      pages.push(`${source}:${offset}`);
      const rows =
        source === "lichess" ? lichess.slice(offset, offset + 9) : [];
      if (source === "lichess" && hold) {
        return new Promise<Response>((resolve) => {
          finishRefresh = resolve;
        });
      }
      return Promise.resolve(Response.json(rows));
    }
    if (url.pathname.endsWith("/reviews/10")) {
      details++;
      return Promise.resolve(Response.json(review(10)));
    }
    return Promise.resolve(
      Response.json({
        account: null,
        pending_reviews: source === "lichess" ? lichess.length : 0,
        suppressed_games: 0,
      }),
    );
  });

  await act(async () => {
    render(<GameSources />);
  });
  await act(async () =>
    fireEvent.click(screen.getByRole("button", { name: "Review games" })),
  );
  const dialog = screen.getByRole("dialog", { name: "Import reviews" });
  const lichessPage = within(dialog).getByRole("navigation", {
    name: "Lichess pages",
  });
  await act(async () =>
    fireEvent.click(within(lichessPage).getByRole("button", { name: "Next" })),
  );
  const entry = within(dialog)
    .getByText("Player 10 vs Opponent")
    .closest("article")!;
  const evidence = entry.querySelector("details")!;
  await act(async () => {
    evidence.open = true;
    fireEvent(evidence, new Event("toggle"));
  });
  const choice = within(entry).getByRole("radio", {
    name: /Candidate 1/,
  }) as HTMLInputElement;
  fireEvent.click(choice);
  expect(choice.checked).toBe(true);
  choice.focus();

  await act(async () => vi.advanceTimersByTimeAsync(4000));
  expect(pages).toEqual(["chess-com:0", "lichess:0", "lichess:8"]);
  hold = true;
  lichess = [review(16), ...lichess];
  await act(async () => vi.advanceTimersByTimeAsync(4000));
  expect(pages.at(-1)).toBe("lichess:8");
  expect(choice.isConnected).toBe(true);
  expect(document.activeElement).toBe(choice);
  await act(async () => finishRefresh!(Response.json(lichess.slice(8, 17))));

  expect(lichessPage.textContent).toContain("Page 2");
  expect(within(dialog).getByText("Player 7 vs Opponent")).toBeTruthy();
  expect(within(entry).getByRole("radio", { name: /Candidate 1/ })).toBe(
    choice,
  );
  expect(choice.checked).toBe(true);
  expect(evidence.open).toBe(true);
  expect(details).toBe(1);
  expect(pages).toEqual(["chess-com:0", "lichess:0", "lichess:8", "lichess:8"]);
});
