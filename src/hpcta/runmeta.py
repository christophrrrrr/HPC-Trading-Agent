"""Run metadata recorded with every result (ENGINE.md §10, ASSIGNMENT G12)."""

from __future__ import annotations

import hashlib
import os
import platform
import socket
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def _git(*args: str) -> str | None:
    try:
        return subprocess.run(["git", *args], cwd=REPO_ROOT, capture_output=True, text=True,
                              check=True, timeout=10).stdout.strip()
    except Exception:
        return None


def sha256_file(path: str | Path, chunk: int = 1 << 22) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def collect(implementation: str, params: dict, inputs: dict[str, str] | None = None) -> dict:
    import numpy

    try:
        import h5py
        h5 = h5py.__version__
    except Exception:  # pragma: no cover
        h5 = None
    env = {k: v for k, v in os.environ.items()
           if k.startswith(("SLURM_", "OMP_", "OPENBLAS_", "MKL_")) or k in ("LOADEDMODULES",)}
    status = _git("status", "--porcelain", "--untracked-files=no")
    return dict(
        implementation=implementation,
        git_sha=_git("rev-parse", "HEAD"),
        git_dirty=bool(status) if status is not None else None,
        hostname=socket.gethostname(),
        platform=platform.platform(),
        cpu=platform.processor() or platform.machine(),
        command=" ".join(sys.argv),
        python=sys.version.split()[0],
        numpy=numpy.__version__,
        h5py=h5,
        env=env,
        params=params,
        inputs={k: dict(path=str(v), sha256=sha256_file(v)) for k, v in (inputs or {}).items()},
        started=now_utc(),
    )
