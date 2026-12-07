"""Record exactly the code, data manifest and solver binary used in a run."""

import hashlib
import json
import os
import platform
import subprocess
import tempfile
from pathlib import Path

import networkx
import pulp


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def record(entry):
    root = Path(entry).resolve().parent
    files = {
        Path(entry).resolve(),
        root / "extract_cities.py",
        root / "data/cities/manifest.json",
        *(root / "pace_opt").glob("*.py"),
        *(root / "pace_opt").glob("traverse.c"),
        *(root / "pace_opt").glob("_traverse.so"),
    }
    cbc = Path(pulp.PULP_CBC_CMD().path)
    info = subprocess.run(
        [str(cbc), "-stop"], cwd=root, capture_output=True, text=True, check=True
    ).stdout
    return {
        "python": platform.python_version(),
        "os": platform.platform(),
        "host": platform.node(),
        "pulp": pulp.__version__,
        "networkx": networkx.__version__,
        "numeric_thread_limits": {key: os.environ.get(key) for key in
                                  ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS")},
        "cbc_version": next(line.strip() for line in info.splitlines() if "Version:" in line),
        "cbc_sha256": sha256(cbc),
        "files": {str(p.relative_to(root)): sha256(p) for p in sorted(files)},
    }


def save_report(path, data):
    """Commit a complete UTF-8 JSON document in the target directory."""
    path.parent.mkdir(exist_ok=True, parents=True)
    encoded = json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as temp:
        temp.write(encoded)
        name = temp.name
    try:
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
