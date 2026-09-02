"""Archive format detection: which extension maps to which handler, for both
extraction and creation. Centralizing these as dispatch tables (rather than
if/elif chains in the command functions) means adding a new format is a
one-line addition here, not a new branch in extract()/create().
"""

import bz2
import gzip
import lzma
import os
import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path

import typer
from rich.console import Console

from rudra.shell import ensure_tool

console = Console()

# Tar-family extensions -> the tarfile open mode for reading them.
TAR_READ_MODES = {
    ".tar": "r:",
    ".tar.gz": "r:gz",
    ".tgz": "r:gz",
    ".tar.bz2": "r:bz2",
    ".tbz2": "r:bz2",
    ".tar.xz": "r:xz",
    ".txz": "r:xz",
}

# Same extensions -> the tarfile open mode for writing them (used by create()).
TAR_WRITE_MODES = {
    ".tar": "w:",
    ".tar.gz": "w:gz",
    ".tgz": "w:gz",
    ".tar.bz2": "w:bz2",
    ".tbz2": "w:bz2",
    ".tar.xz": "w:xz",
    ".txz": "w:xz",
}

# Kept for backwards-compatible external imports (this was the original name).
TAR_MODES = TAR_READ_MODES


def suffixes(path: Path) -> str:
    """Return the combined lowercase suffix, e.g. '.tar.gz' rather than just '.gz'."""
    parts = path.suffixes
    if len(parts) >= 2 and "".join(parts[-2:]).lower() in TAR_READ_MODES:
        return "".join(parts[-2:]).lower()
    return path.suffix.lower()


def _resolve_simple_compression_out(path: Path, dest_path: Path, dest_given: bool) -> Path:
    """Where a single-file compression format (.gz/.bz2/.xz, not tar) should
    extract to: under --dest if given, otherwise alongside the source with
    the compression suffix stripped."""
    return dest_path / path.stem if dest_given else path.with_suffix("")


def _extract_tar(path: Path, dest_path: Path, ext: str, dest_given: bool) -> Path:
    dest_path.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, TAR_READ_MODES[ext]) as tf:
        tf.extractall(dest_path)
    return dest_path


def _extract_zip(path: Path, dest_path: Path, ext: str, dest_given: bool) -> Path:
    # If --dest not given, extract into a folder named after the archive
    if not dest_given:
        dest_path = Path.cwd() / path.stem
    dest_path.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path) as zf:
        zf.extractall(dest_path)
    return dest_path


def _extract_gz(path: Path, dest_path: Path, ext: str, dest_given: bool) -> Path:
    out_path = _resolve_simple_compression_out(path, dest_path, dest_given)
    dest_path.mkdir(parents=True, exist_ok=True)
    with gzip.open(path, "rb") as f_in, open(out_path, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    return out_path


def _extract_bz2(path: Path, dest_path: Path, ext: str, dest_given: bool) -> Path:
    out_path = _resolve_simple_compression_out(path, dest_path, dest_given)
    dest_path.mkdir(parents=True, exist_ok=True)
    with bz2.open(path, "rb") as f_in, open(out_path, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    return out_path


def _extract_xz(path: Path, dest_path: Path, ext: str, dest_given: bool) -> Path:
    out_path = _resolve_simple_compression_out(path, dest_path, dest_given)
    dest_path.mkdir(parents=True, exist_ok=True)
    with lzma.open(path, "rb") as f_in, open(out_path, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    return out_path


def _extract_7z(path: Path, dest_path: Path, ext: str, dest_given: bool) -> Path:
    if not ensure_tool("7z", "p7zip"):
        raise typer.Exit(1)
    dest_path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["7z", "x", str(path), f"-o{dest_path}"], check=False)
    return dest_path


def _extract_rar(path: Path, dest_path: Path, ext: str, dest_given: bool) -> Path:
    if not ensure_tool("unrar", "unrar"):
        raise typer.Exit(1)
    dest_path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["unrar", "x", str(path), f"{dest_path}/"], check=False)
    return dest_path


# Extension -> extractor. Tar-family extensions all share one handler since
# tarfile's mode string already encodes the difference; everything else gets
# its own handler since the underlying library/approach differs per format.
EXTRACT_HANDLERS = {ext: _extract_tar for ext in TAR_READ_MODES} | {
    ".zip": _extract_zip,
    ".gz": _extract_gz,
    ".bz2": _extract_bz2,
    ".xz": _extract_xz,
    ".7z": _extract_7z,
    ".rar": _extract_rar,
}


def _create_tar(out_path: Path, ext: str, paths: list[str]) -> None:
    mode = TAR_WRITE_MODES.get(ext, "w:gz")
    with tarfile.open(out_path, mode) as tf:
        for p in paths:
            tf.add(p, arcname=os.path.basename(p.rstrip("/")))


def _create_zip(out_path: Path, ext: str, paths: list[str]) -> None:
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in paths:
            p_path = Path(p)
            if p_path.is_dir():
                for f in p_path.rglob("*"):
                    zf.write(f, f.relative_to(p_path.parent))
            else:
                zf.write(p_path, p_path.name)


# Extension -> creator. Anything in TAR_WRITE_MODES, plus the .tgz/.tbz2/.txz
# shorthand spellings, all create tar archives; .zip gets its own handler.
CREATE_HANDLERS = {ext: _create_tar for ext in TAR_WRITE_MODES} | {
    ".zip": _create_zip,
}


def list_tar(path: Path, ext: str) -> list[str]:
    with tarfile.open(path, TAR_READ_MODES[ext]) as tf:
        return tf.getnames()


def list_zip(path: Path) -> list[str]:
    with zipfile.ZipFile(path) as zf:
        return zf.namelist()
