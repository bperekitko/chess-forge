from contextlib import nullcontext
from pathlib import Path
from typing import Any

import pytest
import uvicorn

from backend.__main__ import serve


def test_sigint_shuts_down_cleanly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    frontend = tmp_path / "frontend"
    (frontend / "assets").mkdir(parents=True)
    (frontend / "index.html").write_text("<!doctype html>", encoding="utf-8")

    def interrupt(*_args: Any, **_kwargs: Any) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(uvicorn.Config, "bind_socket", lambda _self: nullcontext(object()))
    monkeypatch.setattr(uvicorn.Server, "run", interrupt)

    assert serve(tmp_path, frontend, 8765) == 0
    assert (tmp_path / "chessforge.log").is_file()
