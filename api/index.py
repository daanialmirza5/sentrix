"""Vercel serverless entry point for the SENTRIX API.

Vercel serves the built console from frontend/dist and routes /v1/* here (see vercel.json).
The function's code directory is read-only, so the database, signing keys and the MiniLM model
live under /tmp. They are rebuilt on each cold start, so the hosted demo keeps no state.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "backend"))

os.environ.setdefault("SENTRIX_DATA_DIR", "/tmp/sentrix")
os.environ.setdefault("SENTRIX_ASYNC_MODE", "inline")  # no background threads after the response
os.environ.setdefault("SENTRIX_AUTO_SEED", "1")
os.environ.setdefault("HF_HOME", "/tmp/hf")

MODEL_REPO = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_FILES = ("onnx/model.onnx", "tokenizer.json", "config.json")


def _fetch_model() -> None:
    """Download the ONNX export on a cold start. On failure the embedder falls back to its
    lexical mode and reports that in /v1/health, so the API still starts."""
    dest = Path(os.environ["SENTRIX_DATA_DIR"]) / "models" / "all-MiniLM-L6-v2"
    if os.environ.get("SENTRIX_EMBEDDING_MODEL", "all-MiniLM-L6-v2") != "all-MiniLM-L6-v2":
        return
    if all((dest / f).exists() for f in MODEL_FILES):
        return
    try:
        from huggingface_hub import hf_hub_download

        for f in MODEL_FILES:
            hf_hub_download(MODEL_REPO, f, local_dir=str(dest))
    except Exception as exc:  # network problem: keep serving with the fallback
        print(f"model download failed: {type(exc).__name__}: {exc}", file=sys.stderr)


_fetch_model()

from app.database import create_all, db_session, init_engine  # noqa: E402
from app.demo_seed import seed_if_empty  # noqa: E402
from app.engines.deception import seed_honey  # noqa: E402
from app.main import app  # noqa: E402

# Do the lifespan work here too, in case the runtime does not send ASGI lifespan events.
# Both seed functions skip rows that already exist.
init_engine()
create_all()
with db_session() as _db:
    seed_honey(_db)
with db_session() as _db:
    seed_if_empty(_db)

__all__ = ["app"]
