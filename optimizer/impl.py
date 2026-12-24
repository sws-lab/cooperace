"""The files of CoOpeRace that the optimizer reads: src/cooperace/components.py (display names, which the guards use)
and conf/witnesses.json (the verdicts that need a witness, for the lint gate). They come from this checkout, from
another directory, or from a commit of this repository, whose src/ and conf/ are extracted (git archive) into a cache
directory named by the full commit id. Standard library only."""
from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
from pathlib import Path

IMPL_REPO = Path(__file__).resolve().parents[1]   # the repository
IMPL_REV = "svcomp27"                   # the submitted version (a tag)
IMPL_CACHE = Path(os.environ.get("COOPERACE_IMPL_CACHE") or Path(tempfile.gettempdir()) / "cooperace-impl-cache")
# Default of --cooperace: a directory with src/ and conf/, or a commit of IMPL_REPO, e.g. IMPL_REV
COOPERACE = Path(os.environ.get("COOPERACE_SRC") or IMPL_REPO)


def _git(*a):
    return subprocess.run(["git", "-C", str(IMPL_REPO), *a], check=True, capture_output=True, text=True).stdout.strip()


def impl_tree(rev=IMPL_REV) -> Path:
    """src/ and conf/ of IMPL_REPO at rev (git archive), cached under IMPL_CACHE/cooperace-<commit>."""
    full = _git("rev-parse", "--verify", f"{rev}^{{commit}}")
    d = IMPL_CACHE / f"cooperace-{full}"
    if not (d / "COMMIT").exists():
        tmp = IMPL_CACHE / f".tmp-{full}-{os.getpid()}"
        tmp.mkdir(parents=True, exist_ok=True)
        arc = subprocess.run(["git", "-C", str(IMPL_REPO), "archive", full, "src", "conf"], check=True,
                             capture_output=True).stdout
        subprocess.run(["tar", "-x", "-C", str(tmp)], input=arc, check=True)
        (tmp / "COMMIT").write_text(full + "\n")
        try:
            tmp.rename(d)
        except OSError:                    # another process was faster
            subprocess.run(["rm", "-rf", str(tmp)], check=True)
    return d


def cooperace_dir(x=None) -> Path:
    """A directory with src/cooperace/components.py and conf/witnesses.json: x itself if it is a directory,
    otherwise the cached tree of commit x of IMPL_REPO (default COOPERACE)."""
    x = COOPERACE if x is None else x
    if Path(x).is_dir():
        return Path(x)
    return impl_tree(x)


def impl_ident(d: Path) -> dict:
    c = Path(d) / "COMMIT"
    files = {f: sha256_file(Path(d) / f) for f in ("src/cooperace/components.py", "conf/witnesses.json")
             if (Path(d) / f).exists()}
    return dict(source=str(IMPL_REPO) if c.exists() else str(d),
                commit=c.read_text().strip() if c.exists() else None, sha256=files)


def sha256_file(f):
    h = hashlib.sha256()
    with open(f, "rb") as fh:
        for b in iter(lambda: fh.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()
