"""Shared, read-only filesystem walker used by every scanner."""

from __future__ import annotations

import os
from pathlib import Path

from .store import state_dir

SKIP_DIR_NAMES = {
    ".git",
    ".hg",
    ".svn",
    "node_modules",
    "__pycache__",
    ".venv",
    "venv",
    ".tox",
    ".mypy_cache",
    ".pytest_cache",
    ".idea",
    ".vscode",
    "$RECYCLE.BIN",
    "System Volume Information",
    ".Trash",
    ".Trash-1000",
    ".cache",
}
MAX_FILES = 200_000


def normalize_roots(roots) -> tuple[list[Path], list[str]]:
    """Resolve, dedupe and de-nest folder paths. Returns (folders, errors)."""
    cleaned: list[Path] = []
    errors: list[str] = []
    for raw in roots or []:
        if raw is None:
            continue
        text = os.path.expandvars(str(raw).strip())
        if not text:
            continue
        try:
            path = Path(text).expanduser().resolve()
        except OSError as exc:
            errors.append(f"{text}: {exc}")
            continue
        if not path.exists():
            errors.append(f"{text}: folder not found")
            continue
        if not path.is_dir():
            errors.append(f"{text}: not a folder")
            continue
        if not any(os.path.normcase(str(path)) == os.path.normcase(str(other)) for other in cleaned):
            cleaned.append(path)

    # Drop folders that are already inside another selected folder.
    ordered = sorted(cleaned, key=lambda p: len(str(p)))
    result: list[Path] = []
    for path in ordered:
        nested = False
        for parent in result:
            try:
                if os.path.commonpath([os.path.normcase(str(parent)), os.path.normcase(str(path))]) == os.path.normcase(str(parent)):
                    nested = True
                    break
            except ValueError:
                continue
        if not nested:
            result.append(path)
    return result, errors


def _skipped_paths() -> set[str]:
    out: set[str] = set()
    for candidate in (state_dir(),):
        try:
            out.add(os.path.normcase(str(Path(candidate).resolve())))
        except OSError:
            pass
    return out


def walk_tree(roots: list[Path], *, max_files: int = MAX_FILES) -> dict:
    """Walk roots without following symlinks/junctions.

    Returns files (dicts with path/name/size/mtime/ext), dirs (paths), notes, errors.
    """
    files: list[dict] = []
    dirs: list[str] = []
    errors: list[str] = []
    skipped = 0
    skip = _skipped_paths()

    for root in roots:
        root_text = str(root)
        if os.path.normcase(root_text) in skip:
            continue
        stack = [root_text]
        while stack:
            current = stack.pop()
            try:
                with os.scandir(current) as iterator:
                    entries = list(iterator)
            except OSError as exc:
                errors.append(f"Cannot read {current}: {exc.strerror or exc}")
                continue
            dirs.append(current)
            for entry in entries:
                try:
                    if entry.is_symlink():
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        if entry.name in SKIP_DIR_NAMES:
                            continue
                        if os.path.normcase(entry.path) in skip:
                            continue
                        stack.append(entry.path)
                        continue
                    if not entry.is_file(follow_symlinks=False):
                        continue
                    if len(files) >= max_files:
                        skipped += 1
                        continue
                    stat = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                files.append(
                    {
                        "path": entry.path,
                        "name": entry.name,
                        "size": int(stat.st_size),
                        "mtime": float(stat.st_mtime),
                        "ext": os.path.splitext(entry.name)[1].lower(),
                    }
                )

    notes: list[str] = []
    if skipped:
        notes.append(
            f"Scan capped at {max_files:,} files — {skipped:,}+ more were skipped. Pick a smaller folder for full coverage."
        )
    return {"files": files, "dirs": dirs, "notes": notes, "errors": errors}
