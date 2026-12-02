"""Standalone CLI. Use python -m tools.diagnostics from the checkout."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from tempfile import NamedTemporaryFile

import chess
import chess.engine

from .analysis import analyse
from .report import summarize
from .sources import local, published, save_original, select


def write(path, value):
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temp:
        json.dump(value, temp, indent=2, ensure_ascii=False)
        temporary = Path(temp.name)
    temporary.replace(path)


def parser():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("username")
    cli.add_argument("--pgn", type=Path, action="append", default=[])
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--engine", default=shutil.which("stockfish") or "/usr/games/stockfish")
    for flag, default in (
        ("games", 100),
        ("depth", 18),
        ("deep-depth", 22),
        ("threads", 1),
        ("hash", 64),
        ("workers", 1),
    ):
        cli.add_argument(f"--{flag}", default=default, type=int)
    cli.add_argument("--report-only", action="store_true", help="Report the completed cache")
    cli.add_argument("--reuse-sample", action="store_true", help="Resume from the saved sample")
    return cli


def run(args):
    out = args.output.resolve()
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    originals = out / "pgn"
    originals.mkdir(exist_ok=True)
    source = out / "sample.json"
    if args.reuse_sample:
        sample = json.loads(source.read_text())
        if sample["username"].casefold() != args.username.casefold():
            raise ValueError("Saved sample belongs to another player.")
        games, missing = sample["games"], Counter(sample["missing"])
    else:
        missing = Counter()
        games = {}
        records = local(args.pgn) if args.pgn else published(args.username)
        for key, raw, url in select(records, args.username, args.games, missing):
            save_original(originals / f"{key}.pgn", raw)
            games[key] = url
        if not games:
            raise ValueError("No matching playable games found.")
        write(source, {"username": args.username, "games": games, "missing": dict(missing)})
    missing["sample_shortfall"] = max(0, args.games - len(games))
    print(f"Selected {len(games)} games", file=sys.stderr, flush=True)
    with chess.engine.SimpleEngine.popen_uci(args.engine, timeout=180) as probe:
        supports_wdl = "UCI_ShowWDL" in probe.options
        metadata = {
            "engine": probe.id.get("name"),
            "python_chess": chess.__version__,
            "engine_sha256": hashlib.sha256(Path(args.engine).resolve().read_bytes()).hexdigest(),
            "depth": args.depth,
            "deep_depth": args.deep_depth,
            "threads": args.threads,
            "hash_mib": args.hash,
            "method_version": 1,
            "player": args.username.casefold(),
            "input": "Chess.com" if any(games.values()) else "local PGN",
        }
    config = {"Threads": args.threads, "Hash": args.hash}
    if supports_wdl:
        config["UCI_ShowWDL"] = True
    metadata["native_wdl"] = "UCI_ShowWDL" in config
    cache = (
        out / "cache" / hashlib.sha256(json.dumps(metadata, sort_keys=True).encode()).hexdigest()
    )
    cache.mkdir(parents=True, exist_ok=True)

    def work(key):
        target = cache / f"{key}.json"
        if target.exists():
            return json.loads(target.read_text())
        raw = (originals / f"{key}.pgn").read_bytes().decode("utf-8")
        with chess.engine.SimpleEngine.popen_uci(args.engine, timeout=180) as engine:
            engine.configure(config)
            result = analyse(engine, raw, args.username, args.depth, args.deep_depth)
        write(target, result)
        return result

    interrupted = False
    if not args.report_only:
        pool = ThreadPoolExecutor(max_workers=args.workers)
        try:
            tasks = {pool.submit(work, key): key for key in games}
            for count, task in enumerate(as_completed(tasks), 1):
                try:
                    task.result()
                except (OSError, ValueError, TimeoutError, chess.engine.EngineError) as error:
                    missing["analysis_failures"] += 1
                    print(f"{tasks[task]}: {error}", file=sys.stderr, flush=True)
                print(f"Processed {count}/{len(games)}", file=sys.stderr, flush=True)
        except KeyboardInterrupt:
            interrupted = True
        finally:
            pool.shutdown(wait=True, cancel_futures=True)
    completed = {}
    for key in games:
        saved = cache / f"{key}.json"
        if saved.exists():
            completed[key] = json.loads(saved.read_text())
    report, positions = summarize(list(completed.items()), metadata, missing, len(games))
    report["games"] = [
        {"id": key, "source_url": url, "pgn": f"pgn/{key}.pgn", "analysed": key in completed}
        for key, url in games.items()
    ]
    for position in positions:
        position["source_url"] = games[position["game_id"]]
    write(out / "diagnostic-report.json", report)
    write(out / "critical-positions.json", positions)
    lines = [
        "# Chess diagnostic",
        "",
        f"Games analysed: {len(completed)}/{len(games)}. Evidence positions: {len(positions)}.",
        f"Engine: {metadata['engine']}, depths {args.depth}/{args.deep_depth}.",
        "",
        "## Results by colour",
        "",
    ]
    lines.extend(
        f"- {colour}: {dict(counts)}" for colour, counts in report["results"]["colour"].items()
    )
    lines += ["", "## Move analysis by phase", ""]
    lines.extend(
        f"- {phase}: {data['positions']} positions, {data['flags']}"
        for phase, data in report["phases"].items()
    )
    lines += ["", "## Limits", ""] + [f"- {item}" for item in report["limitations"]]
    (out / "diagnostic-summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Analysed {len(completed)}/{len(games)}; reports in {out}", file=sys.stderr)
    return 130 if interrupted else int(len(completed) != len(games) and not args.report_only)


def main():
    cli = parser()
    args = cli.parse_args()
    if not (args.pgn or args.reuse_sample) and not re.fullmatch(r"[a-zA-Z0-9_-]+", args.username):
        cli.error("Use a Chess.com username or a matching PGN player name character set.")
    if args.report_only and not args.reuse_sample:
        cli.error("--report-only requires --reuse-sample.")
    root = Path(__file__).resolve().parents[2]
    if args.output.resolve().is_relative_to(root):
        cli.error("Store diagnostic output outside the checkout.")
    if min(args.games, args.depth, args.threads, args.hash, args.workers) < 1:
        cli.error("Numeric settings must be positive.")
    if args.deep_depth < args.depth:
        cli.error("Deep depth must be at least the initial depth.")
    os.umask(0o077)
    args.engine = shutil.which(args.engine) or args.engine
    try:
        return run(args)
    except (OSError, ValueError, chess.engine.EngineError) as error:
        print(f"Diagnostic stopped: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
