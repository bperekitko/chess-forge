import { Upload } from "lucide-react";
import { useId, useRef, useState } from "react";
import { Button, Card } from "../ui/components";
import {
  type Color,
  type Encoding,
  type GameStatus,
  type ImportResult,
  type Limits,
  type PGNGame,
  type Preview,
  message,
  pgnPath,
  READ_TIMEOUT_MS,
  request,
  RequestError,
  uncertainWrite,
} from "./api";
import {
  Actions,
  candidateFacts,
  fields,
  gameFacts,
  gameTitle,
  Notice,
  SourceDialog,
} from "./shared";

const encodings: Record<Encoding, string> = {
  "utf-8": "UTF-8",
  "windows-1252": "Windows-1252",
  "iso-8859-1": "ISO-8859-1",
};
const statusLabels: Record<GameStatus, string> = {
  new: "New",
  duplicate: "Duplicate",
  ambiguous: "Ambiguous",
  conflict: "Conflict",
  error: "Invalid",
  created: "Imported",
  merged: "Linked",
  skipped: "Skipped",
};

interface SelectedFile {
  file: File;
  encoding: Encoding;
}
interface Decision {
  action: "create" | "merge" | "skip";
  color?: Color;
  target_game_id?: string;
}
interface Draft {
  action?: string;
  color?: Color;
}
type Drafts = Record<string, Draft>;

function readFile(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    const timer = setTimeout(() => {
      reject(
        new Error(
          `Reading ${file.name} timed out. Check the file and try again.`,
        ),
      );
      reader.abort();
    }, READ_TIMEOUT_MS);
    reader.onloadend = () => clearTimeout(timer);
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1] ?? "");
    reader.onerror = () =>
      reject(new Error(`Could not read ${file.name}. Select the file again.`));
    reader.onabort = reader.onerror;
    try {
      reader.readAsDataURL(file);
    } catch (error) {
      clearTimeout(timer);
      reject(error);
    }
  });
}

function size(bytes: number) {
  return bytes % 1024 ** 2 === 0
    ? `${bytes / 1024 ** 2} MiB`
    : `${bytes.toLocaleString("en")} bytes`;
}

function editable(game: PGNGame) {
  return (
    game.status !== "duplicate" &&
    game.status !== "error" &&
    game.game_id === null
  );
}

function targets(game: PGNGame, draft: Draft, drafts: Drafts) {
  return game.candidates.filter(
    (candidate) =>
      draft.color &&
      candidate.identity_conflicts.length === 0 &&
      (candidate.pending
        ? drafts[candidate.game_id]?.action === "create" &&
          drafts[candidate.game_id]?.color === draft.color
        : candidate.user_color === draft.color),
  );
}

function collect(preview: Preview, drafts: Drafts) {
  const decisions: Record<string, Decision> = {};
  let invalid = false;
  for (const file of preview.files) {
    for (const game of file.games) {
      const draft = drafts[game.entry_id];
      if (!editable(game) || !draft?.action || draft.action === "skip")
        continue;
      if (!draft.color) {
        invalid = true;
        continue;
      }
      if (draft.action === "create") {
        decisions[game.entry_id] = { action: "create", color: draft.color };
      } else if (
        targets(game, draft, drafts).some(
          ({ game_id }) => game_id === draft.action,
        )
      ) {
        decisions[game.entry_id] = {
          action: "merge",
          color: draft.color,
          target_game_id: draft.action,
        };
      } else invalid = true;
    }
  }
  return { decisions, invalid };
}

function Counts({ result, final }: { result: ImportResult; final: boolean }) {
  const keys: GameStatus[] = final
    ? ["created", "merged", "skipped", "duplicate", "conflict", "error"]
    : ["new", "duplicate", "ambiguous", "conflict", "error"];
  return (
    <ul
      className="source-counts"
      aria-label={final ? "Import results" : "Preview summary"}
    >
      {keys.map((key) => (
        <li key={key}>
          {result.counts[key] ?? 0} {statusLabels[key].toLowerCase()}
        </li>
      ))}
      <li>
        {result.file_errors} file{" "}
        {result.file_errors === 1 ? "error" : "errors"}
      </li>
    </ul>
  );
}

function PreviewRow({
  game,
  label,
  drafts,
  edit,
  final,
}: {
  game: PGNGame;
  label: string;
  drafts: Drafts;
  edit: (id: string, value: Draft) => void;
  final: boolean;
}) {
  const draft = drafts[game.entry_id] ?? {};
  const compatible = targets(game, draft, drafts);
  const targetInvalid =
    draft.action &&
    !["create", "skip"].includes(draft.action) &&
    !compatible.some((candidate) => candidate.game_id === draft.action);
  const selectable = !final && editable(game);

  return (
    <tr>
      <td>
        <strong>
          {game.ordinal}. {gameTitle(game)}
        </strong>
        <p className="source-muted">
          {gameFacts(game)}
          {game.ply_count !== null && ` · ${game.ply_count} plies`}
        </p>
        {game.errors.map((error) => (
          <p className="source-error" key={error}>
            {error}
          </p>
        ))}
        {game.warnings.map((warning) => (
          <Notice key={warning}>{warning}</Notice>
        ))}
        {!final && (game.candidates.length > 0 || game.candidates_limited) && (
          <details>
            <summary>Candidate evidence</summary>
            {game.candidates_limited && (
              <Notice>The backend returned a limited candidate list.</Notice>
            )}
            <ol>
              {game.candidates.map((candidate) => (
                <li key={candidate.game_id}>
                  <strong>{gameTitle(candidate)}</strong>
                  <p>
                    {candidateFacts(candidate)}
                    {candidate.pending && " · Earlier game in this batch"}
                  </p>
                  <small>Game ID {candidate.game_id}</small>
                  {candidate.identity_conflicts.length > 0 && (
                    <p className="source-error">
                      Link blocked by {fields(candidate.identity_conflicts)}.
                    </p>
                  )}
                  {candidate.conflicts.length > 0 && (
                    <p>Differences in {fields(candidate.conflicts)}.</p>
                  )}
                </li>
              ))}
            </ol>
          </details>
        )}
      </td>
      <td>
        <span className="source-pill" data-result={game.status}>
          {statusLabels[game.status]}
        </span>
      </td>
      {!final && (
        <>
          <td>
            {selectable ? (
              <>
                <select
                  aria-label={`Playing color for ${label}`}
                  value={draft.color ?? ""}
                  onChange={(event) =>
                    edit(game.entry_id, {
                      ...draft,
                      color: (event.target.value || undefined) as
                        Color | undefined,
                    })
                  }
                >
                  <option value="">Select</option>
                  <option value="white">White</option>
                  <option value="black">Black</option>
                </select>
                {game.suggested_color && (
                  <small>Suggested {game.suggested_color}</small>
                )}
              </>
            ) : (
              "—"
            )}
          </td>
          <td>
            {selectable ? (
              <>
                <select
                  aria-label={`Decision for ${label}`}
                  value={draft.action ?? ""}
                  onChange={(event) =>
                    edit(game.entry_id, {
                      ...draft,
                      action: event.target.value,
                    })
                  }
                >
                  <option value="">Choose action</option>
                  <option value="skip">Skip</option>
                  <option value="create">Keep new</option>
                  {targetInvalid && (
                    <option value={draft.action} disabled>
                      Link unavailable
                    </option>
                  )}
                  {compatible.map((candidate) => (
                    <option key={candidate.game_id} value={candidate.game_id}>
                      Link to candidate {game.candidates.indexOf(candidate) + 1}
                    </option>
                  ))}
                </select>
                {targetInvalid && (
                  <small>Choose a compatible target or another action.</small>
                )}
              </>
            ) : (
              "Skip"
            )}
          </td>
        </>
      )}
    </tr>
  );
}

function ImportDialog({
  files,
  limits,
  onClose,
  onImported,
}: {
  files: File[];
  limits: Limits;
  onClose: () => void;
  onImported: () => void;
}) {
  const [selected, setSelected] = useState<SelectedFile[]>(() =>
    files.map((file) => ({ file, encoding: "utf-8" })),
  );
  const [preview, setPreview] = useState<Preview>();
  const [result, setResult] = useState<ImportResult>();
  const [drafts, setDrafts] = useState<Drafts>({});
  const [error, setError] = useState("");
  const [stale, setStale] = useState(false);
  const [busy, setBusy] = useState<"preview" | "confirm">();
  const [receipt, setReceipt] = useState<Record<string, Decision>>();
  const locked = useRef(false);
  const current = preview ? collect(preview, drafts) : undefined;
  const displayed = result ?? preview;

  function release(token: string | undefined) {
    if (token)
      void request(`${pgnPath}/${token}`, { method: "DELETE" }).catch(
        () => undefined,
      );
  }

  function cancel() {
    if (locked.current) return;
    if (!result) release(preview?.token);
    onClose();
  }

  function reset() {
    release(preview?.token);
    setPreview(undefined);
    setDrafts({});
    setReceipt(undefined);
    setError("");
    setStale(false);
  }

  async function prepare() {
    if (locked.current) return;
    locked.current = true;
    setBusy("preview");
    setError("");
    try {
      const uploads = await Promise.all(
        selected.map(async ({ file, encoding }) => ({
          name: file.name,
          encoding,
          content_base64: await readFile(file),
        })),
      );
      const response = await request<Preview>(`${pgnPath}/preview`, {
        method: "POST",
        body: { files: uploads },
      });
      setPreview(response);
    } catch (failure) {
      setError(message(failure));
    } finally {
      locked.current = false;
      setBusy(undefined);
    }
  }

  async function confirm() {
    if (
      locked.current ||
      !preview ||
      stale ||
      (!receipt &&
        (!current || current.invalid || !Object.keys(current.decisions).length))
    )
      return;
    const decisions = receipt ?? current?.decisions;
    locked.current = true;
    setBusy("confirm");
    setError("");
    try {
      setResult(
        await request<ImportResult>(`${pgnPath}/${preview.token}/confirm`, {
          method: "POST",
          body: { decisions },
        }),
      );
      onImported();
    } catch (failure) {
      setError(message(failure));
      if (failure instanceof RequestError && failure.status === 409) {
        setStale(true);
      } else if (uncertainWrite(failure)) {
        setReceipt(decisions);
      } else {
        setReceipt(undefined);
      }
    } finally {
      locked.current = false;
      setBusy(undefined);
    }
  }

  return (
    <SourceDialog
      title={
        result
          ? "Import completed"
          : preview
            ? "Preview PGN import"
            : "Prepare PGN import"
      }
      onClose={cancel}
      blocked={!!busy}
    >
      {error && <Notice error>{error}</Notice>}
      {busy && (
        <p role="status">
          {busy === "preview"
            ? "Reading files and preparing preview…"
            : "Saving approved games…"}
        </p>
      )}
      {displayed ? (
        <>
          <Counts result={displayed} final={!!result} />
          {preview && !result && (
            <Notice>
              Preview available for{" "}
              {Math.floor(preview.expires_in_seconds / 60)} minutes. Select a
              playing color and an action for each game you want to save.
              Undecided games are skipped.
            </Notice>
          )}
          <fieldset disabled={!!busy || stale || !!receipt || !!result}>
            {displayed.files.map((file) => (
              <section
                className="source-file source-stack"
                key={file.file_number}
              >
                <h3>{file.name || `File ${file.file_number}`}</h3>
                <small>{encodings[file.encoding]}</small>
                {file.file_error && <Notice error>{file.file_error}</Notice>}
                {file.games.length > 0 && (
                  <div
                    className="source-table-scroll"
                    tabIndex={0}
                    role="region"
                    aria-label={`Games from ${file.name}`}
                  >
                    <table>
                      <thead>
                        <tr>
                          <th>Game</th>
                          <th>Status</th>
                          {!result && (
                            <>
                              <th>Your color</th>
                              <th>Decision</th>
                            </>
                          )}
                        </tr>
                      </thead>
                      <tbody>
                        {file.games.map((game) => (
                          <PreviewRow
                            key={game.entry_id}
                            game={game}
                            label={`game ${game.ordinal} in ${file.name}`}
                            drafts={drafts}
                            edit={(id, value) =>
                              setDrafts((existing) => ({
                                ...existing,
                                [id]: value,
                              }))
                            }
                            final={!!result}
                          />
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            ))}
          </fieldset>
          {!result && (
            <Notice>
              {receipt
                ? "The result may already have been saved. Retry with the same decisions to retrieve the result."
                : "Confirming saves the selected games. Linking preserves the existing canonical game."}
            </Notice>
          )}
          <Actions>
            <Button onClick={cancel} disabled={!!busy}>
              {result ? "Done" : "Cancel"}
            </Button>
            {!result &&
              (stale ? (
                <Button variant="primary" onClick={reset}>
                  Prepare a fresh preview
                </Button>
              ) : (
                <Button
                  variant="primary"
                  disabled={
                    !!busy ||
                    (!receipt &&
                      (!current ||
                        current.invalid ||
                        !Object.keys(current.decisions).length))
                  }
                  onClick={() => void confirm()}
                >
                  {receipt ? "Retry confirmation" : "Confirm import"}
                </Button>
              ))}
          </Actions>
        </>
      ) : (
        <>
          <Notice>
            Select the encoding for each file before previewing. UTF-8 includes
            files with a byte order mark.
          </Notice>
          <fieldset disabled={!!busy} className="source-stack">
            {selected.map(({ file, encoding }, index) => (
              <label key={index}>
                Encoding for {file.name}
                <select
                  value={encoding}
                  onChange={(event) => {
                    const value = event.target.value as Encoding;
                    setSelected((previous) =>
                      previous.map((entry, pos) =>
                        pos === index ? { ...entry, encoding: value } : entry,
                      ),
                    );
                  }}
                >
                  {limits.encodings.map((value) => (
                    <option key={value} value={value}>
                      {encodings[value]}
                    </option>
                  ))}
                </select>
              </label>
            ))}
          </fieldset>
          <Actions>
            <Button disabled={!!busy} onClick={cancel}>
              Cancel
            </Button>
            <Button
              variant="primary"
              disabled={!!busy}
              onClick={() => void prepare()}
            >
              Preview files
            </Button>
          </Actions>
        </>
      )}
    </SourceDialog>
  );
}

export function PGNImport({
  limits,
  onImported,
}: {
  limits?: Limits;
  onImported: () => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const label = useId();
  const [files, setFiles] = useState<File[]>();
  const [error, setError] = useState("");
  const [hover, setHover] = useState(false);

  function choose(list: FileList | null) {
    if (!list?.length || !limits || files) return;
    const selected = Array.from(list);
    const invalid = selected.find(
      (file) =>
        !file.name.toLowerCase().endsWith(".pgn") ||
        file.size === 0 ||
        file.size > limits.max_file_bytes,
    );
    if (selected.length > limits.max_files)
      setError(`Select up to ${limits.max_files} PGN files.`);
    else if (invalid)
      setError(
        `${invalid.name} must be a non-empty PGN file of at most ${size(limits.max_file_bytes)}.`,
      );
    else if (
      selected.reduce((sum, file) => sum + file.size, 0) >
      limits.max_batch_bytes
    )
      setError(
        `The selected files exceed the ${size(limits.max_batch_bytes)} batch limit.`,
      );
    else {
      setError("");
      setFiles(selected);
    }
  }

  return (
    <Card className="source-card">
      <h3>
        <Upload aria-hidden="true" /> PGN Import
      </h3>
      <Notice>Import local game files. Review each game before saving.</Notice>
      <div
        className="source-drop"
        data-hover={hover || undefined}
        onDragOver={(event) => {
          event.preventDefault();
          if (limits) setHover(true);
        }}
        onDragLeave={() => setHover(false)}
        onDrop={(event) => {
          event.preventDefault();
          setHover(false);
          choose(event.dataTransfer.files);
        }}
      >
        <Upload aria-hidden="true" size={26} />
        <strong>Drop PGN files here</strong>
        <p className="source-muted" id={label}>
          {limits
            ? `Up to ${limits.max_files} files · ${size(limits.max_file_bytes)} per file · ${size(limits.max_batch_bytes)} per batch · ${limits.max_games} games`
            : "Import limits are unavailable."}
        </p>
        <Button
          disabled={!limits}
          aria-describedby={label}
          onClick={() => input.current?.click()}
        >
          Browse files
        </Button>
        <input
          aria-label="PGN files"
          ref={input}
          hidden
          type="file"
          accept=".pgn"
          multiple
          onChange={(event) => {
            choose(event.target.files);
            event.target.value = "";
          }}
        />
      </div>
      {error && <Notice error>{error}</Notice>}
      {files && limits && (
        <ImportDialog
          files={files}
          limits={limits}
          onClose={() => setFiles(undefined)}
          onImported={onImported}
        />
      )}
    </Card>
  );
}
